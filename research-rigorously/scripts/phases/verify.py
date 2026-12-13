import hashlib
import re
import threading

from .. import agents, domains, driver, ledger, pool_gate, registry, workspace
from ..driver import GateFailed, PhaseResult
from . import common, discover

CREDIBLE = ledger.CREDIBLE_TIERS
ROUND_FAILURE_LIMIT = 3
MIN_ROUNDS_TRUE = 2
# Two rounds in a row that add no source from a new publisher end a claim that
# does not already meet the bar (ADR 0052); it becomes `unchecked`, never `not-found`
# early, since `not-found` needs the full round cap (ADR 0019).
BARREN_ROUNDS = 2
INDEPENDENCE_KINDS = ("cites", "relays", "reprints", "same-wire", "same-author", "same-publisher")
# A recorded pair like this is one reporting chain, whatever the reply says (ADR 0019).
BLOCKING_RELATIONS = ("cites", "relays", "reprints", "same-wire", "same-author")
_NUM_RE = re.compile(r"\d[\d,]*\.?\d*")


def round_attempts(ctx, cid, n):
    return [a for a in ctx.ledger.attempts() if a["claim"] == cid and int(a["round"]) == n and a.get("ladder") == "discovery"]


def _claim_publishers(ctx, claim, exclude=()):
    evidence = [ev for ev in claim.get("evidence") or [] if ev["source"] not in exclude]
    if not evidence:
        return []
    sources = ctx.ledger.sources_by_id()
    return sorted({sources[ev["source"]]["publisher"].strip().lower() for ev in evidence if ev["source"] in sources})


def _steer(ctx, claim, n, found=()):
    """The publishers a round-n search is told to avoid, kept in the claim from the first ask.

    A round n+1 search can be asked beside round n's evidence asks (`_prime_next`), when
    the claim holds no evidence from round n yet: `found` adds the publishers round n's
    reply listed. The list is fixed when first built, so the ask is the same one whenever
    it is asked again, and the reply it got is found.
    """
    with ctx.ledger.lock:
        return claim.setdefault("steer_publishers", {}).setdefault(str(n), sorted({*_claim_publishers(ctx, claim), *(p.strip().lower() for p in found)}))


def _payload(ctx, claim, n, paradigms, variant, surfaces):
    lines = "\n".join(f"- {s.id} (cost {s.cost}{registry.domain_note(s)}) " + "; ".join(f"{kind}: " + ", ".join(registry.mcp_tool(s.server, name) if kind == "mcp" else name for name in names) for kind, names in s.routes.items()) + registry.key_note(ctx.reg, s) for s in surfaces)
    kept = (claim.get("steer_publishers") or {}).get(str(n))
    have = ", ".join(_claim_publishers(ctx, claim) if kept is None else kept) or "none yet"
    return f"claim: {claim['id']}\nclaim text: {claim['text']}\nround: {n}\nquery_variant: {variant}\nparadigm: {', '.join(paradigms)}\npublishers already on this claim (a source from these adds nothing; find a new, independent publisher): {have}\nsources dir: {ctx.drop_dir} (save each page's text there as <name>.txt; the driver files it as sN.txt)\nsource kinds: {', '.join(common.source_kinds(ctx.reg))}\n{domains.prompt_block(ctx.step_data.get('domain', 'general'))}\nsurfaces of this paradigm (use only these):\n{lines}\n{discover.ATTEMPTS_INSTRUCTION}\n"


def _check_quotes(data):
    for ev in data.get("evidence") or []:
        q = str(ev.get("quote", ""))
        if "..." in q or "\u2026" in q:
            raise agents.AgentReplyError(f"spliced quote: {q[:40]!r}")


def _numeric_tokens(text):
    return [m.replace(",", "").rstrip(".") for m in _NUM_RE.findall(text)]


def _piece_file(ctx, row, i, piece):
    digest = hashlib.sha256(piece.encode("utf-8")).hexdigest()[:8]
    path = ctx.ledger.dir / "pieces" / f"{row['id']}.{digest}.p{i}.txt"
    if not path.exists():
        workspace._atomic_write(path, agents.source_block(piece))
    return str(path)


def _add_evidence(ctx, claim, row, text, step):
    # The pieces are independent: every one is asked in one wave, and no evidence is
    # taken (nor a page flagged empty) until all have answered.
    kept = list(enumerate(common.pieces(ctx, row, text), 1))

    def ask_piece(item):
        i, piece = item
        payload = f"claim: {claim['text']}\nsource: {row['url']}\nsource text: the attached file, one copy for every claim asked about this source\n"
        try:
            return agents.call(ctx.runner, "extractor", "evidence", payload, f"{step}.k{i}", {"files": [_piece_file(ctx, row, i, piece)]}, required=("evidence",), strict=True, check=_check_quotes)
        except agents.Unanswerable:
            return None  # no evidence from this source

    replies, wait = driver.gather(kept, ask_piece)
    if wait:
        raise wait
    added = 0
    for (i, piece), data in zip(kept, replies):
        if data is None:
            continue  # no evidence from this piece; the others were asked in the same wave
        if data.get("_flags"):
            with ctx.ledger.lock:
                claim.setdefault("reply_flags", []).append({"source": row["id"], "piece": i, "reason": data["_flags"][0]})
        if data.get("ignored_instructions"):
            ctx.step_data.setdefault("ignored", []).extend({"source": row["id"], "text": str(t)[:200]} for t in data["ignored_instructions"])
        for ev in data["evidence"] or []:
            quote = " ".join(str(ev.get("quote", "")).split())
            locator = str(ev.get("locator") or "").strip()
            if ev.get("stance") not in ("supports", "contradicts") or not locator or not quote or len(quote.split()) > common.MAX_QUOTE_WORDS or not ctx.raw.contains(piece, quote):
                continue
            if ctx.ledger.add_evidence(claim["id"], row["id"], ev["stance"], locator, quote):
                added += 1
    if added == 0:
        tokens = _numeric_tokens(claim["text"])
        normed = re.sub(r"\s+", " ", text.lower())
        if tokens and all(t.lower() in normed for t in tokens):
            with ctx.ledger.lock:
                if row["id"] not in claim.get("suspect_empty", []):
                    claim.setdefault("suspect_empty", []).append(row["id"])
    return added


def _evidence_rows(claim, sources, pairs):
    return "\n".join(f"- source {ev['source']} ({sources[ev['source']]['publisher']}, {src['tier']}, {src['url']}): {ev['stance']}, {ev['locator']}: {ev['quote']}" for ev, src in pairs)


def _relations(ctx, allowed):
    """Every recorded relation whose two ends are both in this ask."""
    return [rel for rel in ctx.ledger.sources_doc.get("relations") or [] if rel.get("from") in allowed and rel.get("to") in allowed]


def _conflicts(relations):
    return [rel for rel in relations if rel.get("kind") in BLOCKING_RELATIONS]


def _why(relations):
    return "; ".join(f"{rel['from']} {rel['kind']} {rel['to']}" for rel in relations)


def _log_independence(ctx, claim, reason):
    with ctx.ledger.lock:
        claim.setdefault("reply_flags", []).append({"source": claim["id"], "reason": f"independence: {reason}"})


def _cite(ctx, source, to):
    with ctx.ledger.lock:
        cites = source.setdefault("cites", [])
        if to not in cites:
            cites.append(to)


def _cite_recorded(ctx):
    """Copy every recorded blocking relation onto its source, where chains are counted."""
    sources = ctx.ledger.sources_by_id()
    for rel in _conflicts(ctx.ledger.sources_doc.get("relations") or []):
        if rel.get("from") in sources:
            _cite(ctx, sources[rel["from"]], rel["to"])


def _record_relations(ctx, claim, allowed, data, n):
    """Persist the relations the verifier states, in the sources ledger (ADR 0019)."""
    rows = ctx.ledger.sources_doc.setdefault("relations", [])
    seen = {(rel.get("from"), rel.get("to"), rel.get("kind")) for rel in rows}
    sources = ctx.ledger.sources_by_id()
    for item in data.get("relations") or []:
        if not isinstance(item, dict):
            continue
        frm = str(item.get("from") or "")
        to = " ".join(str(item.get("to") or "").split())
        kind = str(item.get("kind") or "")
        if frm not in allowed or not to or frm == to or kind not in INDEPENDENCE_KINDS:
            continue
        if to in allowed and (frm, to, kind) not in seen:
            seen.add((frm, to, kind))
            rows.append({"from": frm, "to": to, "kind": kind, "claim": claim["id"], "round": n})
        if kind in BLOCKING_RELATIONS:
            _cite(ctx, sources[frm], to)
    _cite_recorded(ctx)


def _relation_lines(ctx, allowed):
    rows = _relations(ctx, allowed)
    return "\n".join(f"- {rel['from']} {rel['kind']} {rel['to']}" for rel in rows)


def _ask_independence(ctx, claim, credible, allowed, n, memo_sig):
    """Ask the independence question once per claim and source set; record relations."""
    asked = ctx.step_data.setdefault("independence", {})
    memo = f"{claim['id']}|{','.join(memo_sig)}"
    if memo in asked:
        return None
    asked[memo] = True
    sources = ctx.ledger.sources_by_id()
    listed = _relation_lines(ctx, allowed)
    payload = f"claim: {claim['text']}\nsupporting T1/T2 evidence from distinct publishers:\n{_evidence_rows(claim, sources, credible)}\nrecorded relations among these sources:\n{listed or '- none recorded'}\nSources that share one origin count once, also when the origin is not listed here: name it in `relations` (`from`: each of those sources, `to`: the origin's name, the same text each time). `independent` is true when two or more separate origins remain.\n"
    data = agents.call(ctx.runner, "verifier", "independence", payload, f"verify.{claim['id']}.r{n}.independence", required=("independent",))
    _record_relations(ctx, claim, allowed, data, n)
    return data


def _independent(ctx, claim, pairs, n):
    if not pairs:
        return False
    _cite_recorded(ctx)
    allowed = {ev["source"] for ev, _ in pairs}
    conflicts = _conflicts(_relations(ctx, allowed))
    t1 = [(ev, src) for ev, src in pairs if src["tier"] == "T1"]
    if t1:
        # The T1 row decides the status. Any credible T2 pair is still asked so
        # its relations get recorded (ADR 0019); a T2-only chain blocks the T2
        # pair, never the T1 truth, and is logged.
        t2 = [(ev, src) for ev, src in pairs if src["tier"] == "T2"]
        if len({src["publisher"].strip().lower() for _, src in t2}) >= 2:
            t2_allowed = {ev["source"] for ev, _ in t2}
            _ask_independence(ctx, claim, t2, t2_allowed, n, sorted(ev["source"] for ev, _ in t2))
            if _conflicts(_relations(ctx, t2_allowed)):
                _log_independence(ctx, claim, "T2 pair chained; T1 row still decides")
        if conflicts:
            _log_independence(ctx, claim, "ignored; T1 row decides")
        return True
    if len(pairs) >= 2 and len({src["publisher"].strip().lower() for _, src in pairs}) < 2:
        _log_independence(ctx, claim, "same publisher")
        return False
    credible = [(ev, src) for ev, src in pairs if src["tier"] in CREDIBLE]
    if len({src["publisher"].strip().lower() for _, src in credible}) < 2:
        if conflicts:
            _log_independence(ctx, claim, _why(conflicts))
        return False
    if ledger.meets_bar(pairs):
        return True
    if conflicts and any(ev.get("independence_rationale") for ev, _ in credible):
        _log_independence(ctx, claim, _why(conflicts))
        return False
    signature = sorted(ev["source"] for ev, _ in credible)
    data = _ask_independence(ctx, claim, credible, allowed, n, signature)
    if data is None:
        if conflicts:
            _log_independence(ctx, claim, _why(conflicts))
        return False
    rationale = " ".join(str(data.get("rationale") or "").split())
    # A recorded link, or an origin the reply names, overrides "independent" (ADR 0019).
    if ledger.origin_count(pairs) < 2:
        late = _conflicts(_relations(ctx, allowed))
        _log_independence(ctx, claim, _why(late) or "sources share one origin")
        return False
    if data["independent"] is True and rationale:
        with ctx.ledger.lock:
            credible[0][0]["independence_rationale"] = rationale
        return True
    return False


def _positions(ctx, claim, n):
    sources = ctx.ledger.sources_by_id()
    pairs = [(ev, sources[ev["source"]]) for ev in claim["evidence"] if ev["source"] in sources and sources[ev["source"]]["tier"] in CREDIBLE and sources[ev["source"]]["status"] == "read" and not ledger.lead_only(sources[ev["source"]]["url"])]
    allowed = {ev["source"] for ev, _ in pairs}
    payload = f"claim: {claim['text']}\ncredible supporting and contradicting evidence:\n{_evidence_rows(claim, sources, pairs)}\n"
    data = agents.call(ctx.runner, "verifier", "positions", payload, f"verify.{claim['id']}.r{n}.positions", required=("positions",))
    out = []
    for p in data["positions"] or []:
        text = " ".join(str(p.get("text") or "").split())
        srcs = [s for s in (p.get("sources") or []) if s in allowed]
        if text and srcs:
            out.append({"text": text, "holders": [str(h) for h in (p.get("holders") or [])], "sources": srcs})
    if len(out) >= 2:
        return out
    fallback = []
    for stance, label in (("supports", "Sources that support the claim"), ("contradicts", "Sources that contradict the claim")):
        group = [(ev, src) for ev, src in pairs if ev["stance"] == stance]
        if group:
            fallback.append({"text": f"{label}: {claim['text']}", "holders": sorted({src["publisher"] for _, src in group}), "sources": sorted({ev["source"] for ev, _ in group})})
    return fallback


def settle(ctx, cid, n):
    claim = ctx.ledger.claim(cid)
    sources = ctx.ledger.sources_by_id()
    sup, con = ledger.supporting(claim, sources), ledger.contradicting(claim, sources)
    sup_c = ledger.supporting(claim, sources, CREDIBLE)
    con_c = ledger.contradicting(claim, sources, CREDIBLE)
    last = n >= ctx.reg["max_rounds"]
    if sup_c and con_c:
        if last or (_independent(ctx, claim, sup, n) and _independent(ctx, claim, con, n)):
            positions = _positions(ctx, claim, n)
            with ctx.ledger.lock:
                claim["positions"] = positions
            return "interpretive"
        return None
    if sup_c and not con_c and n < MIN_ROUNDS_TRUE and not last:
        # Support with no credible contradiction can only become `true`, and not before
        # MIN_ROUNDS_TRUE: an independence ask now would be spent, and asked again then.
        return None
    if _independent(ctx, claim, sup, n):
        if n >= MIN_ROUNDS_TRUE or last:
            return "true"
    elif _independent(ctx, claim, con, n):
        return "untrue"
    return "not-found" if last else None


TEMPLATE_TWINS = 3


def _print(reply):
    attempts = sorted((str(a.get("surface")), str(a.get("url")), str(a.get("status"))) for a in reply.get("attempts") or [] if isinstance(a, dict))
    return f"{attempts}|{len(reply.get('sources') or [])}"


def _genuine(ctx, entry):
    twins = sum(1 for c in ctx.ledger.claims for r in c.get("round_log", []) if r["round"] == entry["round"] and r["print"] == entry["print"])
    return twins < TEMPLATE_TWINS


def _barren(ctx, claim):
    log = claim.get("round_log", [])
    return len(log) >= 3 and all(r["new_read_sources"] == 0 and _genuine(ctx, r) for r in log[-2:]) and not any(r["sources"] for r in log) and not claim["evidence"] and not claim.get("suspect_empty")


def _stalled(ctx, claim, n):
    """Two rounds in a row with no new publisher, short of the round cap, on a claim
    whose evidence meets the bar on neither side. A claim already backed (round 2 is
    the opposing variant, where finding nothing new is expected) is never cut."""
    if n >= ctx.reg["max_rounds"] or not claim.get("evidence"):
        # A claim with no evidence at all runs to the round cap, where `_barren`
        # can still call it `not-found` (ADR 0019).
        return False
    recent = (claim.get("new_publishers") or [])[-BARREN_ROUNDS:]
    if len(recent) < BARREN_ROUNDS or any(recent):
        return False
    sources = ctx.ledger.sources_by_id()
    if ledger.supporting(claim, sources, CREDIBLE) and ledger.contradicting(claim, sources, CREDIBLE):
        # Credible evidence on both sides is a contest: `settle` makes it
        # `interpretive` at the round cap, so it is never cut to `unchecked`.
        return False
    return not (ledger.meets_bar(ledger.supporting(claim, sources)) or ledger.meets_bar(ledger.contradicting(claim, sources)))


def _search_ask(ctx, claim, n, found=()):
    """What a round-n search ask is built from: its paradigms, the key generations pinned for it, its prompt."""
    paradigms = registry.round_paradigms(ctx.reg, n)
    variant = common.VARIANTS[(n - 1) % len(common.VARIANTS)]
    surfaces = registry.search_surfaces(ctx.reg, paradigms)
    gens = pool_gate.pinned(ctx.ledger.dir, f"verify.{claim['id']}.r{n}.discover", lambda: common.pool_generations(ctx, surfaces))
    _steer(ctx, claim, n, found)
    return paradigms, gens, _payload(ctx, claim, n, paradigms, variant, surfaces)


def _prime_next(ctx, claim, n, reply):
    """Ask round n+1's search now, beside round n's evidence asks (ADR 0002, pipelined rounds).

    Only while round n+1 almost surely runs: a claim cannot be `true` before MIN_ROUNDS_TRUE
    rounds, so round 2 follows round 1 unless round 1 settles it `untrue` or `interpretive`
    (that search is then unused); round 3 is asked only once round 2 left the claim
    unsettled. Only the search is early: round n+1's pages are read, and its
    round started, after round n is counted, so a claim's rounds still count one at a time.
    The ask is the one round n+1 would raise itself (same step, same prompt, same pinned key
    generations), so a resume finds its reply. Returns the asks still pending; a reply
    that is wrong, or a spent budget, is left for round n+1 to meet.
    """
    if n >= MIN_ROUNDS_TRUE:
        return []
    found = [str(src.get("publisher") or common.host_of(str(src.get("url") or ""))) for src in (reply.get("sources") or [])[: common.MAX_SOURCES_PER_ROUND] if isinstance(src, dict)]
    _paradigms, _gens, payload = _search_ask(ctx, claim, n + 1, found)
    try:
        agents.call(ctx.runner, driver.VERIFY_DISCOVERY, "discover-round", payload, f"verify.{claim['id']}.r{n + 1}.discover", {"sources": str(ctx.drop_dir), "claim": claim["id"], "round": n + 1}, required=("sources",))
    except driver.NeedsAgent as exc:
        return exc.asks
    except (driver.AskBudgetExhausted, agents.AgentReplyError, agents.Unanswerable):
        return []
    return []


def _do_round(ctx, cid, fatal):
    try:
        claim = ctx.ledger.claim(cid)
        if claim["rounds"] >= ctx.reg["max_rounds"]:
            status = settle(ctx, cid, claim["rounds"])
            if status:
                with ctx.ledger.lock:
                    claim["status"] = status
            ctx.ledger.save()
            return status
        n = claim["rounds"] + 1
        rows = {}
        rejected = []
        waits = []
        with ctx.ledger.lock:
            # The publishers on the claim when this round first started, kept in the
            # ledger: a resumed round re-adds its own evidence, and a page the claim
            # already had (from discovery or an earlier round) is never new.
            claim.setdefault("round_publishers", {}).setdefault(str(n), _claim_publishers(ctx, claim))
        paradigms, gens, payload = _search_ask(ctx, claim, n)
        earlier = {a["paradigm"] for a in ctx.ledger.attempts() if a["claim"] == cid and a.get("ladder") == "discovery" and int(a["round"]) < n}
        for attempt in range(2):
            note = "" if attempt == 0 else "\n\nThe previous pass reported no valid attempt for this round or hit a key rotation" + (f" (rejected: {'; '.join(rejected)[:600]})" if rejected else "") + ". Run the round again with only this round's surfaces and report every attempt.\n"
            step = f"verify.{cid}.r{n}.discover" + ("" if attempt == 0 else ".again")
            reply = agents.call(ctx.runner, driver.VERIFY_DISCOVERY, "discover-round", payload + note, step, {"sources": str(ctx.drop_dir), "claim": cid, "round": n}, required=("sources",))
            rejected += common.log_reply_attempts(ctx, reply, cid, n, allowed=set(paradigms), earlier=earlier)
            decisions = common.handle_errors(ctx, reply, gens, step)
            for row, text in common.take_sources(ctx, reply, pending=waits):
                rows[row["id"]] = (row, text)
            if waits and attempt == 0 and "retry" in decisions:
                raise driver.NeedsAgent(waits)  # finish these fetches before the round is run again
            if "rate_limited" in decisions and not rows and not waits:
                (ctx.ledger.dir / f"{step}.limited").touch()
                raise driver.RateLimited()
            if round_attempts(ctx, cid, n) and not (attempt == 0 and "retry" in decisions):
                break
        logged = round_attempts(ctx, cid, n)
        if not logged:
            raise RuntimeError(f"{cid} round {n}: the discovery agent reported no valid attempt" + (f" ({'; '.join(rejected)})" if rejected else ""))
        used = {a["paradigm"] for a in logged}
        bad = [f"{cid} round {n}: paradigm {p} is outside {paradigms}" for p in sorted(used - set(paradigms))] + [f"{cid} round {n}: paradigm {p} repeats an earlier round" for p in sorted(used & earlier)]
        if bad:
            raise GateFailed("rotation", bad)
        # Fetches still waiting and the evidence asks of the pages already read go
        # out in one wave; the round is not counted until all have answered.
        asks = list(waits)
        for sid, (row, text) in rows.items():
            try:
                _add_evidence(ctx, claim, row, text, f"verify.{cid}.r{n}.evidence.{sid}")
            except driver.NeedsAgent as exc:
                asks += exc.asks
        if asks:
            raise driver.NeedsAgent(asks + _prime_next(ctx, claim, n, reply))
        with ctx.ledger.lock:
            claim["rounds"] = n
            tried = sorted(ctx.ledger.attempts(), key=lambda a: int(a["round"]))
            claim["paradigms_tried"] = list(dict.fromkeys(a["paradigm"] for a in tried if a["claim"] == cid and a.get("ladder") == "discovery"))
        read_ids = sorted(sid for sid, (row, _) in rows.items() if row.get("status") == "read")
        with ctx.ledger.lock:
            seen = {s for r in claim.get("round_log", []) for s in r["sources"]}
            claim.setdefault("round_log", []).append({"round": n, "sources": read_ids, "new_read_sources": len(set(read_ids) - seen), "print": _print(reply)})
            before = set(claim["round_publishers"][str(n)])
            claim.setdefault("new_publishers", []).append(len(set(_claim_publishers(ctx, claim)) - before))
        status = settle(ctx, cid, n)
        if status is None and _barren(ctx, claim):
            status = "not-found"
            with ctx.ledger.lock:
                claim["not_found_reason"] = f"no-public-record-after-{n}-rounds"
        if status is None and _stalled(ctx, claim, n):
            status = "unchecked"
            with ctx.ledger.lock:
                claim["unchecked_reason"] = f"rounds {n - BARREN_ROUNDS + 1}-{n} added no source from a new publisher"
        if status:
            with ctx.ledger.lock:
                claim["status"] = status
        ctx.ledger.save()
        return status
    except (driver.PoolExhausted, GateFailed) as exc:
        fatal.append(exc)
        return None


_INFLIGHT = set()
_INFLIGHT_LOCK = threading.Lock()


def _guarded_round(ctx, cid, fatal):
    key = (id(ctx.ledger), cid)
    with _INFLIGHT_LOCK:
        if key in _INFLIGHT:
            raise RuntimeError(f"{cid}: the previous round is still running")
        _INFLIGHT.add(key)
    try:
        return _do_round(ctx, cid, fatal)
    finally:
        with _INFLIGHT_LOCK:
            _INFLIGHT.discard(key)


def verify(ctx, d):
    common.guard_pools(ctx)
    common.bind_domain(ctx, d)
    failures = d.state.context.setdefault("round_failures", {})
    run = ctx.ledger.dir
    for mark in run.glob("*.limited"):
        for spent in [*run.glob(f"{mark.stem}*-*.reply.md"), *run.glob(f"{mark.stem}*-*.handled"), mark]:
            spent.unlink()
    while True:
        todo = [c["id"] for c in ctx.ledger.claims if c["status"] == "open"]
        if not todo:
            # A later wave can record a link that undoes an earlier verdict.
            todo = ledger.reopen_unmet(ctx.ledger.claims, ctx.ledger.sources_by_id())
        if not todo:
            break
        fatal = []
        results, _size = driver.run_wave(
            {cid: cid for cid in todo},
            lambda cid, fatal=fatal: _guarded_round(ctx, cid, fatal),
            timeout=driver.WAVE_TIMEOUT,
        )
        for exc in fatal:
            raise exc
        for cid, res in results.items():
            if res.ok:
                failures.pop(cid, None)
                continue
            if res.waiting:
                continue
            if res.error == "rate limited":
                if not any(r.ok for r in results.values()):
                    raise driver.PoolExhausted("rate_limit", f"{cid}: rate limited across all wave retries")
                continue
            failures[cid] = failures.get(cid, 0) + 1
            if failures[cid] >= ROUND_FAILURE_LIMIT:
                # One claim's broken round ends that claim, not the run (ADR 0052).
                claim = ctx.ledger.claim(cid)
                with ctx.ledger.lock:
                    claim["status"] = "unchecked"
                    claim["unchecked_reason"] = f"round failed {ROUND_FAILURE_LIMIT} times: {str(res.error)[:200]}"
                failures.pop(cid, None)
        ctx.ledger.save()
        d.save()
        if asks := driver.waiting(results):
            raise asks
    counts = {}
    for c in ctx.ledger.claims:
        counts[c["status"]] = counts.get(c["status"], 0) + 1
    return PhaseResult(data=counts)

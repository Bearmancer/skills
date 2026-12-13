import hashlib
import json
import re
import sys
import threading

from .. import agents, domains, driver, ledger, pool_gate, registry, workspace
from ..driver import GateFailed, PhaseResult
from . import common, discover

CREDIBLE = ledger.CREDIBLE_TIERS
ROUND_FAILURE_LIMIT = 3
MIN_ROUNDS_TRUE = 2
# One evidence ask lists at most this many claims for its source (ADR 0002, per-source asks).
MAX_CLAIMS_PER_ASK = 10
STANCES = ("supports", "contradicts")
GROUPS_FILE = "evidence-groups.json"
MISSING = object()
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


def search_step(cid, n):
    """A claim's round-n search ask: one name for its pinned generations, its frozen read list and the ask."""
    return f"verify.{cid}.r{n}.discover"


def _payload(ctx, claim, n, paradigms, variant, surfaces):
    lines = "\n".join(f"- {s.id} (cost {s.cost}{registry.domain_note(s)}) " + "; ".join(f"{kind}: " + ", ".join(registry.mcp_tool(s.server, name) if kind == "mcp" else name for name in names) for kind, names in s.routes.items()) + registry.key_note(ctx.reg, s) for s in surfaces)
    kept = (claim.get("steer_publishers") or {}).get(str(n))
    have = ", ".join(_claim_publishers(ctx, claim) if kept is None else kept) or "none yet"
    return f"claim: {claim['id']}\nclaim text: {claim['text']}\nround: {n}\nquery_variant: {variant}\nparadigm: {', '.join(paradigms)}\npublishers already on this claim (a source from these adds nothing; find a new, independent publisher): {have}\nsources dir: {ctx.drop_dir} (save each page's text there as <name>.txt; the driver files it as sN.txt)\n{common.read_urls_line(ctx, search_step(claim['id'], n))}source kinds: {', '.join(common.source_kinds(ctx.reg))}\n{domains.prompt_block(ctx.step_data.get('domain', 'general'))}\nsurfaces of this paradigm (use only these):\n{lines}\n{discover.ATTEMPTS_INSTRUCTION}\n"


def _rows(data, key):
    """The dict rows of a reply's list; anything else in it is no row."""
    rows = data.get(key)
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def _numeric_tokens(text):
    return [m.replace(",", "").rstrip(".") for m in _NUM_RE.findall(text)]


def _piece_file(ctx, row, i, piece):
    digest = hashlib.sha256(piece.encode("utf-8")).hexdigest()[:8]
    path = ctx.ledger.dir / "pieces" / f"{row['id']}.{digest}.p{i}.txt"
    if not path.exists():
        workspace._atomic_write(path, agents.source_block(piece))
    return str(path)


def _digest(*parts):
    return hashlib.sha256("\0".join(parts).encode("utf-8")).hexdigest()[:8]


def _ask_evidence(ctx, row, i, piece, claims):
    """One ask per source piece, listing every claim of the wave that read the source (ADR 0002, per-source asks)."""
    listed = "\n".join(f"- {c['id']}: {c['text']}" for c in claims)
    payload = f"source: {row['url']}\nsource text: the attached file, read once for all the claims below\nclaims:\n{listed}\n"
    step = f"verify.evidence.{row['id']}.g{workspace.ids_tag(sorted(c['id'] for c in claims), workspace.naming_of(ctx))}.k{i}"
    try:
        return agents.call(ctx.runner, "extractor", "evidence", payload, step, {"files": [_piece_file(ctx, row, i, piece)]}, required=("verdicts",), strict=True)
    except agents.Unanswerable:
        return None  # no evidence from this source


def _evidence_jobs(ctx, rounds):
    """The evidence asks of a wave: per source and piece, one for each frozen group of claims that read the source.

    A source's claims are grouped the first time they are met, at most MAX_CLAIMS_PER_ASK
    to a group, and the groups are kept in `evidence-groups.json` (as `pool_gate.pinned`
    keeps key generations). A claim already in a group keeps it, so a resume, or a claim
    that comes to the source later, never changes a pending ask or the chunks of the rest:
    the later claim forms a group of its own.
    """
    by_source = {}
    for rnd in rounds:
        for sid, (row, text) in rnd.rows.items():
            by_source.setdefault(sid, (row, text, []))[2].append(rnd.cid)
    path = ctx.ledger.dir / GROUPS_FILE
    try:
        frozen = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        frozen = {}
    jobs, grew = [], False
    for sid, (row, text, cids) in by_source.items():
        groups = frozen.setdefault(sid, [])
        fresh = [c for c in cids if not any(c in group for group in groups)]
        groups += [fresh[start : start + MAX_CLAIMS_PER_ASK] for start in range(0, len(fresh), MAX_CLAIMS_PER_ASK)]
        grew = grew or bool(fresh)
        pieces = list(enumerate(common.pieces(ctx, row, text), 1))
        for group in groups:
            if any(c in group for c in cids):
                jobs += [(row, i, piece, tuple(group)) for i, piece in pieces]
    if grew:
        workspace._atomic_write(path, json.dumps(frozen, sort_keys=True))
    return jobs


def _take_verdicts(ctx, claim, row, text, pieces):
    """Add the evidence one claim got from one source; `pieces` is [(i, piece, reply)] for it.

    A claim with no row in a reply, or a row that is malformed, gets no evidence from it:
    only a `supports` or `contradicts` row with a locator and a spliced-free quote found in
    the piece counts (fail closed). Each row stands alone: one claim's bad row costs the
    other claims of the ask nothing.
    """
    added = 0
    for i, piece, data in pieces:
        if data is None:
            continue  # no evidence from this piece
        if data.get("_flags"):
            with ctx.ledger.lock:
                claim.setdefault("reply_flags", []).append({"source": row["id"], "piece": i, "reason": data["_flags"][0]})
        rejected = 0
        for ev in _rows(data, "verdicts"):
            if ev.get("claim") != claim["id"] or ev.get("verdict") == "none":
                continue
            quote = " ".join(str(ev.get("quote", "")).split())
            locator = str(ev.get("locator") or "").strip()
            if ev.get("verdict") not in STANCES or not locator or not quote or "..." in quote or "\u2026" in quote or len(quote.split()) > common.MAX_QUOTE_WORDS or not ctx.raw.contains(piece, quote):
                rejected += 1
            elif ctx.ledger.add_evidence(claim["id"], row["id"], ev["verdict"], locator, quote):
                added += 1
        if rejected:
            with ctx.ledger.lock:
                claim.setdefault("reply_flags", []).append({"source": row["id"], "piece": i, "reason": f"{rejected} verdict row(s) rejected"})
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


def _ask_set(pairs):
    """The T2 rows `_independent` asks about on one side of a claim, when two publishers stand behind them."""
    t2 = [(ev, src) for ev, src in pairs if src["tier"] == "T2"]
    return t2 if len({src["publisher"].strip().lower() for _, src in t2}) >= 2 else []


def _early_support(sup_c, con_c, n, last):
    """Support with no credible contradiction before MIN_ROUNDS_TRUE: it can only become `true` later, so settle asks nothing yet."""
    return bool(sup_c) and not con_c and n < MIN_ROUNDS_TRUE and not last


def _sharing(ctx, claim, credible):
    """Claims settling beside `claim` whose evidence puts the same sources up for judgement, as (claim, rows).

    One independence ask serves them all (ADR 0019, per-source-set asks). A claim that
    settle would ask nothing of yet (`_early_support`) is left out. Outside a settling
    wave (`ctx.step_data["settling"]` unset) a claim is asked about alone.
    """
    settling = ctx.step_data.get("settling") or []
    if not settling:
        return [(claim, credible)]
    ids = {ev["source"] for ev, _ in credible}
    members = {claim["id"]: (claim, credible)}
    sources = ctx.ledger.sources_by_id()
    for cid in settling:
        other = ctx.ledger.claim(cid)
        if cid in members or _early_support(ledger.supporting(other, sources, CREDIBLE), ledger.contradicting(other, sources, CREDIBLE), other["rounds"], other["rounds"] >= ctx.reg["max_rounds"]):
            continue
        for pairs in (ledger.supporting(other, sources), ledger.contradicting(other, sources)):
            rows = _ask_set(pairs)
            if rows and {ev["source"] for ev, _ in rows} == ids:
                members[cid] = (other, rows)
                break
    order = [c["id"] for c in ctx.ledger.claims]
    return sorted(members.values(), key=lambda m: order.index(m[0]["id"]))


def _verdict(data, cid):
    """One claim's row of an independence reply; a missing or malformed row is None (not independent)."""
    rows = [row for row in _rows(data, "claims") if row.get("claim") == cid]
    if not rows or any(not isinstance(row.get("independent"), bool) for row in rows):
        return None
    return {"independent": all(row["independent"] for row in rows), "rationale": rows[0].get("rationale"), "relations": data.get("relations")}


def _ask_independence(ctx, claim, credible, allowed, n, memo_sig):
    """Ask the independence question once per claim and source set; record relations.

    The ask is one per source set: it lists every claim settling now on those sources and
    returns a verdict for each. A claim the reply gives no valid verdict for is not independent.
    """
    asked = ctx.step_data.setdefault("independence", {})
    memo = f"{claim['id']}|{','.join(memo_sig)}"
    if memo in asked:
        return None
    asked[memo] = True
    sources = ctx.ledger.sources_by_id()
    members = _sharing(ctx, claim, credible)
    ids = sorted({ev["source"] for ev, _ in credible})
    listed = _relation_lines(ctx, set(ids))
    blocks = "\n".join(f"claim {c['id']}: {c['text']}\n{_evidence_rows(c, sources, rows)}" for c, rows in members)
    payload = f"claims that rest on these sources, each with its T1/T2 evidence from distinct publishers:\n{blocks}\nrecorded relations among these sources:\n{listed or '- none recorded'}\nSources that share one origin count once, also when the origin is not listed here: name it in `relations` (`from`: each of those sources, `to`: the origin's name, the same text each time). For each claim, `independent` is true when two or more separate origins remain among its sources.\n"
    naming = workspace.naming_of(ctx)
    step = f"verify.independence.{workspace.ids_tag(ids, naming)}.g{workspace.ids_tag(sorted(c['id'] for c, _ in members), naming)}"
    replies = ctx.step_data.setdefault("independence_replies", {})
    key = _digest(step, payload)
    if key not in replies:
        replies[key] = agents.call(ctx.runner, "verifier", "independence", payload, step, required=("claims",))
    data = replies[key]
    mine = _verdict(data, claim["id"])
    if mine is None:
        _log_independence(ctx, claim, "no valid verdict for this claim in the reply")
        mine = {"independent": False, "rationale": "", "relations": data.get("relations")}
    _record_relations(ctx, claim, allowed, mine, n)
    return mine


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
    if _early_support(sup_c, con_c, n, last):
        # An independence ask now would be spent, and asked again at MIN_ROUNDS_TRUE.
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
    gens = pool_gate.pinned(ctx.ledger.dir, search_step(claim["id"], n), lambda: common.pool_generations(ctx, surfaces))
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


class _Round:
    """What one claim's round has collected: its pages, the fetches still waiting, the search reply.

    `settle_only` marks a claim already at the round cap: it only settles.
    """

    def __init__(self, cid, n, rows=None, waits=(), reply=None, settle_only=False):
        self.cid, self.n, self.rows, self.waits, self.reply, self.settle_only = cid, n, rows or {}, list(waits), reply or {}, settle_only


def _collect(ctx, cid, fatal):
    """One claim's round up to its pages: the search, the key handling, the page reads (a thread of the wave).

    Its evidence asks are not raised here: they list every claim of the wave that read the
    same source, so `_finish` raises them once the whole wave has collected (ADR 0002,
    per-source asks).
    """
    try:
        claim = ctx.ledger.claim(cid)
        if claim["rounds"] >= ctx.reg["max_rounds"]:
            return _Round(cid, claim["rounds"], settle_only=True)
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
            step = search_step(cid, n) + ("" if attempt == 0 else ".again")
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
        return _Round(cid, n, rows, waits, reply)
    except (driver.PoolExhausted, GateFailed) as exc:
        fatal.append(exc)
        return None


def _count_round(ctx, claim, rnd):
    """Count a round whose evidence is all in: its attempts, its pages, the publishers it added."""
    with ctx.ledger.lock:
        claim["rounds"] = rnd.n
        tried = sorted(ctx.ledger.attempts(), key=lambda a: int(a["round"]))
        claim["paradigms_tried"] = list(dict.fromkeys(a["paradigm"] for a in tried if a["claim"] == rnd.cid and a.get("ladder") == "discovery"))
    read_ids = sorted(sid for sid, (row, _) in rnd.rows.items() if row.get("status") == "read")
    with ctx.ledger.lock:
        seen = {s for r in claim.get("round_log", []) for s in r["sources"]}
        claim.setdefault("round_log", []).append({"round": rnd.n, "sources": read_ids, "new_read_sources": len(set(read_ids) - seen), "print": _print(rnd.reply)})
        before = set(claim["round_publishers"][str(rnd.n)])
        claim.setdefault("new_publishers", []).append(len(set(_claim_publishers(ctx, claim)) - before))


def _settle_round(ctx, claim, n):
    status = settle(ctx, claim["id"], n)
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
    return status


def _note_reply(ctx, job, data):
    """Record what an evidence reply said besides its verdicts: ignored instructions, and rows for claims it was not asked about."""
    row, i, _piece, chunk = job
    if data.get("ignored_instructions"):
        ctx.step_data.setdefault("ignored", []).extend({"source": row["id"], "text": str(t)[:200]} for t in data["ignored_instructions"])
    if stray := [v for v in _rows(data, "verdicts") if v.get("claim") not in chunk]:
        print(f"{row['id']} piece {i}: {len(stray)} verdict row(s) name a claim that was not asked about, dropped", file=sys.stderr)


def _finish(ctx, rounds):
    """Take the evidence of a wave's collected rounds, count the whole ones, settle them.

    The evidence asks are one per source: each lists every claim of the wave that read
    the source (at most MAX_CLAIMS_PER_ASK; more claims make more asks). A round is whole
    when its fetches and every ask it appears in have answered; nothing is taken from a
    partial set. A round still waiting asks its next search beside them (`_prime_next`).
    The whole rounds are counted first, then settled together, so claims that rest on the
    same sources share one independence ask. Returns (asks, errors): the asks still
    pending, and the error text of each claim whose round failed.
    """
    order = {c["id"]: i for i, c in enumerate(ctx.ledger.claims)}
    rounds = sorted(rounds, key=lambda r: order[r.cid])
    jobs = _evidence_jobs(ctx, rounds)
    got, wait = driver.gather(jobs, lambda job: (job, _ask_evidence(ctx, job[0], job[1], job[2], [ctx.ledger.claim(c) for c in job[3]])))
    replies = {(job[0]["id"], job[1], job[3]): data for job, data in got}
    asks = list(wait.asks) if wait else []
    errors, whole, noted = {}, [], set()
    for rnd in rounds:
        claim = ctx.ledger.claim(rnd.cid)
        mine = {sid: [(job, replies.get((sid, job[1], job[3]), MISSING)) for job in jobs if job[0]["id"] == sid and rnd.cid in job[3]] for sid in rnd.rows}
        if rnd.waits or any(data is MISSING for pieces in mine.values() for _job, data in pieces):
            asks += rnd.waits + _prime_next(ctx, claim, rnd.n, rnd.reply)
            continue
        for sid, (row, text) in rnd.rows.items():
            _take_verdicts(ctx, claim, row, text, [(job[1], job[2], data) for job, data in mine[sid]])
            for job, data in mine[sid]:
                if data and (sid, job[1], job[3]) not in noted:
                    noted.add((sid, job[1], job[3]))
                    _note_reply(ctx, job, data)
        if not rnd.settle_only:
            _count_round(ctx, claim, rnd)
        whole.append(rnd)
    ctx.step_data["settling"] = [r.cid for r in whole]
    try:
        for rnd in whole:
            try:
                _settle_round(ctx, ctx.ledger.claim(rnd.cid), rnd.n)
            except driver.NeedsAgent as exc:
                asks += exc.asks
            except (driver.AskBudgetExhausted, driver.PoolExhausted, GateFailed):
                raise
            except Exception as exc:  # noqa: BLE001 - one claim's failing round is counted, not fatal
                errors[rnd.cid] = f"{type(exc).__name__}: {exc}"
    finally:
        ctx.step_data.pop("settling", None)
    ctx.ledger.save()
    return asks, errors


_INFLIGHT = set()
_INFLIGHT_LOCK = threading.Lock()


def _guarded_round(ctx, cid, fatal):
    key = (id(ctx.ledger), cid)
    with _INFLIGHT_LOCK:
        if key in _INFLIGHT:
            raise RuntimeError(f"{cid}: the previous round is still running")
        _INFLIGHT.add(key)
    try:
        return _collect(ctx, cid, fatal)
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
        asks, errors = _finish(ctx, [res.value for res in results.values() if res.ok])
        for cid, res in results.items():
            if res.ok and cid not in errors:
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
                    claim["unchecked_reason"] = f"round failed {ROUND_FAILURE_LIMIT} times: {str(errors.get(cid) or res.error)[:200]}"
                failures.pop(cid, None)
        ctx.ledger.save()
        d.save()
        if waiting := driver.waiting(results):
            asks = [*waiting.asks, *asks]
        if asks:
            raise driver.NeedsAgent(asks)
    counts = {}
    for c in ctx.ledger.claims:
        counts[c["status"]] = counts.get(c["status"], 0) + 1
    return PhaseResult(data=counts)

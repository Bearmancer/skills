import re

from .. import agents, domains, driver, ledger, pool_gate, registry
from ..driver import PhaseResult
from . import common

RULES_AUTHORITY = "Authority order for rules: publisher rulebook, then publisher rules or product page, then publisher or designer FAQ, then official errata (supersedes the printed rulebook; note its date), then designer or publisher forum posts. Player-to-player forum posts have kind `forum`. Public pages and the public XML API only; never log in."
RULES_STRATEGY = "easiest strategy to win (every claim in it is a matter of interpretation; attribute each to its holders)"
RULES_BASICS = "the essential rules a new player needs, nothing about setup or endgame scoring unless the strategy needs it"
ASPECTS_PER_PASS = 8
MAX_MIS_TASKS = 3
# The user's own inputs may fill at most this share of the claim budget, so a long
# pasted report cannot crowd out the aspects (ADR 0052).
INPUT_SHARE = 0.5


def _surfaces(ctx):
    cfg = getattr(ctx, "cfg", None)
    providers = getattr(cfg, "providers", None) or getattr(ctx, "providers", None)
    found = registry.filtered_search_surfaces(ctx.reg, ctx.reg["paradigms"], providers)
    if providers and not found:
        raise driver.GateFailed("providers", [f"no discovery surface matches providers {','.join(providers)}"])
    return found


def discovery_surface_lines(ctx):
    rows = []
    for s in _surfaces(ctx):
        routes = "; ".join(f"{kind}: " + ", ".join(registry.mcp_tool(s.server, name) if kind == "mcp" else name for name in names) for kind, names in s.routes.items())
        rows.append(f"- {s.id} ({s.paradigm}, cost {s.cost}{registry.domain_note(s)}) {routes}{registry.key_note(ctx.reg, s)}")
    return "\n".join(rows)


ATTEMPTS_INSTRUCTION = "report every attempt, any route, in `attempts` (the driver logs them): {surface: <surface id>, route: <mcp|cli|post|http|local>, url: <url>, status: <ok|error|blocked|empty>, error_class: <bad_key|out_of_credit|blocked|rate_limit|unavailable|unknown, only with error or blocked; a tool missing from your catalog is reported with code `not available in session` and error_class unavailable>, query_variant: <supporting|opposing|primary|other-language>}"


def _wave_payload(ctx, d, wave, kind, text, step):
    label = "aspect" if kind == "wave" else "cluster"
    return f"topic: {d.state.prompt}\nmode: {d.state.mode}\nclaim: wave{wave}\nround: 1\n{label}: {text}\nsources dir: {ctx.drop_dir} (save each page's text there as <name>.txt; the driver files it as sN.txt)\n{common.read_urls_line(ctx, step)}source kinds: {', '.join(common.source_kinds(ctx.reg))}\n{RULES_AUTHORITY if d.state.mode == 'rules' else ''}\n{domains.prompt_block(ctx.step_data['domain'])}\nsurfaces (use several paradigms):\n{discovery_surface_lines(ctx)}\n{ATTEMPTS_INSTRUCTION}\n"


def _crediter(ctx, st, key, label):
    return lambda claim: _credit(ctx, st, key, label, [claim] if claim else [])


def _credit(ctx, st, key, label, claims):
    """Record which claims a task produced, in run.yaml, so a share holds across resumes.

    A resumed task replays its answered asks and gets its earlier claims back as
    duplicates; counting only new claims per process gave every resume a fresh share
    (the Delhi run spent its whole budget on three aspects). Returns the task's total.
    """
    with ctx.ledger.lock:
        ids = st.setdefault("aspect_claims", {}).setdefault(key, [])
        for c in claims:
            if c["id"] not in ids:
                ids.append(c["id"])
        if label:
            st.setdefault("claims_by_aspect", {})[label[:60]] = len(ids)
        return len(ids)


def _task(ctx, d, wave, name, kind, text, max_new, exhausted):
    step = f"discover.w{wave}.{name}"
    key = "discover-wave" if kind == "wave" else "discover-misconception"
    try:
        surfaces = _surfaces(ctx)
        gens = pool_gate.pinned(ctx.ledger.dir, step, lambda: common.pool_generations(ctx, surfaces))
        reply = {}
        rejected = []
        for attempt in range(2):
            reply = agents.call(ctx.runner, "discovery", key, _wave_payload(ctx, d, wave, kind, text, step), step if attempt == 0 else f"{step}.rotated", {"sources": str(ctx.drop_dir)}, required=("sources",))
            rejected += common.log_reply_attempts(ctx, reply, f"wave{wave}", 1)
            decisions = common.handle_errors(ctx, reply, gens, step)
            if "rate_limited" in decisions:
                raise driver.RateLimited()
            if "retry" not in decisions or attempt:
                break
        st = common.state_ctx(d, "discover", {})
        key = f"w{wave}.{name}"
        label = text if kind == "wave" else None
        credit = _crediter(ctx, st, key, label)
        # Fetches still waiting and the extractions of the pages already read go out
        # in one wave (whole waves, ADR 0033).
        waits = []
        for row, _text in common.take_sources(ctx, reply, pending=waits):
            if credit(None) >= max_new:
                break
            try:
                common.extract_claims(ctx, row, step=f"{step}.{row['id']}", origin="misconception" if kind == "mis" else "discovered", evidence=kind != "mis", max_new=max_new, credit=credit)
            except driver.NeedsAgent as exc:
                waits += exc.asks
        if waits:
            raise driver.NeedsAgent(waits)
        return {"claims": credit(None), "rejected_attempts": rejected}
    except driver.PoolExhausted as exc:
        exhausted.append(exc)
        raise


def _aspects(ctx, d, wave):
    n = ASPECTS_PER_PASS
    extra = f"{RULES_AUTHORITY}\nCover: {RULES_BASICS}; and {RULES_STRATEGY}.\n" if d.state.mode == "rules" and wave == 1 else ""
    payload = f"topic: {d.state.prompt}\nmode: {d.state.mode}\nwave: {wave}\nconcept clusters so far: {'; '.join(ctx.ledger.clusters()) or 'none'}\nmax aspects: {n}\n{extra}"
    data = agents.call(ctx.runner, "author", "aspects", payload, f"aspects.w{wave}", required=("aspects",))
    out = [" ".join(str(a).split()) for a in (data["aspects"] or []) if str(a).strip()][:n]
    if d.state.mode == "rules" and wave == 1 and not any(re.search(r"strateg", a, re.IGNORECASE) for a in out):
        out = out[: max(n - 1, 0)] + [RULES_STRATEGY]
    return out


def _cluster_keys(ctx):
    return {ledger.normalize_text(c) for c in ctx.ledger.clusters()}


def discover(ctx, d):
    common.guard_pools(ctx)
    common.bind_domain(ctx, d)
    st = common.state_ctx(d, "discover", {"pass": 0, "mis_done": [], "inputs_done": False})
    if not st["inputs_done"]:
        cap = max(1, int(ctx.cfg.max_claims * INPUT_SHARE))
        credit = _crediter(ctx, st, "inputs", "the prompt's own inputs")
        waits = []
        for sid in d.state.context.get("inputs", []):
            if credit(None) >= cap:
                break
            try:
                common.extract_input(ctx, d, sid, origin="discovered", step=f"discover.in.{sid}", evidence=True, max_new=cap, credit=credit)
            except driver.NeedsAgent as exc:
                waits += exc.asks  # every input is asked in one wave
        if waits:
            ctx.ledger.save()
            raise driver.NeedsAgent(waits)
        st["inputs_done"] = True
        ctx.ledger.save()
    while len(ctx.ledger.claims) < ctx.cfg.max_claims:
        wave = st["pass"] + 1
        plan = st.setdefault("plans", {}).get(str(wave))
        if plan is None:
            aspects = _aspects(ctx, d, wave)
            last_new = set(st.get("last_new", []))
            fresh = [c for c in ctx.ledger.clusters() if ledger.normalize_text(c) in last_new and ledger.normalize_text(c) not in st["mis_done"]][:MAX_MIS_TASKS]
            mis = [d.state.prompt] if wave == 1 else fresh
            plan = {f"a{i}": ["wave", a] for i, a in enumerate(aspects, 1)}
            plan.update({f"m{i}": ["mis", m] for i, m in enumerate(mis, 1)})
            st["plans"][str(wave)] = plan
        tasks = {name: tuple(task) for name, task in plan.items()}
        aspect_names = [name for name in tasks if tasks[name][0] == "wave"]
        # Every aspect gets an equal share of the cap, so no part of the prompt
        # crowds the others out (ADR 0037).
        share = st.setdefault("shares", {}).get(str(wave))
        if share is None:
            share = max(1, -(-ctx.cfg.max_claims // max(len(aspect_names), 1)))
            st["shares"][str(wave)] = share
        tasks = {name: (*task, share) if len(task) == 2 else task for name, task in tasks.items()}
        if not tasks and wave > 1:
            break
        before_clusters = _cluster_keys(ctx)
        before_claims = len(ctx.ledger.claims)
        exhausted = []
        results, _size = driver.run_wave(
            {name: name for name in tasks},
            lambda name, w=wave, tasks=tasks, exhausted=exhausted: _task(ctx, d, w, name, *tasks[name], exhausted),
            timeout=driver.WAVE_TIMEOUT,
        )
        common.raise_exhausted(exhausted)
        st["claims"] = len(ctx.ledger.claims)
        if asks := driver.waiting(results):
            ctx.ledger.save()
            raise asks
        for name in tasks:
            if tasks[name][0] == "mis" and results[name].ok:
                st["mis_done"].append(ledger.normalize_text(tasks[name][1]))
        ctx.ledger.save()
        new = _cluster_keys(ctx) - before_clusters
        st["last_new"] = sorted(new)
        st["pass"] = wave
        d.save()
        if aspect_names and all(results[name].ok and (results[name].value or {}).get("claims", 0) >= share for name in aspect_names):
            break  # every aspect reached its share
        if len(ctx.ledger.claims) <= before_claims:
            break  # a pass that adds no new claim ends discovery
    if not ctx.ledger.claims:
        raise RuntimeError("discovery produced no claims")
    return PhaseResult(data={"passes": st["pass"], "clusters": len(ctx.ledger.clusters()), "claims": len(ctx.ledger.claims), "claim_budget_hit": len(ctx.ledger.claims) >= ctx.cfg.max_claims})

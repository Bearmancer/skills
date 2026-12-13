from .. import driver, infer_mode, ledger
from ..driver import PhaseResult
from . import discover, ingest, ship, verify, write


def _infer(ctx, d):
    declared = d.state.context.get("mode_override")
    if declared:
        return PhaseResult(data={"reason": "declared with --mode"}, mode=declared)
    mode, reason = infer_mode.infer_mode(d.state.prompt)
    return PhaseResult(data={"reason": reason}, mode=mode)


PHASE_FUNCTIONS = {
    "infer_mode": _infer,
    "ingest": ingest.ingest,
    "extract": ingest.extract,
    "discover": discover.discover,
    "verify": verify.verify,
    "write": write.write,
    "conformance": write.conformance,
    "layout": write.layout,
    "render": ship.render_pages,
    "gates": ship.gates,
    "publish": ship.publish,
    "live_check": ship.live_check,
}


def _settle_ask_budget(ctx, d, brake="asks"):
    """At the ask ceiling, the deadline or the spawn cap: stop asking and settle the open claims.

    A claim that meets the ledger's own true rule after `verify.MIN_ROUNDS_TRUE`
    rounds keeps what it earned; every
    other open claim becomes `unchecked`, which asserts nothing about the
    evidence (ADR 0037). A true or untrue claim that no longer meets the bar
    counts as open.
    """
    sources = ctx.ledger.sources_by_id()
    attempts = ctx.ledger.attempts()
    ledger.reopen_unmet(ctx.ledger.claims, sources)
    settled_true = settled_unchecked = 0
    for c in ctx.ledger.claims:
        ledger.sync_rounds(c, attempts)
        if c["status"] != "open":
            continue
        short = c["rounds"] < verify.MIN_ROUNDS_TRUE
        if short or ledger.true_violations(c, sources):
            c["status"] = "unchecked"
            # SKILL.md: `unchecked_reason` names why verification stopped. A brake never
            # settles `true` before MIN_ROUNDS_TRUE rounds, the bar `verify.settle` keeps.
            why = f"after {c['rounds']} of the {verify.MIN_ROUNDS_TRUE} rounds a true claim needs" if short and not ledger.true_violations(c, sources) else "before the claim met the bar"
            c["unchecked_reason"] = f"gathering stopped at the {brake} brake {why}"
            settled_unchecked += 1
        else:
            c["status"] = "true"
            settled_true += 1
    ctx.ledger.save()
    d.state.context["ask_budget_exhausted"] = True
    d.state.context.setdefault("brakes", [])
    if brake not in d.state.context["brakes"]:
        d.state.context["brakes"].append(brake)
    d.save()
    return PhaseResult(
        data={
            "ask_budget": "exhausted",
            "brake": brake,
            "settled_true": settled_true,
            "settled_unchecked": settled_unchecked,
        }
    )


def _stop_claiming(ctx, d):
    """Discovery's half of the brakes is spent: keep the claims made so far, open,
    for verify, which has the other half (ADR 0052)."""
    ctx.ledger.save()
    brakes = d.state.context.setdefault("brakes", [])
    if "claim-share" not in brakes:
        brakes.append("claim-share")
    d.save()
    if not ctx.ledger.claims:
        raise RuntimeError("discovery made no claim before its half of the clock and batches ran out")
    return PhaseResult(data={"stopped": "claim-share", "claims": len(ctx.ledger.claims)})


def make_handlers(ctx):
    def handler_for(name, fn):
        def handle(d):
            # Only the gathering phases are capped; entering one restores the
            # ceiling (it counts gathering asks only), and every other phase clears it.
            if ctx.runner is not None:
                ctx.runner.max_asks = ctx.cfg.max_asks if name in driver.CEILING_PHASES else None
                # The deadline and the spawn cap bind the gathering phases only (ADR 0052).
                ctx.runner.gathering = name in driver.CEILING_PHASES
                ctx.runner.phase = name
            try:
                return fn(ctx, d)
            except driver.BudgetSpent as exc:
                if exc.brake == "claim-share":
                    return _stop_claiming(ctx, d)
                return _settle_ask_budget(ctx, d, exc.brake)
            except driver.AskBudgetExhausted:
                return _settle_ask_budget(ctx, d)

        return handle

    return {name: handler_for(name, fn) for name, fn in PHASE_FUNCTIONS.items()}

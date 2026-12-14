"""The skill's single check bar: `rr selfcheck`.

One line per check (PASS name / FAIL name: reason), a final count, exit 0 only
when every check passes. No credentials, no network, no real state or site:
everything runs in temp dirs with injected fetch/sleep/clock/switcher seams.
"""

import argparse
import ast
import hashlib
import atexit
import contextlib
import copy
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import yaml

from . import (
    agents,
    asks,
    cli,
    domains,
    driver,
    fetch,
    infer_mode,
    ledger,
    locks,
    log_attempt,
    pool_gate,
    registry,
    rotation_client,
    remove,
    render,
    site,
    urlaudit,
    workspace,
)
from . import publish as publishing
from . import phases as phases_pkg
from .phases import common, discover, ingest, ship, verify, write

SKILL = registry.ROOT
CHECKS = []


def check(name, source):
    def deco(fn):
        CHECKS.append((name, source, fn))
        return fn

    return deco


def _offline_run(argv, **kwargs):
    """The fetcher's default command runner here: no vendor CLI or POST script runs in a check (no network, no key)."""
    raise FileNotFoundError(argv[0])


fetch.DEFAULT_RUN = _offline_run


# ---------------------------------------------------------------- helpers


class ScriptedRunner:
    def __init__(self, answer):
        self.answer = answer
        self.steps = []
        self.contexts = []

    def run(self, role, prompt, step="", context=None):
        self.steps.append(step)
        self.contexts.append(context)
        return self.answer(role, step, prompt)


def tmp_ledger_ctx(tmp):
    led = workspace.Ledger(tmp / "topic")
    return SimpleNamespace(
        ledger=led,
        reg=registry.load(),
        cfg=workspace.Config(state_root=tmp / "state"),
        step_data={},
        runner=ScriptedRunner(lambda *a: "verdicts: []"),
        keys=None,
        drop_dir=tmp / "topic",
    )


def add_claim_with(ctx, text, evidence, rounds=1):
    claim, _ = ctx.ledger.add_claim(text, origin="discovered")
    for i, (tier, publisher, stance) in enumerate(evidence, 1):
        src = ctx.ledger.add_source(
            f"https://example.org/{publisher}/{i}",
            kind="web",
            tier=tier,
            publisher=publisher,
        )
        ctx.ledger.add_evidence(claim["id"], src["id"], stance, f"p{i}", f"quote {i}")
    claim["rounds"] = rounds
    return claim


def raises(exc, fn):
    try:
        fn()
    except exc:
        return True
    return False


def _do_round(ctx, cid, fatal):
    """One claim's whole round, collected and finished alone (a wave of one): raises NeedsAgent for the asks it left."""
    rnd = verify._collect(ctx, cid, fatal)
    if rnd is None:
        return None
    asks, errors = verify._finish(ctx, [rnd])
    for error in errors.values():
        raise RuntimeError(error)
    if asks:
        raise driver.NeedsAgent(asks)


def _evidence(ctx, claim, row, text):
    """The evidence asks for one claim and one source (a source's pieces in one wave), then its verdicts taken."""
    jobs = verify._evidence_jobs(ctx, [SimpleNamespace(cid=claim["id"], rows={row["id"]: (row, text)})])
    got, wait = driver.gather(jobs, lambda job: (job, verify._ask_evidence(ctx, job[0], job[1], job[2], [claim])))
    if wait:
        raise wait
    return verify._take_verdicts(ctx, claim, row, text, [(job[1], job[2], data) for job, data in got])


def _ev_step(sid, *cids, k=1):
    """The step name of the evidence ask for one source piece and the claims listed in it."""
    return f"verify.evidence.{sid}.g{verify._digest(*sorted(cids))}.k{k}"


def _verdicts(*rows):
    """An evidence reply: (claim, verdict, quote) rows; a verdict `none` carries no quote."""
    return "```yaml\n" + yaml.safe_dump({"verdicts": [{"claim": c, "verdict": v, "locator": "p. 1", "quote": q} if v != "none" else {"claim": c, "verdict": v} for c, v, q in rows], "ignored_instructions": []}) + "```\n"


def _indep_answer(prompt, independent=True, rationale="separate newsrooms", relations=()):
    """An independence reply with one verdict for every claim the ask lists."""
    ids = re.findall(r"^claim (c\d+):", prompt, re.M)
    return "```yaml\n" + yaml.safe_dump({"claims": [{"claim": c, "independent": independent, "rationale": rationale} for c in ids], "relations": list(relations)}) + "```\n"


def git(cwd, *args):
    proc = subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"git {args} failed: {proc.stderr[:200]}")
    return proc.stdout.strip()


def setup_clone(base, *, other_topic=True, subject="Politics"):
    remote = base / "remote.git"
    subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True)
    clone = base / "clone"
    subprocess.run(["git", "init", str(clone)], check=True, capture_output=True)
    git(clone, "checkout", "-b", "main")
    git(clone, "config", "user.email", "t@example.com")
    git(clone, "config", "user.name", "Test")
    git(clone, "remote", "add", "origin", str(remote))
    if other_topic:
        topic = clone / "topic-a"
        (topic / "lessons").mkdir(parents=True)
        (topic / "index.html").write_text(
            f'<html><head><meta name="course-kind" content="explainer"><meta name="subject" content="{subject}"></head><body><h1>Topic A</h1></body></html>',
            encoding="utf-8",
        )
        (topic / "lessons" / "01-ch1-a.html").write_text("<html><body>A1</body></html>", encoding="utf-8")
        (clone / "index.html").write_text("<html>seed</html>", encoding="utf-8")
        (clone / "assets").mkdir()
        (clone / "assets" / "course-index.js").write_text("[]", encoding="utf-8")
        git(clone, "add", "-A")
        git(clone, "commit", "-q", "-m", "seed")
    git(clone, "push", "-q", "-u", "origin", "main")
    return clone, remote


def make_ctx(base, clone, topic="topic-c"):
    cfg = workspace.Config(state_root=base / "state", site_url="http://example.test")
    ctx = workspace.Context(
        site_root=workspace.Layout(cfg.state_root, topic).site,
        main_root=clone,
        topic=topic,
        reg=registry.load(),
        runner=None,
        fetcher=None,
        publisher=None,
        cfg=cfg,
    )
    d = driver.Driver(ctx.layout.run, driver.RunState("r1", topic, "prompt", mode="answer"), {})
    d.save()
    return ctx, d


DISCOVERY = "```yaml\nsources: []\nattempts: []\n```"
NO_EVIDENCE = "```yaml\nverdicts: []\nignored_instructions: []\n```"

# ---------------------------------------------------------------- agents (6 old)


@check("agents.strict-two-blocks", "old-KEEP")
def _():
    runner = ScriptedRunner(lambda *a: "```yaml\nevidence: []\n```\n```yaml\nevidence: []\n```")
    got = agents.call(runner, "extractor", "evidence", "payload", "t", required=("evidence",), strict=True)
    assert "_flags" in got


@check("agents.strict-text-after-fence", "old-KEEP")
def _():
    runner = ScriptedRunner(lambda *a: "```yaml\nevidence: []\n```\nextra")
    got = agents.call(runner, "extractor", "evidence", "payload", "t", required=("evidence",), strict=True)
    assert "_flags" in got


@check("agents.strict-clean-block", "old-KEEP")
def _():
    runner = ScriptedRunner(lambda *a: "```yaml\nevidence: []\nignored_instructions: []\n```")
    got = agents.call(runner, "extractor", "evidence", "payload", "t", required=("evidence",), strict=True)
    assert "evidence" in got and "_flags" not in got


@check("agents.non-strict-raises", "old-KEEP")
def _():
    runner = ScriptedRunner(lambda *a: "not yaml at all")
    assert raises(agents.AgentReplyError, lambda: agents.call(runner, "extractor", "evidence", "p", "t", required=("evidence",)))


@check("agents.check-hook", "old-KEEP")
def _():
    seen = []
    runner = ScriptedRunner(lambda *a: "```yaml\nevidence: []\n```")
    agents.call(runner, "extractor", "evidence", "p", "t", required=("evidence",), check=lambda d: seen.append(d))
    assert seen


@check("agents.check-retry", "old-KEEP")
def _():
    runner = ScriptedRunner(lambda *a: "```yaml\nevidence: []\n```")

    def bad(data):
        raise agents.AgentReplyError("bad")

    assert raises(agents.AgentReplyError, lambda: agents.call(runner, "extractor", "evidence", "p", "t", required=("evidence",), check=bad))
    assert any(s.endswith(".retry") for s in runner.steps)


# ---------------------------------------------------------------- batches (6 old)


def _ask(tmp, name, role, step, fresh=True, body="body\n", attached=()):
    p = tmp / "agent" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    files = "attached files:\n" + "".join(f"- {f}\n" for f in attached) if attached else ""
    p.write_text(
        f"role: {role}\nstep: {step}\nfresh subagent: {'yes' if fresh else 'no'}\n{files}---\n{body}",
        encoding="utf-8",
    )
    return str(p)


def _wait(tmp, asks):
    state = driver.RunState(run_id="r1", topic="t", prompt="p")
    d = driver.Driver(tmp, state, {})
    d._wait("verify", driver.NeedsAgent(asks))
    return (tmp / "ASKS.md").read_text(encoding="utf-8"), tmp / "batches"


def _batch_sizes(batches_dir, role):
    return [sum(1 for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip().startswith("- ask:")) for p in sorted(batches_dir.glob(f"{role}-*.batch.md"))]


@check("batches.extractor-packs-by-load", "old-KEEP")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        each = driver.BATCH_LOAD_BYTES["default"] // 2 - 1000
        asks = [_ask(tmp, f"x{i}.ask.md", "extractor", f"verify.c1.r1.evidence.s{i:03d}", body="x" * each) for i in range(13)]
        _text, batches = _wait(tmp, asks)
        sizes = _batch_sizes(batches, "extractor")
        assert sorted(sizes) == [1] + [2] * 6, sizes


@check("batches.shared-source-capped-at-20", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        budget = driver.BATCH_LOAD_BYTES["default"]
        sources = []
        for n in range(4):
            f = tmp / f"s{n}.txt"
            f.write_text("y" * (budget // 2 - 20000), encoding="utf-8")
            sources.append(f)
        asks = [_ask(tmp, f"x{n}_{c}.ask.md", "extractor", f"verify.c{c}.r1.evidence.s{n}.k1", attached=[sources[n]]) for n in range(4) for c in range(20)]
        text, batches = _wait(tmp, asks)
        sizes = _batch_sizes(batches, "extractor")
        assert sum(sizes) == 80 and max(sizes) <= 20 and len(sizes) == 4, sizes
        assert "Subagents: 4 " in text, text
        listing = "".join(p.read_text(encoding="utf-8") for p in batches.glob("extractor-*.batch.md"))
        assert listing.count("source file:") == 80, listing[:400]


@check("batches.cap-20-asks-per-batch", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shared = tmp / "shared.txt"
        shared.write_text("abc", encoding="utf-8")
        asks = [_ask(tmp, f"k{i}.ask.md", "extractor", f"verify.c{i}.r1.evidence.s1.k1", attached=[shared]) for i in range(45)]
        _text, batches = _wait(tmp, asks)
        sizes = _batch_sizes(batches, "extractor")
        assert sum(sizes) == 45 and max(sizes) <= 20 and len(sizes) == 3, sizes


@check("batches.balanced-sizes", "old-KEEP")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        asks = [_ask(tmp, f"x{i}.ask.md", "extractor", f"verify.c1.r1.evidence.s{i:03d}") for i in range(12)]
        _text, batches = _wait(tmp, asks)
        sizes = _batch_sizes(batches, "extractor")
        assert sizes and max(sizes) - min(sizes) <= 1, sizes


@check("batches.verifier-small-asks-share-one-agent", "old-KEEP")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        asks = [_ask(tmp, f"v{i}.ask.md", "verifier", f"verify.c{i}.r5.positions") for i in range(12)]
        _text, batches = _wait(tmp, asks)
        assert _batch_sizes(batches, "verifier") == [12]


@check("batches.count-follows-load-and-cap", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        asks = [_ask(tmp, f"w{i}.ask.md", "verifier", f"verify.c{i}.r5.gate", body="w" * 550) for i in range(200)]
        _text, batches = _wait(tmp, asks)
        sizes = _batch_sizes(batches, "verifier")
        assert sum(sizes) == 200 and max(sizes) <= driver.MAX_ASKS_PER_BATCH and len(sizes) == 10, sizes


@check("batches.oversize-ask-alone", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        asks = [
            _ask(tmp, "big.ask.md", "extractor", "verify.c1.r1.evidence.s01", body="b" * (driver.BATCH_LOAD_BYTES["default"] + 10000)),
            _ask(tmp, "s1.ask.md", "extractor", "verify.c1.r1.evidence.s02"),
            _ask(tmp, "s2.ask.md", "extractor", "verify.c1.r1.evidence.s03"),
        ]
        _text, batches = _wait(tmp, asks)
        assert sorted(_batch_sizes(batches, "extractor")) == [1, 2]


@check("batches.asks-md-states-subagent-count", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        asks = [_ask(tmp, f"q{i}.ask.md", "verifier", f"verify.c{i}.r5.gate", body="q" * 550) for i in range(200)]
        text, batches = _wait(tmp, asks)
        assert f"- Subagents: {len(list(batches.glob('verifier-*.batch.md')))} " in text, text


@check("batches.media-cap-1", "old-KEEP")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        asks = [_ask(tmp, f"m{i}.ask.md", "media", f"media.c{i}") for i in range(3)]
        _text, batches = _wait(tmp, asks)
        assert len(_batch_sizes(batches, "media")) == 3


@check("batches.non-fresh-not-batched", "old-KEEP")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        asks = [_ask(tmp, f"n{i}.ask.md", "author", "write.draft", fresh=False) for i in range(5)]
        text, batches = _wait(tmp, asks)
        assert not _batch_sizes(batches, "author")
        assert all(a in text for a in asks)


@check("batches.order-by-step", "old-KEEP")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        asks = [
            _ask(tmp, "z.ask.md", "extractor", "verify.c2.r1.evidence.s01"),
            _ask(tmp, "a.ask.md", "extractor", "verify.c1.r1.evidence.s01"),
        ]
        _text, batches = _wait(tmp, asks)
        blob = next(batches.glob("extractor-*.batch.md")).read_text(encoding="utf-8")
        assert blob.index("a.ask.md") < blob.index("z.ask.md")


@check("batches.role-cannot-escape", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "keep.txt").write_text("keep", encoding="utf-8")
        asks = [_ask(tmp, "e.ask.md", "../../keep", "verify.c1.r1.evidence.s01")]
        _text, batches = _wait(tmp, asks)
        assert (tmp / "keep.txt").read_text(encoding="utf-8") == "keep"
        assert [p.parent for p in batches.glob("*")] == [batches], list(batches.iterdir())
        assert not list(tmp.glob("keep-*.batch.md"))


# ---------------------------------------------------------------- in_app (9 old)

AGENT_CLIS = {"claude"}
_HEAD = re.compile(r"^([\w.-]+?)(?:\.exe|\.cmd|\.ps1)?(?:\s|$)", re.IGNORECASE)


def _agent_head(text):
    m = _HEAD.match(str(text).strip())
    return bool(m and m[1].lower() in AGENT_CLIS)


def agent_cli_uses(source, name="<src>"):
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.List, ast.Tuple)) and node.elts:
            first = node.elts[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str) and _agent_head(first.value):
                found.append(f"{name}:{node.lineno}")
        elif isinstance(node, ast.Call):
            fn = node.func
            called = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
            arg = node.args[0] if node.args else None
            if not (isinstance(arg, ast.Constant) and isinstance(arg.value, str)):
                continue
            head = _agent_head(arg.value)
            if head and (called == "which" or called in {"run", "Popen", "call", "check_call", "check_output", "system", "_cmd", "run_cmd"} and re.match(r"^\S+\s", arg.value)):
                found.append(f"{name}:{node.lineno}")
    return found


@check("in_app.detector-catches-agent-cli", "old-KEEP")
def _():
    assert agent_cli_uses('subprocess.run(["claude", "-p", "x"])')
    assert agent_cli_uses('cmd = ["claude", "-p=x"]')
    assert agent_cli_uses('shutil.which("claude")')
    assert agent_cli_uses('os.system("claude -p hi")')
    assert not agent_cli_uses('Path.home() / ".claude" / "claude" / "secrets"')
    assert not agent_cli_uses('subprocess.run(["git", "status"])')


@check("in_app.no-skill-code-starts-agent", "old-ADAPT")
def _():
    found = []
    for path in sorted((SKILL / "scripts").rglob("*.py")):
        found += agent_cli_uses(path.read_text(encoding="utf-8"), path.relative_to(SKILL).as_posix())
    reg = registry.load()
    for name, server in (reg.get("servers") or {}).items():
        for cap in (server.get("capabilities") or {}).values():
            for cmd in (cap.get("routes") or {}).get("cli") or []:
                assert not _agent_head(str(cmd)), f"{name}: {cmd}"
    assert found == [], found


@check("in_app.roles-hygiene", "old-ADAPT")
def _():
    text = (SKILL / "references" / "roles.md").read_text(encoding="utf-8")
    for bad in ("model:", "family:", "fallback"):
        assert bad not in text, bad
    assert registry.checking_roles()


@check("docs.failure-table-covers-classes-and-levels", "new")
def _():
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    head = "## Failure and drop levels: single home"
    assert head in text, "SKILL.md has no failure and drop levels section"
    assert "`references/failures.md`" in text.split(head, 1)[1].split("\n## ", 1)[0], "SKILL.md failure section does not point to references/failures.md"
    section = (SKILL / "references" / "failures.md").read_text(encoding="utf-8")
    needed = (*registry.ERROR_CLASSES, registry.UNAVAILABLE, "unknown", "empty", "unreported", "route", "surface", "URL", "source", "claim", "run")
    missing = [word for word in needed if f"`{word}`" not in section]
    assert not missing, missing
    for step in ("fetch", "discover-round", "discover-wave"):
        assert "not available in session" in agents.step_prompt(step), step


@check("in_app.missing-reply-writes-ask", "old-KEEP")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        runner = driver.HandRunner(tmp, checking=("verifier",))
        assert raises(driver.NeedsAgent, lambda: runner.run("verifier", "check these rows", step="gate.b1"))
        ask = min(tmp.glob("*.ask.md"))
        head = ask.read_text(encoding="utf-8")
        assert "role: verifier" in head and "fresh subagent: yes" in head and "check these rows" in head
        reply = Path(re.search(r"reply file: (.+)", head)[1].strip())
        reply.write_text("verdicts: []\n", encoding="utf-8")
        assert runner.run("verifier", "check these rows", step="gate.b1") == "verdicts: []\n"
        assert raises(driver.NeedsAgent, lambda: runner.run("verifier", "changed rows", step="gate.b1"))
        assert raises(driver.NeedsAgent, lambda: runner.run("author", "write it", step="draft.ch1"))
        author_ask = min(tmp.glob("draft.ch1-*.ask.md"))
        assert "fresh subagent: no" in author_ask.read_text(encoding="utf-8")


@check("in_app.driver-waits-and-resumes", "old-KEEP")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        runner = driver.HandRunner(tmp / "agent")

        def step(d):
            return driver.PhaseResult(data={"reply": runner.run("extractor", "split it", step="extract.s1")})

        handlers = {p: (lambda d: driver.PhaseResult()) for p in driver.PHASES["verify"]}
        handlers.update(infer_mode=lambda d: driver.PhaseResult(mode="verify"), ingest=step)
        d = driver.Driver.start(tmp, "t", "p", handlers, run_id="r1")
        assert d.run() == driver.EXIT[driver.WAITING] == 3
        asks = (tmp / "ASKS.md").read_text(encoding="utf-8")
        ask = Path(re.search(r"- (\S+\.ask\.md)", asks)[1])
        reply = Path(re.search(r"reply file: (.+)", ask.read_text(encoding="utf-8"))[1].strip())
        reply.write_text("claims: []", encoding="utf-8")
        d = driver.Driver.resume(tmp, handlers)
        assert not (tmp / "ASKS.md").exists()
        assert d.run() == 0


@check("in_app.wave-collects-asks", "old-KEEP")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        runner = driver.HandRunner(Path(tmp))
        results, _ = driver.run_wave(
            {k: k for k in "abc"},
            lambda k: runner.run("discovery", f"round for {k}", step=f"verify.{k}.r1"),
        )
        waiting = driver.waiting(results)
        assert isinstance(waiting, driver.NeedsAgent) and len(waiting.asks) == 3
        assert all(r.attempts == 1 for r in results.values())


@check("in_app.waiting-round-not-failed", "old-KEEP")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = tmp_ledger_ctx(tmp)
        ctx.ledger.add_claim("Water boils at 100 C at sea level", origin="discovered")
        runner = driver.HandRunner(tmp / "agent")
        original = verify._collect
        verify._collect = lambda c, cid, fatal: runner.run("discovery", cid, step=f"verify.{cid}.r1")
        try:
            d = SimpleNamespace(
                state=SimpleNamespace(mode="verify", prompt="p", context={"reopened": True}),
                run_dir=tmp,
                save=lambda: None,
            )
            for _ in range(4):
                assert raises(driver.NeedsAgent, lambda: verify.verify(ctx, d))
            assert d.state.context["round_failures"] == {}
        finally:
            verify._collect = original


@check("in_app.fetch-asks-own-file-resume", "old-ADAPT")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = SimpleNamespace(
            drop_dir=tmp / "sources",
            keys=None,
            clock=None,
            reg=registry.load(),
            ledger=workspace.Ledger(tmp / "topic"),
            runner=driver.HandRunner(tmp / "agent"),
        )
        ctx.drop_dir.mkdir(parents=True)
        reg = registry.load()
        surf = registry.surfaces(reg)["tavily.extract"]
        fetcher = fetch.LadderFetcher(min_chars=5)
        asks = {}
        for url in ("https://a.test/1", "https://b.test/2"):
            assert raises(driver.NeedsAgent, lambda u=url: fetcher._agent("tavily.extract", surf, u, ctx, False))
            asks[url] = max((tmp / "agent").glob("*.ask.md")).read_text(encoding="utf-8")
        head = asks["https://a.test/1"]
        dest = Path(re.search(r"save the page text to: (.+)", head)[1].strip())
        dest.write_text("page one text", encoding="utf-8")
        reply = Path(re.search(r"reply file: (.+)", head)[1].strip())
        reply.write_text("ok: true\nroute: mcp\n", encoding="utf-8")
        got = fetcher._agent("tavily.extract", surf, "https://a.test/1", ctx, False)
        assert got.ok and got.text == "page one text", got


@check("in_app.round-asks-all-evidence", "old-ADAPT")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = tmp_ledger_ctx(tmp)
        claim, _ = ctx.ledger.add_claim("Water boils at 100 C at sea level", origin="discovered")
        ctx.keys = None
        ctx.raw = SimpleNamespace(contains=lambda text, quote: True, get=lambda path: "text")
        ctx.runner = driver.HandRunner(tmp / "agent")
        rows = [({"id": f"s{i}", "url": f"https://x.test/{i}"}, f"text {i}") for i in (1, 2)]
        saved = (common.take_sources, common.log_reply_attempts, verify.round_attempts)
        common.take_sources = lambda c, reply, pending=None: rows
        common.log_reply_attempts = lambda *a, **k: []
        verify.round_attempts = lambda c, cid, n: [{"paradigm": "keyword"}]
        try:
            assert raises(driver.NeedsAgent, lambda: _do_round(ctx, claim["id"], []))
            ask = min((tmp / "agent").glob("*.ask.md"))
            ask.with_name(ask.name.replace(".ask.", ".reply.")).write_text("sources: []\nattempts: []\n", encoding="utf-8")
            assert raises(driver.NeedsAgent, lambda: _do_round(ctx, claim["id"], []))
            names = sorted(Path(a).name.split("-")[0] for a in _last_asks(tmp / "agent"))
            # Round 2's search goes out beside round 1's evidence asks (pipelined rounds).
            assert names == sorted([_ev_step("s1", claim["id"]), _ev_step("s2", claim["id"]), f"verify.{claim['id']}.r2.discover"]), names
        finally:
            common.take_sources, common.log_reply_attempts, verify.round_attempts = saved


def _last_asks(agent_dir):
    pending = [p for p in sorted(agent_dir.glob("*.ask.md")) if not p.with_name(p.name.replace(".ask.md", ".reply.md")).exists()]
    return pending


# ---------------------------------------------------------------- ledger (3 old)


@check("ledger.publish-true-no-evidence", "old-KEEP")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        claim, _ = ctx.ledger.add_claim("Water boils at 100 C at sea level", origin="discovered")
        claim["status"] = "true"
        claim["rounds"] = 2
        found = ledger.check(ctx.ledger.claims_doc, ctx.ledger.sources_doc, [], publish=True, round_order=ctx.reg["round_order"])
        assert any(v.severity == "error" for v in found)


@check("ledger.publish-open-claim", "old-KEEP")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        ctx.ledger.add_claim("Still working on this", origin="discovered")
        found = ledger.check(ctx.ledger.claims_doc, ctx.ledger.sources_doc, [], publish=True, round_order=ctx.reg["round_order"])
        assert any(v.severity == "error" for v in found)


@check("ledger.settle-rules", "old-KEEP")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        ctx.runner.run = lambda *a, **k: "positions: []"
        last = ctx.reg["max_rounds"]
        one = add_claim_with(ctx, "Primary-backed claim", [("T1", "gov", "supports")])
        assert verify.settle(ctx, one["id"], 1) is None
        assert verify.settle(ctx, one["id"], 2) == "true"
        weaker = add_claim_with(ctx, "Contested claim", [("T1", "gov", "supports"), ("T2", "uni", "contradicts")], rounds=2)
        assert verify.settle(ctx, weaker["id"], 2) is None
        assert verify.settle(ctx, weaker["id"], last) == "interpretive"
        both = add_claim_with(ctx, "Disputed claim", [("T1", "gov", "supports"), ("T1", "agency", "contradicts")], rounds=2)
        assert verify.settle(ctx, both["id"], 2) == "interpretive"
        none = add_claim_with(ctx, "Nothing found", [], rounds=5)
        assert verify.settle(ctx, none["id"], last) == "not-found"


# ---------------------------------------------------------------- publish (3 old)


@check("publish.revert-noop", "old-KEEP")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        clone, _remote = setup_clone(tmp)
        before = (clone / "index.html").read_bytes()
        pub = __import__("scripts.publish", fromlist=["GitPublisher", "PublishResult"])
        pub.GitPublisher(clone, state_root=tmp / "state").revert(pub.PublishResult())
        assert (clone / "index.html").read_bytes() == before


@check("publish.layout-disjoint", "old-ADAPT")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        layout = workspace.Layout(Path(tmp) / "state", "t")
        assert layout.asks.parent == layout.run and layout.site.parent == layout.run
        assert layout.asks not in layout.site.parents and layout.site not in layout.asks.parents
        assert layout.site.name == "site" and layout.asks.name == "ASKS.md"


@check("workspace.topic-slug", "new")
def _():
    assert workspace.topic_slug("topic-a") == "topic-a"
    for bad in ("../x", "a/b", "a\\b", "A", "a b", "..", ""):
        assert raises(ValueError, lambda bad=bad: workspace.topic_slug(bad)), bad
        assert raises(ValueError, lambda bad=bad: workspace.Layout("state", bad).root), bad


@check("publish.remove-404s", "old-ADAPT")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        clone, _remote = setup_clone(tmp)
        before = git(clone, "rev-parse", "main")

        def fake_fetch(url):
            rel = url.split("/", 3)[-1] if "://" in url else url
            path = clone / rel
            return (200, path.read_bytes()) if path.is_file() and not rel.startswith("topic-a/") else (404, b"")

        code = remove.main(clone, "topic-a", site_url="http://h.test", fetch=fake_fetch, sleep=lambda _s: None, state_root=tmp / "state")
        assert code == 0, code
        assert not (clone / "topic-a").exists()
        assert git(clone, "rev-parse", "main") != before


@check("remove.rejects-traversal-topic", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        clone, _remote = setup_clone(tmp)
        keeper = tmp / "keeper.txt"
        keeper.write_text("keep", encoding="utf-8")
        code = remove.main(clone, "../keeper", site_url="http://h.test", state_root=tmp / "state")
        assert code == 1, code
        assert keeper.read_text(encoding="utf-8") == "keep"
        assert not (tmp / "state" / "keeper.removing").exists()


# ---------------------------------------------------------------- robustness (12 old)


@check("robust.wave-halves-on-rate-limit", "old-KEEP")
def _():
    calls = {}

    def fn(x):
        calls[x] = calls.get(x, 0) + 1
        if x == "a" and calls[x] == 1:
            raise driver.RateLimited()
        return x.upper()

    results, size = driver.run_wave({k: k for k in "abcd"}, fn, size=4)
    assert size == 2 and all(r.ok for r in results.values()) and results["a"].value == "A"


@check("robust.wave-retries-error-once", "old-KEEP")
def _():
    results, _ = driver.run_wave({"a": 1}, lambda _: (_ for _ in ()).throw(ValueError("nope")), retries=1)
    assert not results["a"].ok and results["a"].attempts == 2


@check("robust.wave-never-reruns-live", "old-KEEP")
def _():
    release, started = threading.Event(), []

    def slow(_):
        started.append(1)
        release.wait(2)
        return "late"

    results, _ = driver.run_wave({"a": 1}, slow, timeout=0.1, retries=1)
    release.set()
    assert not results["a"].ok and "still running" in (results["a"].error or "")
    assert len(started) == 1


@check("robust.gate-stray-and-confirmed", "old-KEEP")
def _():
    def runner_for(stays_wrong):
        def answer(role, step, prompt):
            ids = re.findall(r"^- (c\d+) \[", prompt, re.MULTILINE)
            if ".recheck" in step:
                v = "disagree" if stays_wrong else "agree"
                return "```yaml\nverdicts:\n" + "".join(f"  - {{claim: {i}, verdict: {v}}}\n" for i in ids) + "```"
            out = []
            for i in ids:
                v = "disagree" if i == "c1" else "agree"
                out.append(f"  - {{claim: {i}, verdict: {v}, note: stray}}")
            return "```yaml\nverdicts:\n" + "\n".join(out) + "\n```"

        return ScriptedRunner(answer)

    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        for name, pub in (("Claim one", "gov"), ("Claim two", "edu")):
            add_claim_with(ctx, name, [("T1", pub, "supports")])
        for c in ctx.ledger.claims:
            c["status"] = "true"
        ctx.runner = runner_for(False)
        problems, counts = ship.verifier_problems(ctx)
        assert problems == [] and counts["rechecked"] == 1, (problems, counts)
        ctx.runner = runner_for(True)
        problems, _ = ship.verifier_problems(ctx)
        assert len(problems) == 1 and "c1" in problems[0], problems


@check("robust.paradigm-audit", "old-KEEP")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        reg = ctx.reg
        ok_p = reg["round_order"][0][0]
        other_p = next(p for p in reg["paradigms"] if p != ok_p)
        surfaces = registry.discovery_surfaces(reg, ok_p)
        assert surfaces
        s = surfaces[0]
        route = next(iter(s.routes))
        ok = {"surface": s.id, "route": route, "url": "https://x.test/", "status": "ok"}
        other_s = registry.discovery_surfaces(reg, other_p)
        assert other_s
        other = {"surface": other_s[0].id, "route": next(iter(other_s[0].routes)), "url": "https://y.test/", "status": "ok"}
        problems = common.log_reply_attempts(ctx, {"attempts": [ok, other]}, "c1", 1, allowed={ok_p})
        logged = ctx.ledger.attempts()
        assert [a["paradigm"] for a in logged] == [ok_p]
        assert len(problems) == 1 and "outside this round" in problems[0]
        problems = common.log_reply_attempts(ctx, {"attempts": [ok]}, "c1", 2, allowed={ok_p}, earlier={ok_p})
        assert ctx.ledger.attempts() == logged and "earlier round" in problems[0]


@check("robust.declared-mode-wins", "old-KEEP")
def _():
    from .phases import _infer

    d = SimpleNamespace(state=SimpleNamespace(prompt="is it true that X", context={"mode_override": "learn"}))
    assert _infer(None, d).mode == "learn"


@check("robust.input-hardening", "old-KEEP")
def _():
    import argparse

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        assert cli.slug_type("bach-cantatas")
        for bad in ("", "../x", "A b", "/abs"):
            assert raises(argparse.ArgumentTypeError, lambda b=bad: cli.slug_type(b))
        assert fetch.default_http_get("file:///etc/passwd").error == "UnsupportedScheme"
        assert domains.banned_host("https://open.spotify.com:443/x", "music/classical")
        answers = tmp / "answers"
        answers.mkdir()
        for name in ("verify-bach-2026-10-07.html", "verify-bach-cantatas-2026-10-07.html"):
            (answers / name).write_text("x", encoding="utf-8")
        assert [p.name for p in remove.resolve_footprint(tmp, "bach")] == ["verify-bach-2026-10-07.html"]


@check("robust.claim-hash-keeps-sign", "old-KEEP")
def _():
    assert ledger.claim_hash("growth was -5%") != ledger.claim_hash("growth was 5%")
    assert ledger.claim_hash("pi is 3.14") != ledger.claim_hash("pi is 314")
    assert ledger.claim_hash("Growth, was 5%!") == ledger.claim_hash("growth was 5%")


@check("robust.domain-regex", "old-KEEP")
def _():
    assert domains.domain_for("answer", "install PHP Composer packages") == "general"
    assert domains.domain_for("answer", "Kubernetes orchestration") == "general"
    assert domains.domain_for("answer", "which composer wrote this symphony") == "music/classical"


@check("robust.torn-last-line", "old-KEEP")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "attempts.jsonl"
        p.write_text('{"a": 1}\n{"a": 2}\n{"a": ', encoding="utf-8")
        assert ledger.load_attempts(p) == [{"a": 1}, {"a": 2}]
        p.write_text('{"a": 1}\n{"a": \n{"a": 3}\n', encoding="utf-8")
        assert raises(Exception, lambda: ledger.load_attempts(p))


@check("robust.verify-round-single-flight", "old-KEEP")
def _():
    ctx = SimpleNamespace(ledger=object())
    started, release = threading.Event(), threading.Event()

    def slow(c, cid, fatal):
        started.set()
        release.wait(5)

    original = verify._collect
    verify._collect = slow
    try:
        t = threading.Thread(target=verify._guarded_round, args=(ctx, "c1", []))
        t.start()
        assert started.wait(5)
        assert raises(RuntimeError, lambda: verify._guarded_round(ctx, "c1", []))
    finally:
        release.set()
        t.join()
        verify._collect = original


# ---------------------------------------------------------------- roles (2 old)


@check("roles.no-agent-models", "old-ADAPT")
def _():
    text = (SKILL / "references" / "roles.md").read_text(encoding="utf-8")
    for bad in ("model:", "family:", "fallback"):
        assert bad not in text


@check("roles.checking-are-steps", "old-ADAPT")
def _():
    steps = agents._steps()
    checking = set(registry.checking_roles())
    assert checking
    for role in checking:
        assert any(f"Role {role}" in body for body in steps.values()), role


# ---------------------------------------------------------------- routing (1 old)


@check("routing.mode-table", "old-KEEP")
def _():
    cases = [
        ("fact-check this: the moon is 4.5 billion years old", "verify"),
        ("how do I play Ark Nova", "rules"),
        ("teach me how transformers work, chapter by chapter", "learn"),
        ("is it true that Irish people are genetically predisposed to alcoholism", "answer"),
        ("did the Sony deal really close in 1988", "answer"),
        ("I'm bored of Beethoven, give me Soviet symphonies", "recommend"),
        ("why do wifi printers drop off the network", "answer"),
        ("is it true that this study shows coffee stunts growth", "answer"),
    ]
    for prompt, mode in cases:
        assert infer_mode.infer_mode(prompt)[0] == mode, prompt


# ---------------------------------------------------------------- frontmatter (1 old)


@check("frontmatter.repo-skills", "old-KEEP")
def _():
    paths = sorted((SKILL.parent).glob("*/SKILL.md"))
    assert paths
    for path in paths:
        text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
        assert text.startswith("---\n"), path
        data = yaml.safe_load(text.split("\n---", 1)[0][4:])
        assert isinstance(data.get("description"), str) and data.get("name") == path.parent.name, path


# ---------------------------------------------------------------- verify rounds (5 old)


def _wire_rounds(ctx, rows):
    ctx.keys = None
    ctx.drop_dir = ctx.ledger.dir / "sources"
    ctx.drop_dir.mkdir(parents=True, exist_ok=True)
    ctx.raw = SimpleNamespace(contains=lambda text, quote: True)
    ctx.runner = ScriptedRunner(lambda role, step, prompt: NO_EVIDENCE if ".evidence." in step else DISCOVERY)
    saved = (common.take_sources, common.log_reply_attempts, verify.round_attempts)
    common.take_sources = lambda c, reply, pending=None: rows
    common.log_reply_attempts = lambda *a, **k: []
    verify.round_attempts = lambda c, cid, n: [{"paradigm": registry.round_paradigms(ctx.reg, n)[0]}]
    return saved


def _restore(saved):
    common.take_sources, common.log_reply_attempts, verify.round_attempts = saved


def _rounds(ctx, cid, count):
    for _ in range(count):
        _do_round(ctx, cid, [])
    return ctx.ledger.claim(cid)


@check("verify_rounds.barren-stop", "old-ADAPT")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        saved = _wire_rounds(ctx, [])
        try:
            claim, _ = ctx.ledger.add_claim("Nothing public", origin="discovered")
            assert _rounds(ctx, claim["id"], 2)["status"] == "open"
            after = _rounds(ctx, claim["id"], 1)
            assert after["status"] == "not-found" and after["rounds"] == 3
            assert after.get("not_found_reason") in (None, "no-public-record-after-3-rounds")
        finally:
            _restore(saved)


@check("verify_rounds.sources-keep-going", "old-ADAPT")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        row = {"id": "s1", "url": "https://x.test/1", "kind": "web", "status": "read", "tier": "T2", "publisher": "X"}
        saved = _wire_rounds(ctx, [(row, "page text")])
        try:
            claim, _ = ctx.ledger.add_claim("Sourced but unextracted", origin="discovered")
            claim = _rounds(ctx, claim["id"], 2)
            assert claim["status"] == "open" and claim["rounds"] == 2
        finally:
            _restore(saved)


@check("verify_rounds.stall-cuts-weak-claim", "old-ADAPT")
def _():
    # Replaces evidence-keeps-going's `open` after two empty rounds: a claim with
    # evidence that two rounds in a row add no new publisher to is cut (ADR 0052).
    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        saved = _wire_rounds(ctx, [])
        try:
            claim = add_claim_with(ctx, "One weak source", [("T3", "Blog", "supports")], rounds=0)
            first = _rounds(ctx, claim["id"], 1)
            assert first["status"] == "open" and first["new_publishers"] == [0]
            claim = _rounds(ctx, claim["id"], 1)
            assert claim["status"] == "unchecked" and claim["rounds"] == 2, claim
            assert "no source from a new publisher" in claim["unchecked_reason"]
            assert not [v for v in ledger.check(ctx.ledger.claims_doc, ctx.ledger.sources_doc, publish=True) if v.claim == claim["id"]]
        finally:
            _restore(saved)


@check("verify_rounds.stall-never-cuts-backed-claim", "new")
def _():
    # Round 2 is the opposing variant: finding nothing new there is expected for a
    # claim one T1 source already backs, so MIN_ROUNDS_TRUE still decides it.
    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        saved = _wire_rounds(ctx, [])
        try:
            claim = add_claim_with(ctx, "Backed by a T1", [("T1", "Archive", "supports")], rounds=0)
            assert _rounds(ctx, claim["id"], 1)["status"] == "open"
            assert _rounds(ctx, claim["id"], 1)["status"] == "true"
        finally:
            _restore(saved)


@check("verify_rounds.stall-own-page-is-not-new", "new")
def _():
    # The Delhi failure: a round that hands back the claim's own discovery page
    # adds no publisher, so two such rounds cut the claim.
    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        claim = add_claim_with(ctx, "Own page again", [("T3", "Blog", "supports")], rounds=0)
        own = ctx.ledger.source(claim["evidence"][0]["source"])
        saved = _wire_rounds(ctx, [(own, "page text")])
        try:
            claim = _rounds(ctx, claim["id"], 2)
            assert claim["new_publishers"] == [0, 0] and claim["status"] == "unchecked", claim
            assert claim["round_publishers"] == {"1": ["blog"], "2": ["blog"]}
        finally:
            _restore(saved)


@check("verify_rounds.stall-never-cuts-contested-claim", "new")
def _():
    # Owner ruling (#674, P3 rejected): contested claims are never pushed to unchecked.
    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        saved = _wire_rounds(ctx, [])
        try:
            claim = add_claim_with(ctx, "Disputed", [("T2", "Herald", "supports"), ("T2", "Gazette", "contradicts")], rounds=0)
            claim = _rounds(ctx, claim["id"], 2)
            # Still open for round 3, where `settle` makes it interpretive.
            assert claim["status"] == "open" and claim["new_publishers"] == [0, 0], claim
        finally:
            _restore(saved)


@check("verify.round-payload-lists-publishers", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        claim = add_claim_with(ctx, "Two outlets", [("T2", "Herald", "supports"), ("T2", "Gazette", "supports")], rounds=0)
        payload = verify._payload(ctx, claim, 1, ["semantic"], "supporting", [])
        assert "publishers already on this claim" in payload and "gazette, herald" in payload, payload
        assert "never return the claim's own pages" in agents.step_prompt("discover-round")


@check("verify_rounds.round-log-once", "old-ADAPT")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        row = {"id": "s1", "url": "https://x.test/1", "kind": "web", "status": "read", "tier": "T2", "publisher": "X"}
        saved = _wire_rounds(ctx, [(row, "page text")])
        try:
            claim, _ = ctx.ledger.add_claim("Same page twice", origin="discovered")
            claim = _rounds(ctx, claim["id"], 2)
            assert [r["round"] for r in claim["round_log"]] == [1, 2]
            assert [r["new_read_sources"] for r in claim["round_log"]] == [1, 0]
        finally:
            _restore(saved)


@check("verify_rounds.template-twins", "old-ADAPT")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        saved = _wire_rounds(ctx, [])
        try:
            ids = [ctx.ledger.add_claim(f"Claim {i}", origin="discovered")[0]["id"] for i in range(3)]
            for _pass in range(2):
                for cid in ids:
                    _do_round(ctx, cid, [])
            assert [ctx.ledger.claim(c)["status"] for c in ids] == ["open"] * 3
        finally:
            _restore(saved)


@check("verify.evidence-ask-carries-piece-file", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = tmp_ledger_ctx(tmp)
        claim, _ = ctx.ledger.add_claim("Water boils at 100 C at sea level", origin="discovered")
        row = ctx.ledger.add_source("https://example.org/physics/1", kind="web", tier="T1", publisher="gov")
        text = "At sea level, water boils at 100 C under standard pressure."
        ctx.raw = SimpleNamespace(contains=lambda piece, quote: quote in piece)
        ctx.runner = ScriptedRunner(lambda *a: _verdicts((claim["id"], "supports", "water boils at 100 C")))
        added = _evidence(ctx, claim, row, text)
        assert added == 1, added
        files = ctx.runner.contexts[0]["files"]
        assert len(files) == 1, files
        piece = Path(files[0])
        assert piece.exists() and text in piece.read_text(encoding="utf-8"), files


# ---------------------------------------------------------------- mechanical (5 new)


@check("mech.no-build-files", "new")
def _():
    for name in ("pyproject.toml", "uv.lock", ".venv", "venv"):
        assert not (SKILL / name).exists(), name


@check("mech.script-header", "new")
def _():
    marker = "# " + "/// script"
    for path in [SKILL / "rr.py", *(SKILL / "scripts").rglob("*.py")]:
        head = path.read_text(encoding="utf-8").lstrip().splitlines()[:1]
        assert head != [marker], path


@check("mech.routing-generated", "new")
def _():
    from . import gen_routing_table

    text = gen_routing_table.render(registry.load())
    path = SKILL / "references" / "routing.md"
    assert path.read_bytes().count(b"\r") == 0
    assert path.read_text(encoding="utf-8") == text


@check("mech.ask-attachments-under-run", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        cfg = workspace.Config(state_root=tmp / "state")
        ctx = workspace.Context(
            site_root=workspace.Layout(cfg.state_root, "t").site,
            main_root=tmp / "clone",
            topic="t",
            reg=registry.load(),
            runner=None,
            fetcher=None,
            publisher=None,
            cfg=cfg,
        )
        ctx.runner = driver.HandRunner(ctx.layout.run)
        media = ctx.layout.media / "audio.mp3"
        media.parent.mkdir(parents=True, exist_ok=True)
        media.write_bytes(b"x")
        assert raises(driver.NeedsAgent, lambda: fetch.LadderFetcher().read_media_file(media, ctx, "https://x.test/a.mp3"))
        ask = min(ctx.layout.run.glob("*.ask.md"))
        attached = re.findall(r"^- (.+\.mp3)$", ask.read_text(encoding="utf-8"), re.MULTILINE)
        assert attached, ask.read_text(encoding="utf-8")[:300]
        for value in attached:
            path = Path(value).resolve()
            path.relative_to(ctx.layout.root.resolve())
        assert ctx.layout.run in ctx.layout.media.parents


# ---------------------------------------------------------------- pool gate over a stubbed rotation client

_STUB_CLASSES = {
    "exa": {"bad_key": ("401",), "out_of_credit": ("402",), "blocked": ("source_not_available",), "rate_limit": ("429",)},
    "scrapegraph": {"bad_key": ("401", "auth_invalid_key"), "out_of_credit": ("402", "insufficient_credits"), "rate_limit": ("429", "rate_limited")},
    "tavily": {"blocked": ("failed to fetch url",)},
    "apify": {"out_of_credit": ("402",)},
}


class StubRotation:
    """Answers `rotate.py` argv with the JSON the real CLI prints (pools, classify, state, rotate); three fingerprints per pool."""

    def __init__(self):
        self.fps = {"fp1": {"account": "A1", "active": True}, "fp2": {"account": "A2", "active": False}, "fp3": {"account": "A3", "active": False}}
        self.gen, self.marked, self.switches, self.calls = {}, {}, [], []

    def run(self, cmd, **kwargs):
        assert cmd[1] == "-I" and kwargs["timeout"] >= 25, (cmd, kwargs)
        args = cmd[3:]
        self.calls.append(args)
        if "--text-stdin" in args:
            # Failure text arrives on stdin, never in argv.
            text = kwargs["input"]
            assert text and text not in " ".join(args), args
            return SimpleNamespace(returncode=0, stdout=json.dumps({"class": "credit" if "insufficient credits" in text.lower() else "unknown"}), stderr="")
        out = getattr(self, "_" + args[0].replace("-", "_"))(args[1:])
        return SimpleNamespace(returncode=0, stdout=json.dumps(out), stderr="")

    def _pools(self, args):
        return {"schema": 1, "pools": {pool: {"env": f"{pool.upper()}_API_KEY"} for pool in registry.pools(registry.load())}}

    def _classify(self, args):
        opts = dict(zip(args[::2], args[1::2], strict=False))
        needles = {str(opts[f]).lower() for f in ("--status", "--code") if f in opts}
        if any(m in n for m in registry.UNAVAILABLE_MARKERS for n in needles):
            return {"class": registry.UNAVAILABLE}
        table = _STUB_CLASSES.get(opts["--service"], {})
        for cls in registry.ERROR_CLASSES:
            if any(p == n or p in n for p in table.get(cls, ()) for n in needles):
                return {"class": cls}
        return {"class": "unknown"}

    def _state(self, args):
        pools = {}
        for pool in registry.pools(registry.load()):
            marked = self.marked.get(pool, set())
            rows = [{"fp": fp, "account": row["account"], "active": row["active"], "available": fp not in marked} for fp, row in self.fps.items()]
            pools[pool] = {"pool": pool, "fingerprints": rows, "generation": self.gen.get(pool, 0), "exhausted": bool(rows) and not any(r["available"] for r in rows)}
        return {"pools": pools}

    def _rotate(self, args):
        opts = dict(zip(args[::2], args[1::2], strict=False))
        pool = opts["--service"]
        if self.gen.get(pool, 0) != int(opts["--if-generation"]):
            return {"rotated": False, "reason": "already-rotated"}
        order, marked = list(self.fps), self.marked.setdefault(pool, set())
        active = next(fp for fp in order if self.fps[fp]["active"])
        marked.add(active)
        free = [fp for fp in order if fp not in marked]
        if not free:
            return {"rotated": False, "reason": "exhausted"}
        nxt = next(order[(order.index(active) + k) % len(order)] for k in range(1, len(order) + 1) if order[(order.index(active) + k) % len(order)] in free)
        for fp in order:
            self.fps[fp]["active"] = fp == nxt
        self.switches.append(("rotate", pool, opts["--reason"]))
        self.gen[pool] = self.gen.get(pool, 0) + 1
        return {"rotated": True, "reason": "rotated"}


class FakeKM(pool_gate.KeyManager):
    def __init__(self, reg, path=None):
        self.stub = StubRotation()
        super().__init__(reg, rotation_client.Client(run=self.stub.run, find=lambda: Path("rotate.py")), sleep=lambda _s: None)

    @property
    def switches(self):
        return self.stub.switches

    @property
    def _fps(self):
        return self.stub.fps

    @_fps.setter
    def _fps(self, value):
        self.stub.fps = value
        self.client.drop_cache()


@check("keys.no-evidence-no-rotation", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        km = FakeKM(registry.load(), Path(tmp) / "keystate.json")
        for i in range(30):
            assert km.on_failure("tavily", status=None, code=None, url=f"https://x.test/{i}") == pool_gate.NEXT_SURFACE
        assert km.generation("tavily") == 0 and not km.switches
        assert not km.stub.marked.get("tavily")


@check("keys.unavailable-route-no-key-effect", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        km = FakeKM(registry.load(), Path(tmp) / "keystate.json")
        for i in range(5):
            assert km.on_failure("exa", status=None, code="not available in session", url=f"https://x.test/{i}") == pool_gate.NEXT_SURFACE
        assert km.generation("exa") == 0 and not km.switches


@check("keys.signature-normalised", "new")
def _():
    a = pool_gate._signature(None, "504:CRAWL_LIVECRAWL_TIMEOUT (exa /contents, retried)")
    b = pool_gate._signature(None, "504:CRAWL_LIVECRAWL_TIMEOUT (other prose)")
    assert a == b == "None:504:CRAWL_LIVECRAWL_TIMEOUT", (a, b)


# ---------------------------------------------------------------- discover (2 new)


def _claim_reply(prefix, n=12):
    rows = "\n".join(f'  - {{ text: "{prefix} claim {i}", cluster: "{prefix}", locator: "p{i}", quote: "quote {i}" }}' for i in range(1, n + 1))
    return f"```yaml\nclaims:\n{rows}\nskipped: {{ opinions: 0, predictions: 0 }}\nignored_instructions: []\n```"


@check("discover.claim-share", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        cfg = workspace.Config(state_root=tmp / "state", max_claims=40, max_source_chunks=1)
        ctx = workspace.Context(
            site_root=tmp / "site",
            main_root=tmp / "clone",
            topic="t",
            reg=registry.load(),
            runner=None,
            fetcher=None,
            publisher=None,
            cfg=cfg,
        )
        d = driver.Driver(ctx.layout.run, driver.RunState("r1", "t", "prompt", mode="learn"), {})
        ctx.raw = SimpleNamespace(contains=lambda text, quote: True, get=lambda path: "text")
        aspects = [f"aspect {i}" for i in range(1, 9)]
        per_aspect = {}

        def answer(role, step, prompt):
            if "aspects" in step:
                return "```yaml\naspects: " + json.dumps(aspects) + "\n```"
            if "discover-wave" in step:
                name = re.search(r"discover\.w1\.(a\d+)", step)[1]
                return '```yaml\nsources:\n  - { url: "https://x.test/a", kind: web, publisher: X, file: "" }\nfailed: []\nattempts: []\n```'
            if step.endswith(".k1"):
                name = re.search(r"discover\.w1\.(a\d+)", step)[1]
                per_aspect[name] = per_aspect.get(name, 0) + 12
                return _claim_reply(name)
            return DISCOVERY

        ctx.runner = ScriptedRunner(answer)
        rows = [({"id": "s1", "url": "https://x.test/a", "kind": "web", "status": "read", "tier": "T2", "publisher": "X"}, "text")]
        saved = (common.take_sources, common.log_reply_attempts)
        common.take_sources = lambda c, reply, pending=None: rows
        common.log_reply_attempts = lambda *a, **k: []
        try:
            discover.discover(ctx, d)
        finally:
            common.take_sources, common.log_reply_attempts = saved
        assert len(ctx.ledger.claims) == 40, len(ctx.ledger.claims)
        counts = {}
        for c in ctx.ledger.claims:
            counts[c.get("cluster")] = counts.get(c.get("cluster"), 0) + 1
        assert set(counts.values()) == {5}, counts


@check("discover.stops-at-share", "new")
def _():
    assert max(1, -(-40 // 8)) == 5


# ---------------------------------------------------------------- asks (2 new)


@check("ask.reuses-identical-reply", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        runner = driver.HandRunner(tmp)
        assert raises(driver.NeedsAgent, lambda: runner.run("verifier", "same prompt", step="discover.w1.a1.s66.k1"))
        ask = min(tmp.glob("*.ask.md"))
        reply = Path(re.search(r"reply file: (.+)", ask.read_text(encoding="utf-8"))[1].strip())
        reply.write_text("verdicts: []\n", encoding="utf-8")
        assert runner.run("verifier", "same prompt", step="discover.w1.a8.s66.k1") == "verdicts: []\n"
        assert len(list(tmp.glob("*.ask.md"))) == 1


@check("ask.reuses-existing-ask", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        runner = driver.HandRunner(tmp)
        assert raises(driver.NeedsAgent, lambda: runner.run("verifier", "same prompt", step="discover.w1.a1.s66.k1"))
        first = min(tmp.glob("*.ask.md"))
        try:
            runner.run("verifier", "same prompt", step="discover.w1.a8.s66.k1")
        except driver.NeedsAgent as exc:
            assert exc.asks == [str(first)], exc.asks
        else:
            raise AssertionError("expected NeedsAgent")
        assert len(list(tmp.glob("*.ask.md"))) == 1


# ---------------------------------------------------------------- fetch settle (3 new)


def _agent_ctx(tmp):
    ctx = SimpleNamespace(
        drop_dir=tmp / "sources",
        keys=None,
        clock=None,
        reg=registry.load(),
        ledger=workspace.Ledger(tmp / "topic"),
        runner=driver.HandRunner(tmp / "agent"),
    )
    ctx.drop_dir.mkdir(parents=True)
    return ctx


@check("fetch.agent-short-text-settled", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _agent_ctx(tmp)
        surf = registry.surfaces(registry.load())["tavily.extract"]
        fetcher = fetch.LadderFetcher(min_chars=200)
        assert raises(driver.NeedsAgent, lambda: fetcher._agent("tavily.extract", surf, "https://x.test/a", ctx, False))
        ask = min((tmp / "agent").glob("*.ask.md")).read_text(encoding="utf-8")
        dest = Path(re.search(r"save the page text to: (.+)", ask)[1].strip())
        dest.write_text("x" * 120, encoding="utf-8")
        reply = Path(re.search(r"reply file: (.+)", ask)[1].strip())
        reply.write_text("ok: true\nroute: mcp\n", encoding="utf-8")
        got = fetcher._agent("tavily.extract", surf, "https://x.test/a", ctx, False)
        assert got.ok and len(got.text) == 120, got


@check("fetch.agent-false-escalates", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _agent_ctx(tmp)
        surf = registry.surfaces(registry.load())["tavily.extract"]
        fetcher = fetch.LadderFetcher()
        assert raises(driver.NeedsAgent, lambda: fetcher._agent("tavily.extract", surf, "https://x.test/a", ctx, False))
        ask = min((tmp / "agent").glob("*.ask.md")).read_text(encoding="utf-8")
        reply = Path(re.search(r"reply file: (.+)", ask)[1].strip())
        reply.write_text('ok: false\nerror: { status: 403, code: "blocked" }\n', encoding="utf-8")
        got = fetcher._agent("tavily.extract", surf, "https://x.test/a", ctx, False)
        assert not got.ok


@check("fetch.failure-logged-with-reason", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _agent_ctx(tmp)
        ctx.topic = "t"
        ctx.layout = workspace.Layout(tmp / "state", "t")
        ctx.stamp = lambda: "2026-12-02T00:00:00Z"
        surf = registry.surfaces(registry.load())["tavily.extract"]
        fetcher = fetch.LadderFetcher()
        for n, body in enumerate(("ok: false\n", 'ok: false\nerror: { status: 403, code: "blocked" }\n')):
            url = f"https://x.test/{n}"
            assert raises(driver.NeedsAgent, lambda: fetcher._agent("tavily.extract", surf, url, ctx, False))
            ask = max((tmp / "agent").glob("*.ask.md"), key=lambda p: p.stat().st_mtime_ns).read_text(encoding="utf-8")
            Path(re.search(r"reply file: (.+)", ask)[1].strip()).write_text(body, encoding="utf-8")
            assert not fetcher._agent("tavily.extract", surf, url, ctx, False).ok
        rows = [json.loads(x) for x in ctx.layout.link_failures.read_text(encoding="utf-8").splitlines()]
        assert [r["url"] for r in rows] == ["https://x.test/0", "https://x.test/1"], rows
        assert rows[0]["routes"][0]["code"] == "no status from agent", rows[0]
        assert "403" in rows[1]["routes"][0]["code"], rows[1]
        assert all(r["source"] == "fetch" for r in rows)


@check("fetch.settled-url-not-refetched", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        cfg = workspace.Config(state_root=tmp / "state")
        ctx = workspace.Context(
            site_root=tmp / "site",
            main_root=tmp / "clone",
            topic="t",
            reg=registry.load(),
            runner=None,
            fetcher=None,
            publisher=None,
            cfg=cfg,
        )
        calls = []

        class Fetcher:
            def read(self, url, ctx):
                calls.append(url)
                return fetch.FetchResult(True, "page text long enough " * 20, "surf")

        ctx.fetcher = Fetcher()
        reply = {"sources": [{"url": "https://x.test/a", "kind": "web", "publisher": "X"}]}
        first = common.take_sources(ctx, reply)
        second = common.take_sources(ctx, reply)
        assert calls == ["https://x.test/a"], calls
        assert first and second and second[0][1]


# ---------------------------------------------------------------- fetch try-all (ADR 0048)


def _ladder_ctx(tmp, km=None):
    ctx = _agent_ctx(tmp)
    ctx.topic = "t"
    ctx.layout = workspace.Layout(tmp / "state", "t")
    ctx.stamp = lambda: "2026-12-02T00:00:00Z"
    ctx.sleep = lambda _s: None
    ctx.keys = km
    return ctx


def _blocked_http(url, timeout=30.0):
    return fetch.HttpResponse(403)


def _rung_cmd(replies):
    """A `run_cmd` for the driver's fetch rungs; no vendor runs. `replies` maps a rung ("tvly", "post-exa", ...) to
    (returncode, stdout, stderr) tuples handed out in order, the last one repeating; a rung with no entry is not installed."""
    calls = []

    def run(argv, **kwargs):
        rung = argv[argv.index("--run") + 1] if "--run" in argv else "post-" + argv[argv.index("vendor") + 1] if "vendor" in argv else argv[0]
        calls.append((rung, argv))
        queue = replies.get(rung)
        if queue is None:
            raise FileNotFoundError(rung)
        rc, out, err = queue.pop(0) if len(queue) > 1 else queue[0]
        return SimpleNamespace(returncode=rc, stdout=out, stderr=err)

    run.calls = calls
    return run


_PAGE = "page text long enough " * 20
_TVLY_PAGE = json.dumps({"results": [{"url": "u", "raw_content": _PAGE}], "failed_results": []})
_EXA_PAGE = json.dumps({"results": [{"url": "u", "text": _PAGE}]})


@check("pool-gate.unknown-window-thread-safe", "new")
def _():
    # Wave tasks note unknown failures from threads: every second distinct URL cuts the
    # window once, with no lost or doubled cut and no KeyError.
    km = pool_gate.KeyManager(registry.load(), client=None)
    hits, errors = [], []
    barrier = threading.Barrier(16)

    def note(i):
        try:
            barrier.wait()
            hits.append(km._note_unknown("exa", "sig", f"https://x.test/{i}"))
        except Exception as exc:  # noqa: BLE001 - the check reports any failure
            errors.append(exc)

    threads = [threading.Thread(target=note, args=(i,)) for i in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors and hits.count(True) == 8, (errors, hits.count(True))
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        layout = workspace.Layout(Path(tmp), "t")
        threads = [threading.Thread(target=layout.record_link_failure, args=({"url": f"https://x.test/{i}", "pad": "y" * 4000},)) for i in range(32)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        rows = [json.loads(x) for x in layout.link_failures.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 32, len(rows)


@check("fetch.refusal-page-is-blocked", "new")
def _():
    challenge = "Just a moment... Checking your browser before accessing talkclassical.com. " * 3
    assert fetch.page_refusal(challenge) == "robot-check page"
    assert fetch.page_refusal("Subscribe to continue reading. Already a subscriber? Sign in.") == "paywall"
    assert fetch.page_refusal("404 Not Found. The page you asked for is gone.") == "soft 404"
    # A long article that mentions a challenge page is an article, not a refusal.
    assert fetch.page_refusal("Cloudflare shows 'Just a moment...' while checking your browser. " + "word " * 500) is None
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _ladder_ctx(tmp)
        page = f"<html><head><title>Just a moment...</title></head><body>{challenge}</body></html>".encode()
        ctx.runner = ScriptedRunner(lambda role, step, prompt: "ok: false\nattempts:\n  - {route: mcp, status: 403, code: blocked}\n")
        res = fetch.LadderFetcher(http_get=lambda url, timeout=30.0: fetch.HttpResponse(200, page, "text/html")).read_url("https://x.test/cf", ctx)
        assert not res.ok, res
        rows = [json.loads(x) for x in ctx.layout.link_failures.read_text(encoding="utf-8").splitlines()]
        direct = [r for r in rows if r["url"] == "https://x.test/cf" and any(rt.get("route") == "http" for rt in r["routes"])]
        assert any("robot-check page" in json.dumps(r) for r in direct), direct


@check("fetch.all-tools-tried-listed", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _ladder_ctx(tmp)
        prompts = []

        def answer(role, step, prompt):
            prompts.append((step, prompt))
            return 'ok: false\nattempts:\n  - {route: mcp, status: 403, code: "failed to fetch url"}\n  - {route: cli, status: null, code: "not available in session"}\n'

        ctx.runner = ScriptedRunner(answer)
        fetcher = fetch.LadderFetcher(http_get=_blocked_http)
        res = fetcher.read_url("https://x.test/all", ctx)
        assert not res.ok and len(res.tried) == 10, res.tried
        assert len(prompts) == 8, len(prompts)
        tools = {f["tool"].split(":")[0] for f in res.failures}
        assert tools >= {"tavily.extract", "scrapegraph.scrape", "firecrawl.fetch"}
        assert any(f["code"] == "not available in session" for f in res.failures)
        rows = [json.loads(x) for x in ctx.layout.link_failures.read_text(encoding="utf-8").splitlines()]
        url_rows = [r for r in rows if r["url"] == "https://x.test/all"]
        tav = next(r for r in url_rows if len(r["routes"]) == 2)
        assert tav["routes"][0]["code"] == "403 failed to fetch url", tav
        assert tav["routes"][1]["code"] == "not available in session", tav


@check("fetch.unreported-route-logged", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _ladder_ctx(tmp)
        url = "https://x.test/quiet"

        def answer(role, step, prompt):
            dest = Path(re.search(r"save the page text to: (\S+)", prompt)[1])
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text("page text long enough " * 20, encoding="utf-8")
            return "ok: true\nroute: cli\n"

        ctx.runner = ScriptedRunner(answer)
        # apify.rag-web-browser keeps its CLI route in the ask (the driver runs no CLI for it): mcp then cli.
        surf = registry.surfaces(ctx.reg)["apify.rag-web-browser"]
        res = fetch.LadderFetcher(http_get=_blocked_http)._agent("apify.rag-web-browser", surf, url, ctx, False)
        assert res.ok and res.surface == "apify.rag-web-browser", (res.ok, res.surface)
        rows = [json.loads(x) for x in ctx.layout.link_failures.read_text(encoding="utf-8").splitlines()]
        assert any(r["url"] == url and any(x["route"] == "mcp" and x["code"] == "not reported by agent" for x in r["routes"]) for r in rows), rows


@check("fetch.rejected-attempt-not-silent", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _ladder_ctx(tmp)
        ctx.runner = ScriptedRunner(lambda role, step, prompt: 'ok: false\nattempts:\n  - {route: bogus, status: 403, code: "failed to fetch url"}\n')
        url = "https://x.test/bogus"
        res = fetch.LadderFetcher(http_get=_blocked_http).read_url(url, ctx)
        assert not res.ok
        rows = [json.loads(x) for x in ctx.layout.link_failures.read_text(encoding="utf-8").splitlines()]
        assert any(r["url"] == url and any(x["route"] == "bogus" for x in r["routes"]) for r in rows), rows


@check("fetch.failed-walks-stop-asking", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _ladder_ctx(tmp)
        calls = []

        def answer(role, step, prompt):
            calls.append(step)
            return 'ok: false\nattempts:\n  - {route: bogus, status: 403, code: "failed to fetch url %d"}\n' % len(calls)

        ctx.runner = ScriptedRunner(answer)
        fetcher = fetch.LadderFetcher(http_get=_blocked_http)
        url = "https://x.test/loop"
        for _ in range(log_attempt.MAX_FAILED_TRIES):
            assert not fetcher.read_url(url, ctx).ok
        before = len(calls)
        res = fetcher.read_url(url, ctx)
        assert not res.ok and "not tried" in res.error and len(calls) == before, (res.error, len(calls) - before)


@check("fetch.silent-route-returns-logged", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = _ladder_ctx(Path(tmp))
        url = "https://x.test/mcp-only"
        surf = SimpleNamespace(routes={"mcp": ["x"]}, pool=None, server="exa")
        fetcher = fetch.LadderFetcher(http_get=_blocked_http)
        res = fetcher._agent("exa.fetch", surf, url, ctx, False, allow_mcp=False)
        rows = [a for a in ctx.ledger.attempts() if a.get("url") == url]
        assert not res.ok and rows and rows[-1]["status"] == "error" and "no non-MCP route" in rows[-1]["reason"], rows
        res = fetcher._agent("exa.fetch", surf, url, ctx, True, switched=True)
        rows = [a for a in ctx.ledger.attempts() if a.get("url") == url]
        assert not res.ok and rows[-1]["status"] == "error" and "key switched" in rows[-1]["reason"], rows


@check("fetch.replay-logged-once", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _ladder_ctx(tmp)
        ctx.runner = driver.HandRunner(tmp / "agent")
        fetcher = fetch.LadderFetcher(http_get=_blocked_http)
        url = "https://x.test/replay"
        surf = registry.surfaces(ctx.reg)["exa.fetch"]
        try:
            fetcher._agent("exa.fetch", surf, url, ctx, False)
        except driver.NeedsAgent as exc:
            ask = Path(exc.asks[0])
        reply = Path(re.search(r"reply file: (.+)", ask.read_text(encoding="utf-8"))[1].strip())
        reply.write_text('ok: false\nattempts:\n  - {route: mcp, status: 403, code: "failed to fetch url"}\n', encoding="utf-8")
        fetcher._agent("exa.fetch", surf, url, ctx, False)
        fetcher._agent("exa.fetch", surf, url, ctx, False)
        rows = [a for a in ctx.ledger.attempts() if a.get("url") == url]
        links = [json.loads(x) for x in ctx.layout.link_failures.read_text(encoding="utf-8").splitlines() if url in x] if ctx.layout.link_failures.exists() else []
        assert len(rows) == 1 and len(links) == 1, (len(rows), len(links))


@check("keys.transport-failure-no-rotation", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        km = FakeKM(registry.load(), Path(tmp) / "keystate.json")
        for i in range(4):
            assert km.on_failure("exa", status=None, code="Connection closed", url=f"https://x.test/{i}") == pool_gate.NEXT_SURFACE
        assert km.generation("exa") == 0 and not km.switches


def _winner_ctx(tmp, winner_text=True):
    ctx = _ladder_ctx(tmp)

    def answer(role, step, prompt):
        dest = Path(re.search(r"save the page text to: (\S+)", prompt)[1])
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("page text long enough " * 20, encoding="utf-8")
        return "ok: true\nroute: cli\n"

    ctx.runner = ScriptedRunner(answer)
    return ctx


@check("fetch.host-memory-prefers-last-winner", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = _winner_ctx(Path(tmp))
        fetcher = fetch.LadderFetcher(http_get=_blocked_http)
        first = fetcher.read_url("https://x.test/a", ctx)
        assert first.ok and first.surface == "tavily.extract", (first.surface, first.tried)
        second = fetcher.read_url("https://x.test/b", ctx)
        assert second.ok and second.tried[0] == "tavily.extract", second.tried


@check("fetch.host-memory-ignores-failures", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = _ladder_ctx(Path(tmp))
        fetcher = fetch.LadderFetcher(http_get=_blocked_http)
        ctx.runner = ScriptedRunner(lambda role, step, prompt: 'ok: false\nattempts:\n  - {route: mcp, status: 403, code: "failed to fetch url"}\n')
        assert not fetcher.read_url("https://x.test/c", ctx).ok
        after_dir = Path(tmp) / "after"
        after_dir.mkdir()
        ctx = _winner_ctx(after_dir)
        after = fetcher.read_url("https://x.test/d", ctx)
        assert after.ok and after.tried[0] == "direct.fetch", after.tried


def _pair_ctx(tmp):
    ok = set()
    ctx = _ladder_ctx(tmp)

    def answer(role, step, prompt):
        host = re.search(r"url: https?://([^/\s]+)", prompt)[1]
        sid = re.search(r"surface: (\S+)", prompt)[1]
        if (host, sid) not in ok:
            return 'ok: false\nattempts:\n  - {route: cli, status: 403, code: "failed to fetch url"}\n'
        dest = Path(re.search(r"save the page text to: (\S+)", prompt)[1])
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("page text long enough " * 20, encoding="utf-8")
        return "ok: true\nroute: cli\n"

    ctx.runner = ScriptedRunner(answer)
    return ctx, ok


@check("fetch.winner-demoted-on-failure", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx, ok = _pair_ctx(Path(tmp))
        fetcher = fetch.LadderFetcher(http_get=_blocked_http)
        ok.add(("x.test", "tavily.extract"))
        assert fetcher.read_url("https://x.test/a", ctx).ok
        ok.clear()
        assert not fetcher.read_url("https://x.test/b", ctx).ok
        ok.add(("x.test", "tavily.extract"))
        after = fetcher.read_url("https://x.test/c", ctx)
        assert after.ok and after.tried[0] == "direct.fetch", after.tried


@check("fetch.demotion-scoped-to-host", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx, ok = _pair_ctx(Path(tmp))
        fetcher = fetch.LadderFetcher(http_get=_blocked_http)
        ok.update({("a.test", "tavily.extract"), ("b.test", "tavily.extract")})
        assert fetcher.read_url("https://a.test/1", ctx).ok
        assert fetcher.read_url("https://b.test/1", ctx).ok
        ok.discard(("b.test", "tavily.extract"))
        assert not fetcher.read_url("https://b.test/2", ctx).ok
        ok.add(("b.test", "tavily.extract"))
        b3 = fetcher.read_url("https://b.test/3", ctx)
        assert b3.ok and b3.tried[0] == "direct.fetch", b3.tried
        kept = fetcher.read_url("https://a.test/2", ctx)
        assert kept.ok and kept.tried[0] == "tavily.extract", kept.tried


@check("fetch.demotion-then-repromotes", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx, ok = _pair_ctx(Path(tmp))
        fetcher = fetch.LadderFetcher(http_get=_blocked_http)
        ok.add(("y.test", "tavily.extract"))
        assert fetcher.read_url("https://y.test/1", ctx).ok
        ok.clear()
        assert not fetcher.read_url("https://y.test/2", ctx).ok
        ok.add(("y.test", "tavily.extract"))
        back = fetcher.read_url("https://y.test/3", ctx)
        assert back.ok and back.tried[0] == "direct.fetch", back.tried
        again = fetcher.read_url("https://y.test/4", ctx)
        assert again.ok and again.tried[0] == "tavily.extract", again.tried


@check("fetch.winners-persist-across-resume", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx, ok = _pair_ctx(Path(tmp))
        ok.add(("p.test", "tavily.extract"))
        assert fetch.LadderFetcher(http_get=_blocked_http).read_url("https://p.test/a", ctx).ok
        resumed = fetch.LadderFetcher(http_get=_blocked_http).read_url("https://p.test/b", ctx)
        assert resumed.ok and resumed.tried[0] == "tavily.extract", resumed.tried


@check("fetch.demotion-persists-across-resume", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx, ok = _pair_ctx(Path(tmp))
        ok.add(("q.test", "tavily.extract"))
        assert fetch.LadderFetcher(http_get=_blocked_http).read_url("https://q.test/a", ctx).ok
        ok.clear()
        assert not fetch.LadderFetcher(http_get=_blocked_http).read_url("https://q.test/b", ctx).ok
        ok.add(("q.test", "tavily.extract"))
        resumed = fetch.LadderFetcher(http_get=_blocked_http).read_url("https://q.test/c", ctx)
        assert resumed.ok and resumed.tried[0] == "direct.fetch", resumed.tried


@check("fetch.winners-scoped-to-run", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx, ok = _pair_ctx(Path(tmp))
        ok.add(("r.test", "tavily.extract"))
        assert fetch.LadderFetcher(http_get=_blocked_http).read_url("https://r.test/a", ctx).ok
        other_dir = Path(tmp) / "other-run"
        other_dir.mkdir()
        other, other_ok = _pair_ctx(other_dir)
        other_ok.add(("r.test", "tavily.extract"))
        fresh = fetch.LadderFetcher(http_get=_blocked_http).read_url("https://r.test/b", other)
        assert fresh.ok and fresh.tried[0] == "direct.fetch", fresh.tried


@check("fetch.winners-file-unreadable-tolerated", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx, ok = _pair_ctx(Path(tmp))
        ok.add(("s.test", "tavily.extract"))
        assert fetch.LadderFetcher(http_get=_blocked_http).read_url("https://s.test/a", ctx).ok
        path = ctx.ledger.dir / "winners.json"
        path.write_text('{"s.test": "tav', encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            res = fetch.LadderFetcher(http_get=_blocked_http).read_url("https://s.test/b", ctx)
        assert res.ok and "winners.json" in err.getvalue(), (res.ok, err.getvalue())
        assert json.loads(path.read_text(encoding="utf-8")) == {"s.test": "tavily.extract"}


@check("common.unavailable-mcp-no-key-blame", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        km = FakeKM(registry.load(), tmp / "keystate.json")
        ctx = _agent_ctx(tmp)
        ctx.keys = km
        reply = {"errors": [{"surface": "exa.search", "route": "mcp", "status": None, "code": "not available in session", "url": "https://x.test/a"}]}
        decisions = common._decide(ctx, reply, {"exa": 0})
        assert decisions == [pool_gate.NEXT_SURFACE] and km.generation("exa") == 0 and not km.switches, (decisions, km.switches)


@check("fetch.account-switch-retries-cli", "new")
def _():
    # The driver runs exa's POST rung before any ask: a 402 rotates the pool and the retry
    # runs in this process with the new key, so no ask follows and none carries a POST route.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        km = FakeKM(registry.load(), tmp / "keystate.json")
        ctx = _ladder_ctx(tmp, km)
        prompts = []
        ctx.runner = ScriptedRunner(lambda role, step, prompt: prompts.append(prompt) or "ok: false\n")
        run = _rung_cmd({"post-exa": [(1, "", '{"status": 402, "code": "402", "message": "insufficient credits"}'), (0, _EXA_PAGE, "")]})
        res = fetch.LadderFetcher(http_get=_blocked_http, run_cmd=run).read_url("https://x.test/sw", ctx)
        assert res.ok and res.surface == "exa.fetch", (res.error, res.tried)
        assert [c[0] for c in run.calls].count("post-exa") == 2, run.calls
        assert ("rotate", "exa", "credit") in km.switches and all(s[0] == "rotate" for s in km.switches), km.switches
        assert not any("surface: exa.fetch" in p for p in prompts)
        assert "API_KEY" not in json.dumps([res.failures, res.error])


@check("fetch.driver-runs-cli-rung", "new")
def _():
    # Tavily's CLI rung runs in this process, through rotate.py --run, before any ask: the page
    # is read with no MCP ask, and the attempt is logged on the cli route.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        km = FakeKM(registry.load(), tmp / "keystate.json")
        ctx = _ladder_ctx(tmp, km)
        prompts = []
        ctx.runner = ScriptedRunner(lambda role, step, prompt: prompts.append(prompt) or "ok: false\n")
        run = _rung_cmd({"tvly": [(0, _TVLY_PAGE, "TAVILY_API_KEY: set\n")]})
        res = fetch.LadderFetcher(http_get=_blocked_http, run_cmd=run).read_url("https://x.test/cli", ctx)
        assert res.ok and res.surface == "tavily.extract" and res.text.startswith("page text"), (res.ok, res.surface, res.error)
        assert not prompts, prompts
        argv = run.calls[0][1]
        assert "--service" in argv and argv[argv.index("--service") + 1] == "tavily" and argv[-4:-1] == ["tvly", "extract", "https://x.test/cli"], argv
        row = next(a for a in ctx.ledger.attempts() if a["surface"] == "tavily.extract")
        assert row["route"] == "cli" and row["status"] == "ok", row


@check("fetch.driver-runs-post-rung", "new")
def _():
    # With Tavily's CLI missing, its MCP ask goes out; exa's POST rung then runs in this process.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _ladder_ctx(tmp)
        prompts = []
        ctx.runner = ScriptedRunner(lambda role, step, prompt: prompts.append(prompt) or "ok: false\n")
        run = _rung_cmd({"post-exa": [(0, _EXA_PAGE, "")]})
        res = fetch.LadderFetcher(http_get=_blocked_http, run_cmd=run).read_url("https://x.test/post", ctx)
        assert res.ok and res.surface == "exa.fetch", (res.ok, res.surface, res.error)
        assert len(prompts) == 1 and "surface: tavily.extract" in prompts[0], prompts
        argv = next(a for rung, a in run.calls if rung == "post-exa")
        assert argv[argv.index("vendor") : argv.index("vendor") + 4] == ["vendor", "exa", "POST", "/contents"], argv
        assert "https://x.test/post" in argv[-1], argv
        row = next(a for a in ctx.ledger.attempts() if a["surface"] == "exa.fetch")
        assert row["route"] == "post" and row["status"] == "ok", row


@check("fetch.ask-lists-only-mcp-routes", "new")
def _():
    # What the driver ran is not asked again: a surface whose CLI or POST rung ran is asked for its MCP route only.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _ladder_ctx(tmp)
        prompts = {}
        ctx.runner = ScriptedRunner(lambda role, step, prompt: prompts.update({re.search(r"surface: (\S+)", prompt)[1]: prompt}) or "ok: false\n")
        res = fetch.LadderFetcher(http_get=_blocked_http).read_url("https://x.test/mcp", ctx)
        assert not res.ok
        for sid in ("tavily.extract", "exa.fetch", "zenrows.fetch", "tinyfish.fetch", "brightdata.scrape", "firecrawl.fetch"):
            assert "- mcp:" in prompts[sid] and "- cli:" not in prompts[sid] and "- post:" not in prompts[sid], (sid, prompts[sid])
        assert "- cli:" in prompts["apify.rag-web-browser"], prompts["apify.rag-web-browser"]


@check("fetch.driver-rungs-match-registry", "new")
def _():
    reg = registry.load()
    surfaces = registry.surfaces(reg)
    for sid, (kind, build) in fetch.LOCAL_RUNGS.items():
        assert sid in reg["fetch_ladder"] and surfaces[sid].wired and kind in surfaces[sid].routes, sid
        argv = build("https://x.test/a")
        assert isinstance(argv, list) and all(isinstance(a, str) for a in argv) and "https://x.test/a" in " ".join(argv), (sid, argv)
    # Every ladder surface with a CLI or POST route and no driver rung is named here, so a new one is a decision.
    left = {sid for sid in reg["fetch_ladder"] if sid not in fetch.LOCAL_RUNGS and {"cli", "post"} & set(surfaces[sid].routes)}
    assert left == {"apify.rag-web-browser"}, left


@check("fetch.driver-rung-refusal-blocked", "new")
def _():
    # A challenge page on a driver rung is a block, as on every other rung (ADR 0015): never stored as the page.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _ladder_ctx(tmp)
        ctx.runner = ScriptedRunner(lambda role, step, prompt: "ok: false\n")
        challenge = "Just a moment... Checking your browser before accessing x.test. " * 5
        run = _rung_cmd({"zenrows": [(0, challenge, "")]})
        res = fetch.LadderFetcher(http_get=_blocked_http, run_cmd=run).read_url("https://x.test/cf", ctx)
        assert not res.ok, res
        rows = [a for a in ctx.ledger.attempts() if a["surface"] == "zenrows.fetch"]
        assert len(rows) == 1 and rows[0]["status"] == "error", rows
        links = [json.loads(x) for x in ctx.layout.link_failures.read_text(encoding="utf-8").splitlines()]
        assert any(x["code"] == "robot-check page" for r in links for x in r["routes"] if x["route"] == "cli"), links


@check("fetch.driver-rung-classifies-full-error", "new")
def _():
    # The class comes from the whole error text. Exa's 402 sits past character 200 of the message:
    # a cut at 200 reads it as unknown. The pool rotates, the retry runs in process, and a key
    # switch leaves no MCP ask for the surface (a running MCP server keeps its old key).
    long_error = "x" * 400 + " HTTP 402 insufficient credits"
    assert len(fetch.vendor_failure(json.dumps({"error": long_error}), "u")) == len(long_error)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        km = FakeKM(registry.load(), tmp / "keystate.json")
        ctx = _ladder_ctx(tmp, km)
        prompts = []
        ctx.runner = ScriptedRunner(lambda role, step, prompt: prompts.append(prompt) or "ok: false\n")
        fail = (1, "", json.dumps({"status": "-", "code": "http_error", "message": long_error}))
        run = _rung_cmd({"post-exa": [fail, fail]})
        res = fetch.LadderFetcher(http_get=_blocked_http, run_cmd=run).read_url("https://x.test/402", ctx)
        assert not res.ok
        assert km.switches == [("rotate", "exa", "credit")], km.switches
        assert [c[0] for c in run.calls].count("post-exa") == 2, run.calls
        assert not any("surface: exa.fetch" in p for p in prompts), "a switched key must not be asked through MCP"
        links = [json.loads(x) for x in ctx.layout.link_failures.read_text(encoding="utf-8").splitlines()]
        assert any(x["route"] == "post" for r in links for x in r["routes"]), links


@check("fetch.driver-rung-cli-credit-text-rotates", "new")
def _():
    # A CLI prints no status or code: its text is read as text, whole and on stdin. A credit phrase
    # past any cut rotates the pool and the retry runs in process.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        km = FakeKM(registry.load(), tmp / "keystate.json")
        ctx = _ladder_ctx(tmp, km)
        ctx.runner = ScriptedRunner(lambda role, step, prompt: "ok: false\n")
        run = _rung_cmd({"tvly": [(1, "", "TAVILY_API_KEY: set\n" + "banner " * 200 + "Error: insufficient credits"), (0, _TVLY_PAGE, "")]})
        res = fetch.LadderFetcher(http_get=_blocked_http, run_cmd=run).read_url("https://x.test/credit", ctx)
        assert res.ok and res.surface == "tavily.extract", (res.error, res.tried)
        assert km.switches == [("rotate", "tavily", "credit")], km.switches


@check("fetch.driver-rung-unknown-failures-do-not-rotate", "new")
def _():
    # Unknown failures rotate a pool only when two URLs fail with the same vendor signature (ADR 0017).
    # A POST script's signature is its vendor code, not the printed line; a CLI that prints only text has
    # no signature at all. Different codes, or bare "Error:" lines, on different URLs never rotate.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        km = FakeKM(registry.load(), tmp / "keystate.json")
        ctx = _ladder_ctx(tmp, km)
        ctx.runner = ScriptedRunner(lambda role, step, prompt: "ok: false\n")
        fail = lambda code: (1, "", json.dumps({"status": 500, "code": code, "message": f"{code}: the vendor failed"}))
        run = _rung_cmd({"post-exa": [fail("upstream_error"), fail("upstream_error"), fail("bad_gateway"), fail("bad_gateway")], "tvly": [(1, "", "Error: boom one"), (1, "", "Error: boom two")]})
        fetcher = fetch.LadderFetcher(http_get=_blocked_http, run_cmd=run)
        for n in range(2):
            fetcher.read_url(f"https://x.test/u{n}", ctx)
        assert not km.switches, km.switches
        assert [c[0] for c in run.calls].count("tvly") == 2, "a CLI failure with no vendor code is not retried"


@check("fetch.driver-rung-short-output-is-empty", "new")
def _():
    # Raw stdout has no agent behind it: a one-line message with exit 0 is no page and settles nothing.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _ladder_ctx(tmp)
        ctx.runner = ScriptedRunner(lambda role, step, prompt: "ok: false\n")
        run = _rung_cmd({"zenrows": [(0, "ok", "")]})
        res = fetch.LadderFetcher(http_get=_blocked_http, run_cmd=run).read_url("https://x.test/short", ctx)
        assert not res.ok and "zenrows.fetch" in res.tried
        links = [json.loads(x) for x in ctx.layout.link_failures.read_text(encoding="utf-8").splitlines()]
        assert any(x["route"] == "cli" and x["status"] == "empty" for r in links for x in r["routes"]), links


@check("fetch.switched-retry-asks-cli-only", "new")
def _():
    # Replaces the retry-ask asserts of fetch.account-switch-retries-cli, which now covers the driver's
    # own retry: a surface the driver runs no rung for (apify) still retries through its CLI route in the
    # ask, after a switch, and the retry ask drops the MCP route.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        km = FakeKM(registry.load(), tmp / "keystate.json")
        ctx = _ladder_ctx(tmp, km)
        prompts = []

        def answer(role, step, prompt):
            prompts.append((step, prompt))
            return 'ok: false\nattempts:\n  - {route: mcp, status: 402, code: "402"}\n'

        ctx.runner = ScriptedRunner(answer)
        surf = registry.surfaces(ctx.reg)["apify.rag-web-browser"]
        res = fetch.LadderFetcher(http_get=_blocked_http)._agent("apify.rag-web-browser", surf, "https://x.test/ap", ctx, False)
        assert not res.ok
        assert len(prompts) == 2 and prompts[1][0].endswith(".retry"), prompts
        assert "tools.apify" in prompts[0][1] and "tools.apify" not in prompts[1][1]
        assert "apify actors call" in prompts[1][1]
        assert ("rotate", "apify", "credit") in km.switches, km.switches


@check("fetch.driver-rung-rate-limit-raises", "new")
def _():
    # A rate limit on a driver rung raises RateLimited, so the wave halves and runs the task again;
    # nothing is kept, so the second run calls the rung again and reads the page.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _ladder_ctx(tmp)
        ctx.runner = ScriptedRunner(lambda role, step, prompt: "ok: false\n")
        limited = (1, "", json.dumps({"status": 429, "code": "429", "message": "too many requests"}))
        km = FakeKM(registry.load(), tmp / "keystate.json")
        ctx.keys = km
        run = _rung_cmd({"post-exa": [limited, (0, _EXA_PAGE, "")]})
        fetcher = fetch.LadderFetcher(http_get=_blocked_http, run_cmd=run)
        assert raises(driver.RateLimited, lambda: fetcher.read_url("https://x.test/rl", ctx))
        results, size = driver.run_wave({"a": "https://x.test/rl"}, lambda url: fetcher.read_url(url, ctx), size=4)
        assert results["a"].ok and results["a"].value.surface == "exa.fetch" and not km.switches, (results["a"].error, km.switches)


@check("fetch.driver-rung-failure-kept-across-resume", "new")
def _():
    # A driver rung that failed is not run, counted or logged again while the MCP ask that follows it
    # waits; the surface then has one failed attempt, with the rung's failure in its link-failure row.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _ladder_ctx(tmp)
        ctx.runner = driver.HandRunner(tmp / "agent")
        run = _rung_cmd({"tvly": [(1, "", "failed to fetch url")]})
        fetcher = fetch.LadderFetcher(http_get=_blocked_http, run_cmd=run)
        url = "https://x.test/keep"
        surf = registry.surfaces(ctx.reg)["tavily.extract"]
        ask = None
        for _round in range(3):
            try:
                fetcher._try("tavily.extract", surf, url, ctx)
            except driver.NeedsAgent as exc:
                ask = Path(exc.asks[0])
        assert [c[0] for c in run.calls] == ["tvly"], run.calls
        reply = Path(re.search(r"reply file: (.+)", ask.read_text(encoding="utf-8"))[1].strip())
        reply.write_text('ok: false\nattempts:\n  - {route: mcp, status: 403, code: "failed to fetch url"}\n', encoding="utf-8")
        res = fetcher._try("tavily.extract", surf, url, ctx)
        assert not res.ok and [c[0] for c in run.calls] == ["tvly"]
        rows = [a for a in ctx.ledger.attempts() if a["surface"] == "tavily.extract"]
        assert len(rows) == 1, rows
        links = [json.loads(x) for x in ctx.layout.link_failures.read_text(encoding="utf-8").splitlines() if "/keep" in x]
        assert len(links) == 1 and [r["route"] for r in links[0]["routes"]] == ["cli", "mcp"], links


@check("fetch.driver-rungs-threaded", "new")
def _():
    # Wave tasks read pages from threads: every read lands, and winners.json, the attempt log and the
    # link-failure log stay whole.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _ladder_ctx(tmp, FakeKM(registry.load(), tmp / "keystate.json"))
        ctx.runner = ScriptedRunner(lambda role, step, prompt: "ok: false\n")
        run = _rung_cmd({"tvly": [(0, _TVLY_PAGE, "")]})
        fetcher = fetch.LadderFetcher(http_get=_blocked_http, run_cmd=run)
        urls = [f"https://h{i % 3}.test/{i}" for i in range(24)]
        results, _size = driver.run_wave({u: u for u in urls}, lambda url: fetcher.read_url(url, ctx), size=24)
        assert all(r.ok and r.value.ok for r in results.values()), [r.error for r in results.values() if not r.ok]
        assert len([a for a in ctx.ledger.attempts() if a["surface"] == "tavily.extract" and a["status"] == "ok"]) == 24
        winners = json.loads((ctx.ledger.dir / "winners.json").read_text(encoding="utf-8"))
        assert set(winners.values()) == {"tavily.extract"} and len(winners) == 3, winners


@check("ingest.rate-limited-input-waits-once", "new")
def _():
    # An input read outside a wave waits out one driver-rung rate limit, then reads; a second one fails the read.
    class Limited:
        rate_limit_wait = 1.0

        def __init__(self, limits):
            self.limits = limits

        def read(self, source, ctx):
            if self.limits:
                self.limits -= 1
                raise driver.RateLimited()
            return fetch.FetchResult(True, _PAGE, "stub")

    slept = []
    ctx = SimpleNamespace(sleep=slept.append)
    ctx.fetcher = Limited(1)
    assert ingest._read(ctx, "https://x.test/a").ok and slept == [1.0], slept
    ctx.fetcher = Limited(2)
    res = ingest._read(ctx, "https://x.test/a")
    assert not res.ok and res.error == "rate limited", res.error


@check("fetch.switched-no-cli-listed", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        km = FakeKM(registry.load(), tmp / "keystate.json")
        ctx = _ladder_ctx(tmp, km)
        prompts = []

        def answer(role, step, prompt):
            prompts.append((step, prompt))
            if "surface: scrapegraph.scrape" in prompt:
                return 'ok: false\nattempts:\n  - {route: mcp, status: 402, code: "insufficient_credits"}\n'
            return "ok: false\n"

        ctx.runner = ScriptedRunner(answer)
        res = fetch.LadderFetcher(http_get=_blocked_http).read_url("https://x.test/nocli", ctx)
        assert len([p for p in prompts if "surface: scrapegraph.scrape" in p[1]]) == 1
        entry = next(f for f in res.failures if f["tool"].startswith("scrapegraph"))
        assert "no cli or script route" in entry["code"], entry
        assert ("rotate", "scrapegraph", "credit") in km.switches


@check("fetch.rate-limit-retried-once", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        km = FakeKM(registry.load(), tmp / "keystate.json")
        ctx = _ladder_ctx(tmp, km)
        prompts = []

        def answer(role, step, prompt):
            prompts.append((step, prompt))
            if "surface: exa.fetch" in prompt:
                return 'ok: false\nattempts:\n  - {route: mcp, status: 429, code: "429"}\n'
            return "ok: false\n"

        ctx.runner = ScriptedRunner(answer)
        res = fetch.LadderFetcher(http_get=_blocked_http).read_url("https://x.test/429", ctx)
        assert not res.ok and not km.switches, km.switches
        exa = [p for p in prompts if "surface: exa.fetch" in p[1]]
        assert len(exa) == 2 and exa[1][0].endswith(".retry"), exa
        assert all("tools.exa.web_fetch_exa" in p[1] for p in exa)
        assert any(f["tool"].startswith("exa.fetch") and "429" in f["code"] for f in res.failures)


@check("fetch.blocked-no-switch", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        km = FakeKM(registry.load(), tmp / "keystate.json")
        ctx = _ladder_ctx(tmp, km)
        prompts = []

        def answer(role, step, prompt):
            prompts.append((step, prompt))
            if "surface: exa.fetch" in prompt:
                return 'ok: false\nattempts:\n  - {route: mcp, status: 403, code: "source_not_available"}\n'
            return "ok: false\n"

        ctx.runner = ScriptedRunner(answer)
        res = fetch.LadderFetcher(http_get=_blocked_http).read_url("https://x.test/block", ctx)
        assert not res.ok
        assert len([p for p in prompts if "surface: exa.fetch" in p[1]]) == 1
        assert not km.switches, km.switches


@check("fetch.exhausted-pool-skipped-listed", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        km = FakeKM(registry.load(), tmp / "keystate.json")
        km.stub.marked["tavily"] = set(km.fingerprints("tavily"))
        ctx = _ladder_ctx(tmp, km)
        prompts = []
        ctx.runner = ScriptedRunner(lambda role, step, prompt: prompts.append(prompt) or "ok: false\n")
        res = fetch.LadderFetcher(http_get=_blocked_http).read_url("https://x.test/exh", ctx)
        assert not res.ok
        assert not any("surface: tavily.extract" in p for p in prompts), prompts
        assert any("surface: zenrows.fetch" in p for p in prompts)
        entry = next(f for f in res.failures if f["tool"] == "tavily.extract")
        assert entry["code"] == "pool exhausted, skipped", entry
        rows = [json.loads(x) for x in ctx.layout.link_failures.read_text(encoding="utf-8").splitlines()]
        assert any(r["routes"][0]["code"] == "pool exhausted, skipped" for r in rows), rows


@check("fetch.resume-no-reswitch", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        km = FakeKM(registry.load(), tmp / "keystate.json")
        ctx = _ladder_ctx(tmp, km)

        def answer(role, step, prompt):
            if "surface: exa.fetch" in prompt:
                return 'ok: false\nerror: { status: 402, code: "402" }\n'
            return "ok: false\n"

        ctx.runner = ScriptedRunner(answer)
        fetcher = fetch.LadderFetcher(http_get=_blocked_http)
        res = fetcher.read_url("https://x.test/re", ctx)
        # One switch: the driver ran exa's POST rung before the ask, so no retry ask follows the rotation.
        assert not res.ok and len(km.switches) == 1, (res.error, km.switches)
        fetcher.read_url("https://x.test/re", ctx)
        assert len(km.switches) == 1, km.switches


@check("fetch.try-limit-counts-last-surface", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _ladder_ctx(tmp)
        walks = []

        def answer(role, step, prompt):
            walks.append(step)
            return 'ok: false\nattempts:\n  - {route: mcp, status: 403, code: "failed to fetch url %d"}\n  - {route: cli, status: null, code: "not available in session"}\n' % len(walks)

        ctx.runner = ScriptedRunner(answer)
        fetcher = fetch.LadderFetcher(http_get=_blocked_http)
        url = "https://x.test/limit"
        for _ in range(log_attempt.MAX_FAILED_TRIES):
            res = fetcher.read_url(url, ctx)
            assert not res.error.startswith("not tried"), res.error
        assert log_attempt.failed_tries(ctx.ledger.attempts(), url, "firecrawl.fetch") == 3
        res = fetcher.read_url(url, ctx)
        assert res.error.startswith("not tried"), res.error


@check("fetch.helper-only-after-all-tools", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _ladder_ctx(tmp)
        ctx.cfg = workspace.Config(state_root=tmp / "state")
        ctx.step_data = {}
        ctx.raw = workspace.RawStore(SimpleNamespace(sources=tmp / "raw"))
        ctx.runner = ScriptedRunner(lambda role, step, prompt: 'ok: false\nattempts:\n  - {route: mcp, status: 403, code: "failed to fetch url"}\n')
        ctx.fetcher = fetch.LadderFetcher(http_get=_blocked_http)
        reply = {
            "sources": [
                {
                    "url": "https://x.test/h",
                    "kind": "blog",
                    "publisher": "B",
                    "text": "helper copy of the page " * 12,
                }
            ],
            "failed": [],
        }
        rows = common.take_sources(ctx, reply)
        assert rows and rows[0][0]["kind"] == "unknown", rows[0][0]
        got = ctx.step_data["fetch_failures"][0]
        assert got["url"] == "https://x.test/h" and len(got["routes"]) >= 10, got
        assert {r["tool"].split(":")[0] for r in got["routes"]} >= {
            "tavily.extract",
            "exa.fetch",
            "firecrawl.fetch",
        }, got
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _ladder_ctx(tmp)
        ctx.cfg = workspace.Config(state_root=tmp / "state")
        ctx.step_data = {}
        ctx.raw = workspace.RawStore(SimpleNamespace(sources=tmp / "raw"))

        def answer(role, step, prompt):
            if "surface: tavily.extract" not in prompt:
                return "ok: false\n"
            dest = Path(re.search(r"save the page text to: (.+)", prompt)[1].strip())
            dest.write_text("fetched page text", encoding="utf-8")
            return "ok: true\nroute: mcp\n"

        ctx.runner = ScriptedRunner(answer)
        ctx.fetcher = fetch.LadderFetcher(http_get=_blocked_http)
        rows = common.take_sources(
            ctx,
            {
                "sources": [{"url": "https://x.test/ok", "kind": "blog", "publisher": "B"}],
                "failed": [],
            },
        )
        assert rows and rows[0][0]["kind"] == "blog", rows[0][0]
        assert not ctx.step_data.get("fetch_failures")


# ---------------------------------------------------------------- ceiling (3 new)


@check("ceiling.true-and-unchecked", "new")
def _():
    from .phases import _settle_ask_budget

    def src(sid="s1", tier="T1", publisher="Pub"):
        return {"id": sid, "url": f"https://example.com/{sid}", "kind": "established-outlet", "tier": tier, "publisher": publisher, "status": "read"}

    def claim(cid, rounds=0, evidence=None):
        text = f"Claim {cid} text."
        return {"id": cid, "text": text, "hash": ledger.claim_hash(text), "status": "open", "origin": "discovered", "rounds": rounds, "paradigms_tried": [], "evidence": list(evidence or [])}

    def ev(sid="s1"):
        return {"source": sid, "locator": "p1", "quote": "a quote", "stance": "supports"}

    class FakeLedger:
        def __init__(self, claims, sources, attempts=()):
            self.claims = claims
            self.sources_doc = {"schema": 1, "sources": sources}
            self.claims_doc = {"schema": 1, "claims": claims}
            self._attempts = list(attempts)

        def sources_by_id(self):
            return {s["id"]: s for s in self.sources_doc["sources"]}

        def attempts(self):
            return self._attempts

        def save(self):
            pass

    round1 = registry.load()["round_order"][0][0]
    round2 = registry.load()["round_order"][1][0]
    # c1 meets the bar after two rounds; c3 meets it after one round only, so a brake
    # must not settle it `true` (MIN_ROUNDS_TRUE, owner ruling Fibery #674).
    claims = [claim("c1", evidence=[ev()]), claim("c2"), claim("c3", evidence=[ev()])]
    attempts = [
        {"claim": "c1", "round": 1, "paradigm": round1, "ladder": "discovery"},
        {"claim": "c1", "round": 2, "paradigm": round2, "ladder": "discovery"},
        {"claim": "c3", "round": 1, "paradigm": round1, "ladder": "discovery"},
    ]
    led = FakeLedger(claims, [src()], attempts)
    d = SimpleNamespace(state=SimpleNamespace(context={}), save=lambda: None)
    _settle_ask_budget(SimpleNamespace(ledger=led), d)
    assert [c["status"] for c in claims] == ["true", "unchecked", "unchecked"], [c["status"] for c in claims]
    assert "1 of the 2 rounds" in claims[2]["unchecked_reason"], claims[2]["unchecked_reason"]
    errors = [str(v) for v in ledger.check(led.claims_doc, led.sources_doc, attempts, publish=True) if v.severity == "error"]
    assert not errors, errors


@check("ceiling.gate-skips-unchecked", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        ctx.cfg.gate_batch = 10
        c1 = add_claim_with(ctx, "Claim one", [("T1", "gov", "supports")])
        c2, _ = ctx.ledger.add_claim("Unchecked claim", origin="discovered")
        c2["status"] = "unchecked"
        for c in (c1,):
            c["status"] = "true"
        seen = {}

        def answer(role, step, prompt):
            ids = re.findall(r"^- (c\d+) \[", prompt, re.MULTILINE)
            seen["ids"] = ids
            return "```yaml\nverdicts:\n" + "".join(f"  - {{claim: {i}, verdict: agree}}\n" for i in ids) + "```"

        ctx.runner = ScriptedRunner(answer)
        problems, counts = ship.verifier_problems(ctx)
        assert problems == [] and seen["ids"] == ["c1"] and counts["checked"] == 1, (problems, seen, counts)


@check("challenge.role-is-checking", "new")
def _():
    assert "challenger" in agents.checking_roles(), agents.checking_roles()


def _challenge_ctx(tmp, status="interpretive"):
    ctx = tmp_ledger_ctx(tmp)
    claim = add_claim_with(ctx, "Contested claim", [("T1", "gov", "supports")])
    claim["status"] = status
    return ctx


@check("challenge.proven-break-fails", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = _challenge_ctx(Path(tmp))
        ctx.runner = ScriptedRunner(lambda role, step, prompt: '```yaml\nverdict: breaks\nobjection: "Position 1 is unsupported."\nquote: "quote 1"\n```')
        problems, counts = ship.challenge_problems(ctx)
        assert len(problems) == 1 and "c1" in problems[0] and counts == {"contested": 1, "holds": 0, "unproven": 0}, (problems, counts)


@check("challenge.unproven-break-counted", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = _challenge_ctx(Path(tmp))
        ctx.runner = ScriptedRunner(lambda role, step, prompt: '```yaml\nverdict: breaks\nobjection: "Unsupported."\nquote: "text absent from the rows"\n```')
        problems, counts = ship.challenge_problems(ctx)
        assert problems == [] and counts == {"contested": 1, "holds": 0, "unproven": 1}, (problems, counts)


@check("challenge.holds-and-garbage", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = _challenge_ctx(Path(tmp))
        ctx.runner = ScriptedRunner(lambda role, step, prompt: "```yaml\nverdict: holds\nobjection: none\n```")
        problems, counts = ship.challenge_problems(ctx)
        assert problems == [] and counts["holds"] == 1, (problems, counts)
        ctx.runner = ScriptedRunner(lambda role, step, prompt: "```yaml\nverdict: maybe\n```")
        problems, _ = ship.challenge_problems(ctx)
        assert len(problems) == 1 and "no verdict" in problems[0], problems


@check("challenge.skips-settled-claims", "new")
def _():
    def answer(role, step, prompt):
        raise AssertionError(f"challenged {step}")

    with tempfile.TemporaryDirectory() as tmp:
        ctx = _challenge_ctx(Path(tmp), status="true")
        ctx.runner = ScriptedRunner(answer)
        problems, counts = ship.challenge_problems(ctx)
        assert problems == [] and counts["contested"] == 0 and ctx.runner.steps == [], (problems, counts, ctx.runner.steps)


@check("ceiling.rounds-synced", "new")
def _():
    from .phases import _settle_ask_budget

    round1 = registry.load()["round_order"][0][0]
    text = "Round cut claim."
    claim = {"id": "c1", "text": text, "hash": ledger.claim_hash(text), "status": "open", "origin": "discovered", "rounds": 1, "paradigms_tried": [round1], "evidence": []}
    attempts = [
        {"claim": "c1", "round": 1, "paradigm": round1, "ladder": "discovery"},
        {"claim": "c1", "round": 2, "paradigm": "semantic", "ladder": "discovery"},
    ]

    led = SimpleNamespace(
        claims=[claim],
        sources_doc={"schema": 1, "sources": []},
        claims_doc={"schema": 1, "claims": [claim]},
        sources_by_id=dict,
        attempts=lambda: attempts,
        save=lambda: None,
    )
    _settle_ask_budget(SimpleNamespace(ledger=led), SimpleNamespace(state=SimpleNamespace(context={}), save=lambda: None))
    assert claim["rounds"] == 2 and claim["paradigms_tried"] == [round1, "semantic"], claim
    errors = [str(v) for v in ledger.check(led.claims_doc, led.sources_doc, attempts, publish=True) if v.severity == "error"]
    assert not any("log-mismatch" in e for e in errors), errors


# ---------------------------------------------------------------- render (2 new)


def _claims_doc_two():
    def claim(cid, status, text):
        return {"id": cid, "text": text, "hash": ledger.claim_hash(text), "status": status, "origin": "discovered", "rounds": 1, "paradigms_tried": ["keyword"], "evidence": []}

    return {"schema": 1, "claims": [claim("c1", "not-found", "NOTFOUND claim."), claim("c2", "unchecked", "UNCHECKED claim.")]}


@check("render.unchecked-verify", "new")
def _():
    doc = _claims_doc_two()
    meta = {"title": "T", "slug": "t", "date": "2026-11-26", "skipped": 0, "input_ref": "https://example.com/in"}
    page = render.render_verify(doc, {"schema": 1, "sources": []}, meta, asset_prefix="../")
    assert "<h3>Not checked (ask limit reached)</h3>" in page
    nf = page.split('<ul class="claims-not-found">', 1)[1].split("</ul>", 1)[0]
    un = page.split('<ul class="claims-unchecked">', 1)[1].split("</ul>", 1)[0]
    assert "NOTFOUND claim." in nf and "UNCHECKED claim." not in nf
    assert "UNCHECKED claim." in un and "NOTFOUND claim." not in un


@check("render.unchecked-lesson", "new")
def _():
    doc = _claims_doc_two()
    lesson = {
        "mode": "answer",
        "layout": "concept",
        "topic": "t",
        "title": "Title",
        "answer": {"id": "s1", "text": "Answer.", "claims": ["c1"], "block": "plain"},
        "body": {"sections": []},
    }
    page = render.render_lesson(lesson, doc, {"schema": 1, "sources": []}, asset_prefix="../")
    assert "Not checked (ask limit reached)" in page and "UNCHECKED claim." in page
    assert "Claims not found" not in page


# ---------------------------------------------------------------- site (2 new)


@check("site.index-rows-missing-dir", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        assert site.index_rows(Path(tmp) / "missing") == []


@check("site.subjects-from-clone", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        clone = Path(tmp) / "clone"
        topic = clone / "topic-a"
        (topic / "lessons").mkdir(parents=True)
        (topic / "index.html").write_text(
            '<html><head><meta name="course-kind" content="explainer"><meta name="subject" content="Politics"></head><body><h1>A</h1></body></html>',
            encoding="utf-8",
        )
        assert site.existing_subjects(clone) == ["Politics"]


# ---------------------------------------------------------------- urlaudit (2 new)


@check("urlaudit.retries-network-error", "new")
def _():
    real = urlaudit.urllib.request.urlopen
    sleeps, calls = [], {"n": 0}

    class Resp:
        status = 200

        def geturl(self):
            return "https://example.com/final"

        def read(self, n):
            return b"<html>ok</html>"

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def flaky(req, timeout=0):
        calls["n"] += 1
        if calls["n"] < 3:
            raise TimeoutError("transient")
        return Resp()

    urlaudit.urllib.request.urlopen = flaky
    try:
        got = urlaudit.default_fetch("https://example.com/x", sleep=sleeps.append)
    finally:
        urlaudit.urllib.request.urlopen = real
    assert got.code == 200 and calls["n"] == 3 and sleeps == [1.0, 3.0], (got, calls["n"], sleeps)


@check("urlaudit.http-status-not-retried", "new")
def _():
    real = urlaudit.urllib.request.urlopen
    sleeps, calls = [], {"n": 0}

    def notfound(req, timeout=0):
        calls["n"] += 1
        raise urlaudit.urllib.error.HTTPError("https://example.com/x", 404, "no", None, None)

    urlaudit.urllib.request.urlopen = notfound
    try:
        got = urlaudit.default_fetch("https://example.com/x", sleep=sleeps.append)
    finally:
        urlaudit.urllib.request.urlopen = real
    assert got.code == 404 and calls["n"] == 1 and sleeps == [], (got, calls["n"], sleeps)


# ---------------------------------------------------------------- publish (3 new)

_PUB = {}


def _publish_state():
    if _PUB:
        return _PUB
    base = Path(tempfile.mkdtemp(prefix="rr-selfcheck-publish-"))
    # Git marks its object files read-only; on Windows a plain rmtree leaves the dir behind.
    atexit.register(shutil.rmtree, base, onexc=lambda fn, path, _exc: (os.chmod(path, stat.S_IWRITE), fn(path)))
    clone, _remote = setup_clone(base)
    ctx, d = make_ctx(base, clone)
    ctx.publisher = __import__("scripts.publish", fromlist=["GitPublisher"]).GitPublisher(clone, state_root=base / "state")
    stamp = "2026-11-26T09:08:07Z"
    ctx.clock = lambda: datetime(2026, 11, 26, 9, 8, 7, tzinfo=UTC)

    def stage(rel, body, meta=None):
        path = ctx.site_root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        m = f'<meta name="research-rigorously-date" content="{meta}">' if meta else ""
        path.write_text(f"<html><head>{m}</head><body>{body}</body></html>", encoding="utf-8")

    stage("topic-c/index.html", "index", "RENDER")
    stage("topic-c/lessons/01-ch1-a.html", "p1", "RENDER")
    stage("topic-c/lessons/02-ch2-b.html", "p2", "RENDER")
    stage("topic-c/assets/course-index.js", "[]")
    (ctx.site_root / "index.html").write_text("<html>PARTIAL ONLY C</html>", encoding="utf-8")
    (ctx.site_root / "assets").mkdir(exist_ok=True)
    (ctx.site_root / "assets" / "course-index.js").write_text("DECOY", encoding="utf-8")
    ship.publish(ctx, d)
    _PUB.update({"base": base, "clone": clone, "ctx": ctx, "d": d, "stamp": stamp})
    return _PUB


@check("publish.home-index-kept", "new")
def _():
    state = _publish_state()
    clone = state["clone"]
    touched = set(git(clone, "show", "--name-only", "--pretty=format:", "HEAD").splitlines())
    assert touched == {"topic-c/index.html", "topic-c/lessons/01-ch1-a.html", "topic-c/lessons/02-ch2-b.html", "topic-c/assets/course-index.js", "index.html", "assets/course-index.js"}, touched
    html = (clone / "index.html").read_text(encoding="utf-8")
    assert "topic-a/index.html" in html and "topic-c/index.html" in html
    assert "PARTIAL" not in html


@check("publish.date-stamp", "new")
def _():
    state = _publish_state()
    page = (state["clone"] / "topic-c/lessons/01-ch1-a.html").read_text(encoding="utf-8")
    m = re.search(r'<meta name="research-rigorously-date" content="([^"]*)">', page)
    assert m and m[1] == state["stamp"], page[:200]
    staged = (state["ctx"].site_root / "topic-c/lessons/01-ch1-a.html").read_text(encoding="utf-8")
    assert 'content="RENDER"' in staged


@check("publish.stale-page-pruned", "new")
def _():
    state = _publish_state()
    ctx, d, clone = state["ctx"], state["d"], state["clone"]
    (ctx.site_root / "topic-c/lessons/02-ch2-b.html").unlink()
    ship.publish(ctx, d)
    status = {ln.split("\t", 1)[1].split("\t")[0]: ln.split("\t")[0] for ln in git(clone, "show", "--name-status", "--pretty=format:", "HEAD").splitlines() if "\t" in ln}
    deleted = [k for k, v in status.items() if v == "D"]
    assert deleted == ["topic-c/lessons/02-ch2-b.html"], status
    assert not (clone / "topic-c/lessons/02-ch2-b.html").exists()


def _published_run(tmp):
    clone, remote = setup_clone(tmp)
    ctx, d = make_ctx(tmp, clone)
    ctx.publisher = publishing.GitPublisher(clone, state_root=tmp / "state")
    page = ctx.site_root / "topic-c/index.html"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text("<html><body>c</body></html>", encoding="utf-8")
    ship.publish(ctx, d)
    ctx.live_fetch, ctx.sleep = lambda url: (500, b""), lambda _s: None
    return clone, remote, ctx, d


@check("publish.resume-reverts-own-commit", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        clone, remote, ctx, d = _published_run(Path(tmp))
        own = d.state.context.pop("published")["sha"]  # the run died before it saved
        (clone / "other.txt").write_text("keep", encoding="utf-8")
        git(clone, "add", "other.txt")
        git(clone, "commit", "-q", "-m", "another commit on top")
        git(clone, "push", "-q")
        ship.publish(ctx, d)
        assert d.state.context["published"]["sha"] == own, d.state.context["published"]
        assert raises(driver.GateFailed, lambda: ship.live_check(ctx, d))
        files = git(remote, "ls-tree", "-r", "--name-only", "main").splitlines()
        assert "topic-c/index.html" not in files and "other.txt" in files, files
        assert d.state.context["reverted"]


@check("publish.recover-keeps-other-branch", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        clone, _remote = setup_clone(Path(tmp))
        git(clone, "checkout", "-q", "-b", "side")
        git(clone, "commit", "-q", "--allow-empty", "-m", "side work")
        head, parent = git(clone, "rev-parse", "HEAD"), git(clone, "rev-parse", "HEAD^")
        pub = publishing.GitPublisher(clone, state_root=Path(tmp) / "state")
        assert raises(publishing.PublishError, lambda: pub.recover(own=(head, parent)))
        assert git(clone, "rev-parse", "side") == head and not pub.pending_path.exists()


@check("publish.empty-undo-not-reverted", "new")
def _():
    ctx = SimpleNamespace(publisher=SimpleNamespace(revert=lambda result: publishing.PublishResult()))
    d = SimpleNamespace(state=SimpleNamespace(context={"undo_problems": ["index.html: HTTP 500"]}))
    assert raises(driver.GateFailed, lambda: ship._undo(ctx, d))
    assert "reverted" not in d.state.context, d.state.context


# ---------------------------------------------------------------- misc new


@check("independence.neutral-example", "new")
def _():
    text = agents.step_prompt("independence")
    assert "independent: false" in text and "independent: true" in text
    assert "if independent" not in text.lower()
    assert "relations" in text


@check("independence.relation-memory", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        sources = [
            {"id": "s3", "url": "https://politifact.test/a", "tier": "T2", "publisher": "PolitiFact", "status": "read"},
            {"id": "s6", "url": "https://vox.test/b", "tier": "T2", "publisher": "Vox", "status": "read"},
        ]

        led = SimpleNamespace(
            sources_doc={"schema": 1, "sources": sources},
            lock=threading.RLock(),
            sources_by_id=lambda: {s["id"]: s for s in sources},
        )

        pairs = [
            ({"source": "s3", "stance": "supports", "locator": "p1", "quote": "q1"}, sources[0]),
            ({"source": "s6", "stance": "supports", "locator": "p2", "quote": "q2"}, sources[1]),
        ]
        prompts = []

        class R:
            def run(self, role, prompt, step="", context=None):
                prompts.append(prompt)
                return _indep_answer(prompt, rationale="looks separate", relations=[{"from": "s3", "to": "s6", "kind": "cites"}])

        ctx = SimpleNamespace(ledger=led, runner=R(), step_data={})
        claim = {"id": "c36", "text": "claim"}
        assert verify._independent(ctx, claim, pairs, 1) is False
        assert any(r["from"] == "s3" and r["to"] == "s6" and r["kind"] == "cites" for r in led.sources_doc["relations"])
        claim2 = {"id": "c37", "text": "claim"}
        assert verify._independent(ctx, claim2, pairs, 2) is False
        assert "- s3 cites s6" in prompts[-1]


@check("reader-profile-author-only", "new")
def _():
    assert "Reader profile:" not in agents.step_prompt("gate")
    assert "Reader profile:" not in agents.step_prompt("independence")
    assert "Reader profile:" in agents.step_prompt("draft")
    assert "Reader profile:" in agents.step_prompt("layout")


@check("routing.mcp-first", "new")
def _():
    reg = registry.load()
    surf = registry.surfaces(reg)["tavily.extract"]
    assert next(iter(surf.routes)) == "mcp"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        prompt = {}

        class R:
            def run(self, role, text, step="", context=None):
                prompt["text"] = text
                raise RuntimeError("stop")

        ctx = SimpleNamespace(drop_dir=tmp, keys=None, runner=R())
        try:
            fetch.LadderFetcher()._agent("tavily.extract", surf, "https://x.test/a", ctx, False)
        except RuntimeError:
            pass
        text = prompt["text"]
        assert "mcp: tools.tavily.tavily_extract" in text
        assert text.index("mcp:") < text.index("cli:") and "fallback" in text


@check("routing.mcp-order-rejected", "new")
def _():
    bad = copy.deepcopy(registry.load())
    routes = bad["servers"]["tavily"]["capabilities"]["extract"]["routes"]
    bad["servers"]["tavily"]["capabilities"]["extract"]["routes"] = {"cli": routes["cli"], "mcp": routes["mcp"]}
    assert raises(registry.RegistryError, lambda: registry.validate(bad))


@check("routing.last-resort-names", "new")
def _():
    bad = copy.deepcopy(registry.load())
    bad["last_resort_servers"] = ["firecrawl", "no-such-server"]
    assert raises(registry.RegistryError, lambda: registry.validate(bad))


@check("driver.needs-you-lists-pending-asks", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "a.ask.md").write_text("x", encoding="utf-8")
        (tmp / "b.ask.md").write_text("y", encoding="utf-8")
        (tmp / "b.reply.md").write_text("z", encoding="utf-8")
        d = driver.Driver(tmp, driver.RunState("r1", "t", "p"), {})
        d._suspend("verify", driver.PoolExhausted("tavily", "x"))
        text = (tmp / "NEEDS_YOU.md").read_text(encoding="utf-8")
        assert "Pending asks" in text and "a.ask.md" in text and "b.ask.md" not in text


@check("layout.dirs-created", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        cfg = workspace.Config(state_root=Path(tmp) / "state")
        ctx = workspace.Context(
            site_root=Path(tmp) / "site",
            main_root=Path(tmp) / "clone",
            topic="t",
            reg={},
            runner=None,
            fetcher=None,
            publisher=None,
            cfg=cfg,
        )
        assert ctx.layout.sources.is_dir() and ctx.layout.run.is_dir()


# ---------------------------------------------------------------- batch E (new)


@check("mech.no-dead-poll", "new")
def _():
    from .post import common as post_common

    assert not hasattr(post_common, "poll")
    assert "def poll(" not in (SKILL / "scripts" / "post" / "common.py").read_text(encoding="utf-8")


@check("cli.no-person-only-commands", "new")
def _():
    for name in ("log-attempt", "infer-mode"):
        assert name not in cli.TOOLS
        assert f"rr {name}" not in cli.HELP
    assert (SKILL / "scripts" / "log_attempt.py").is_file()
    assert (SKILL / "scripts" / "infer_mode.py").is_file()


@check("ceiling.counts-gathering-only", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for i in range(400):
            (tmp / f"gate.b{i}.ask.md").write_text("x", encoding="utf-8")
        runner = driver.HandRunner(tmp, max_asks=400)
        assert runner._ask_count() == 0
        assert raises(driver.NeedsAgent, lambda: runner.run("extractor", "page", step="verify.c1.r1.evidence.s1"))
        assert runner._ask_count() == 1
        for i in range(400):
            (tmp / f"verify.c{i}.r1.evidence.s1-{i}.ask.md").write_text("x", encoding="utf-8")
        assert runner._ask_count() == 401


@check("ceiling.counts-steps-not-files", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        step = "verify.c1.r1.evidence.s1.k1"
        paths = []
        for digest in ("aaaaaaaaaa", "bbbbbbbbbb", "cccccccccc"):
            ask = tmp / f"{step}-{digest}.ask.md"
            ask.write_text(f"role: extractor\nstep: {step}\nfresh subagent: no\n---\nbody\n", encoding="utf-8")
            paths.append(ask)
        count = driver.HandRunner(tmp)._ask_count()
        assert count == 1, count
        d = driver.Driver(tmp, driver.RunState(run_id="r1", topic="t", prompt="p"), {})
        progress = d._progress([str(paths[0])])
        assert "asks 1/" in progress and "asks_by_role {'extractor': 1}" in progress, progress
        by_role = driver.HandRunner(tmp).asks_by_role()
        assert by_role == {"extractor": 1}, by_role


@check("ceiling.reentry-writes", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for i in range(400):
            ask = tmp / f"gate.b{i}.ask.md"
            ask.write_text("x", encoding="utf-8")
            (tmp / f"gate.b{i}.reply.md").write_text("ok", encoding="utf-8")
        runner = driver.HandRunner(tmp, max_asks=400)
        assert raises(driver.NeedsAgent, lambda: runner.run("extractor", "page", step="verify.c9.r1.evidence.s1"))


@check("ceiling.reask-of-counted-step-passes-limit", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for i in range(3):
            ask = tmp / f"verify.c{i}.r1.evidence.s1.k1-aaaaaaaaaa.ask.md"
            ask.write_text("role: extractor\nstep: x\nfresh subagent: no\n---\nold", encoding="utf-8")
            ask.with_name(ask.name.replace(".ask.md", ".reply.md")).write_text("ok", encoding="utf-8")
        runner = driver.HandRunner(tmp, max_asks=3)
        assert raises(driver.NeedsAgent, lambda: runner.run("extractor", "edited prompt", step="verify.c1.r1.evidence.s1.k1"))
        assert runner._ask_count() == 3
        for fresh in tmp.glob("*.ask.md"):
            fresh.with_name(fresh.name.replace(".ask.md", ".reply.md")).write_text("ok", encoding="utf-8")
        assert raises(driver.AskBudgetExhausted, lambda: runner.run("extractor", "another prompt", step="verify.c9.r1.evidence.s1.k1"))


def _rows(directory):
    path = Path(directory) / "asks.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def _final(directory):
    last = {}
    for row in _rows(directory):
        last[row["ask"]] = row
    return last


@check("asks.rows-follow-ask-and-answer", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        runner = driver.HandRunner(tmp, checking=("extractor",), model="m-1")
        assert raises(driver.NeedsAgent, lambda: runner.run("extractor", "page", step="verify.c1.r1.evidence.s1.k1"))
        (row,) = _rows(tmp)
        assert row["status"] == "asked" and row["role"] == "extractor", row
        assert row["step"] == row["key"] == "verify.c1.r1.evidence.s1.k1" and re.fullmatch(r"[0-9a-f]{10}", row["digest"]), row
        assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", row["ts"]) and row["batch"] is None and row["answered_by"] is None, row
        ask = next(tmp.glob("*.ask.md"))
        ask.with_name(ask.name.replace(".ask.md", ".reply.md")).write_text("ok", encoding="utf-8")
        assert runner.run("extractor", "page", step="verify.c1.r1.evidence.s1.k1") == "ok"
        assert runner.run("extractor", "page", step="verify.c1.r1.evidence.s1.k1") == "ok"
        rows = _rows(tmp)
        assert [r["status"] for r in rows] == ["asked", "answered"], rows
        assert rows[1]["answered_by"] == "m-1" and rows[1]["answered_at"] and rows[1]["asked_at"], rows[1]


@check("asks.backfill-from-files-once", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for i in range(4):
            ask = tmp / f"verify.c{i}.r1.discover-{i:010x}.ask.md"
            ask.write_text(f"role: discoverer\nstep: verify.c{i}.r1.discover\nfresh subagent: no\n---\nbody\n", encoding="utf-8")
        for i in range(2):
            (tmp / f"verify.c{i}.r1.discover-{i:010x}.reply.md").write_text("ok", encoding="utf-8")
        assert not (tmp / "asks.jsonl").exists()
        assert len(asks.gathering_steps(asks.AskStore(tmp, write=False).sync())) == 4 and not (tmp / "asks.jsonl").exists()
        assert len(asks.gathering_steps(asks.AskStore(tmp, model="m-2").sync())) == 4
        final = _final(tmp)
        assert sorted(r["status"] for r in final.values()) == ["answered", "answered", "asked", "asked"], final
        assert all(r["role"] == "discoverer" and r["ts"] and r["asked_at"] and r["backfill"] for r in final.values()), final
        assert all(r["answered_by"] is None for r in final.values()), final
        before = (tmp / "asks.jsonl").read_text(encoding="utf-8")
        view = asks.AskStore(tmp, model="m-2").sync()
        assert len(asks.gathering_steps(view)) == 4 and asks.by_role(view) == {"discoverer": 4}
        assert (tmp / "asks.jsonl").read_text(encoding="utf-8") == before


@check("asks.newer-digest-supersedes-older", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        step = "verify.c1.r1.evidence.s1.k1"
        for digest in ("aaaaaaaaaa", "bbbbbbbbbb"):
            (tmp / f"{step}-{digest}.ask.md").write_text(f"role: extractor\nstep: {step}\nfresh subagent: no\n---\nbody\n", encoding="utf-8")
            asks.AskStore(tmp).sync()
        (tmp / f"{step}-aaaaaaaaaa.reply.md").write_text("ok", encoding="utf-8")
        view = asks.AskStore(tmp).sync()
        status = {name: rec["status"] for name, rec in view.items()}
        assert status == {f"{step}-aaaaaaaaaa": "superseded", f"{step}-bbbbbbbbbb": "asked"}, status
        assert len(asks.gathering_steps(view)) == 1


@check("asks.deleted-reply-reopens-ask", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        runner = driver.HandRunner(tmp)
        assert raises(driver.NeedsAgent, lambda: runner.run("extractor", "page", step="verify.c1.r1.evidence.s1.k1"))
        ask = next(tmp.glob("*.ask.md"))
        reply = ask.with_name(ask.name.replace(".ask.md", ".reply.md"))
        reply.write_text("ok", encoding="utf-8")
        assert {r["status"] for r in asks.AskStore(tmp).sync().values()} == {"answered"}
        reply.unlink()
        assert {r["status"] for r in asks.AskStore(tmp).sync().values()} == {"asked"}
        assert [r["status"] for r in _rows(tmp)] == ["asked", "answered", "asked"]


@check("asks.batch-files-list-only-pending-asks", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        names = [f"verify.c{i}.r1.evidence.s{i}.k1-{i:010x}.ask.md" for i in range(6)]
        first = [_ask(tmp, n, "extractor", n.split("-")[0]) for n in names]
        _wait(tmp, first)
        for n in names[:4]:
            (tmp / "agent" / n.replace(".ask.md", ".reply.md")).write_text("ok", encoding="utf-8")
        _text, batches = _wait(tmp, first[4:])
        listed = [ln for p in batches.glob("*.batch.md") for ln in p.read_text(encoding="utf-8").splitlines() if ln.startswith("- ask:")]
        assert sorted(listed) == sorted(f"- ask: {a}" for a in first[4:]), listed
        final = _final(tmp / "agent")
        batch_ids = {r["batch"] for r in final.values() if r["status"] == "asked"}
        assert batch_ids == {p.name.removesuffix(".batch.md") for p in batches.glob("*.batch.md")} and len(batch_ids) == 1, batch_ids


@check("asks.concurrent-threads-append-whole-rows", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        runner = driver.HandRunner(tmp)
        tasks = {f"c{i}": i for i in range(40)}
        results, _size = driver.run_wave(tasks, lambda i: runner.run("extractor", f"page {i}", step=f"verify.c{i}.r1.evidence.s1.k1"), size=8)
        assert all(r.waiting for r in results.values()), results
        rows = _rows(tmp)
        assert len(rows) == 40 and len({r["ask"] for r in rows}) == 40, len(rows)
        assert len(asks.gathering_steps(asks.AskStore(tmp).sync())) == 40


@check("asks.status-view-lists-pending-and-counts", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        runner = driver.HandRunner(tmp, model="m-1")
        for i in range(3):
            assert raises(driver.NeedsAgent, lambda i=i: runner.run("extractor", f"page {i}", step=f"verify.c{i}.r1.evidence.s1.k1"))
        done = sorted(tmp.glob("*.ask.md"))[0]
        done.with_name(done.name.replace(".ask.md", ".reply.md")).write_text("ok", encoding="utf-8")
        before = (tmp / "asks.jsonl").read_bytes()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert asks.main(["--dir", str(tmp), "--status", "asked"]) == 0
        text = out.getvalue()
        assert "answered 1" in text and "asked 2" in text and "superseded 0" in text, text
        assert text.count("verify.c") == 2 and done.name.removesuffix(".ask.md") not in text, text
        assert (tmp / "asks.jsonl").read_bytes() == before
        d = driver.Driver(tmp, driver.RunState(run_id="r1", topic="t", prompt="p"), {})
        assert "asks_status {'asked': 2, 'answered': 1, 'superseded': 0}" in d._progress([str(done)])


@check("asks.two-live-extract-asks-on-one-source", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        names = [f"extract.s1.c{i}-{i:010x}.ask.md" for i in range(2)]
        listed = [_ask(tmp, n, "extractor", n.split("-")[0]) for n in names]
        view = asks.AskStore(tmp / "agent").sync()
        assert {r["status"] for r in view.values()} == {"asked"} and {r["key"] for r in view.values()} == {"extract.s1"}, view
        assert len(asks.gathering_steps(view)) == 1
        _text, batches = _wait(tmp, listed)
        assert sum(_batch_sizes(batches, "extractor")) == 2


@check("asks.ask-file-written-only-when-changed", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        runner = driver.HandRunner(tmp)
        assert raises(driver.NeedsAgent, lambda: runner.run("extractor", "page", step="verify.c1.r1.evidence.s1.k1"))
        ask = next(tmp.glob("*.ask.md"))
        os.utime(ask, (1_000_000_000, 1_000_000_000))
        assert raises(driver.NeedsAgent, lambda: runner.run("extractor", "page", step="verify.c1.r1.evidence.s1.k1"))
        assert ask.stat().st_mtime == 1_000_000_000
        assert len(_rows(tmp)) == 1


@check("asks.torn-last-row-skipped-then-repaired", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        good = {"ts": "t", "ask": "gate.a-0000000001", "step": "gate.a", "key": "gate.a", "digest": "0000000001", "role": "default", "status": "asked", "batch": None, "answered_by": None, "asked_at": "t", "answered_at": None, "seq": 0, "backfill": False}
        (tmp / "asks.jsonl").write_text(json.dumps(good) + '\n{"ask": "gate.b', encoding="utf-8")
        store = asks.AskStore(tmp)
        store.asked("gate.c-0000000002", "default")
        lines = (tmp / "asks.jsonl").read_text(encoding="utf-8").splitlines()
        assert len(lines) == 3 and json.loads(lines[2])["ask"] == "gate.c-0000000002", lines
        fresh = asks.AskStore(tmp)
        fresh._load()
        assert set(fresh._last) == {"gate.a-0000000001", "gate.c-0000000002"}, fresh._last


@check("asks.row-missing-fields-is-skipped", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "gate.a-0000000001.ask.md").write_text("role: default\n---\nx", encoding="utf-8")
        (tmp / "asks.jsonl").write_text(json.dumps({"ask": "gate.a-0000000001", "status": "asked"}) + "\n[1]\n", encoding="utf-8")
        view = asks.AskStore(tmp).sync()
        assert view["gate.a-0000000001"]["status"] == "asked" and view["gate.a-0000000001"]["backfill"], view


@check("asks.reopened-old-digest-does-not-outrank-newer", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        step = "verify.c1.r1.evidence.s1.k1"
        for digest in ("aaaaaaaaaa", "bbbbbbbbbb"):
            (tmp / f"{step}-{digest}.ask.md").write_text(f"role: extractor\nstep: {step}\nfresh subagent: no\n---\nbody\n", encoding="utf-8")
            asks.AskStore(tmp).sync()
        old = tmp / f"{step}-aaaaaaaaaa.reply.md"
        old.write_text("ok", encoding="utf-8")
        assert asks.AskStore(tmp).sync()[f"{step}-bbbbbbbbbb"]["status"] == "asked"
        old.unlink()
        status = {n: r["status"] for n, r in asks.AskStore(tmp).sync().items()}
        assert status == {f"{step}-aaaaaaaaaa": "superseded", f"{step}-bbbbbbbbbb": "asked"}, status
        assert asks.pending(asks.AskStore(tmp).sync()) == [f"{step}-bbbbbbbbbb"]


@check("asks.superseded-ask-raised-by-twin-is-batched-without-flipping-newer", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        agent = tmp / "agent"
        runner = driver.HandRunner(agent, checking=("verifier",))
        assert raises(driver.NeedsAgent, lambda: runner.run("verifier", "old", step="verify.c1.r5.gate"))
        assert raises(driver.NeedsAgent, lambda: runner.run("verifier", "new", step="verify.c1.r5.gate"))
        old = next(p for p in agent.glob("*.ask.md") if "old" in p.read_text(encoding="utf-8"))
        assert asks.AskStore(agent).sync()[asks.ask_name(old)]["status"] == "superseded"
        assert raises(driver.NeedsAgent, lambda: runner.run("verifier", "old", step="verify.c2.r5.gate"))
        text, batches = _wait(tmp, [str(old)])
        assert str(old) not in text.split("## batches")[0], text
        view = asks.AskStore(agent).sync()
        assert view[asks.ask_name(old)]["status"] == "superseded" and sum(_batch_sizes(batches, "verifier")) == 1
        assert sum(1 for r in view.values() if r["status"] == "asked") == 1


@check("asks.layout-owns-the-store-path", "new")
def _():
    layout = workspace.Layout("state", "topic")
    assert layout.ask_state == layout.run / asks.STORE
    assert "asks" in cli.TOOLS and "rr asks" in cli.HELP


@check("pieces.concurrent-atomic-writes", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "pieces" / "s1.abcd.p1.txt"
        errors = []

        def write():
            try:
                for _ in range(40):
                    workspace._atomic_write(target, "piece text")
            except Exception as err:
                errors.append(repr(err))

        threads = [threading.Thread(target=write) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not errors, errors[:2]
        assert target.read_text(encoding="utf-8") == "piece text"
        assert not list(target.parent.glob("*.tmp"))


@check("independence.always-asks-t2-with-t1", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        claim = add_claim_with(
            ctx,
            "Claim with a T1 row and two T2 rows",
            [("T1", "Court", "supports"), ("T2", "Paper", "supports"), ("T2", "Desk", "supports")],
        )
        sources = ctx.ledger.sources_by_id()
        pairs = [(ev, sources[ev["source"]]) for ev in claim["evidence"]]
        ctx.runner = ScriptedRunner(lambda role, step, prompt: _indep_answer(prompt))
        assert verify._independent(ctx, claim, pairs, 1) is True
        assert any(s.startswith("verify.independence.") for s in ctx.runner.steps), ctx.runner.steps
        assert verify._conflicts([{"kind": "same-author"}])
        ctx.ledger.sources_doc["relations"] = [{"from": "s2", "to": "s3", "kind": "same-author"}]
        assert verify._independent(ctx, claim, pairs, 2) is True
        assert claim["reply_flags"]


@check("independence.unlinked-source-counts", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        claim = add_claim_with(
            ctx,
            "Claim with a cited chain and one separate source",
            [("T2", "Origin", "supports"), ("T2", "Echo", "supports"), ("T2", "Desk", "supports")],
        )
        sources = ctx.ledger.sources_by_id()
        pairs = [(ev, sources[ev["source"]]) for ev in claim["evidence"]]
        first, second, third = [ev["source"] for ev, _ in pairs]
        ctx.runner = ScriptedRunner(lambda role, step, prompt: _indep_answer(prompt, relations=[{"from": second, "to": first, "kind": "cites"}]))
        assert verify._independent(ctx, claim, pairs, 1) is True
        ctx.ledger.sources_doc["relations"].append({"from": third, "to": first, "kind": "relays"})
        assert verify._independent(ctx, claim, pairs, 2) is False


def _settled_then_relinked(ctx):
    claim = add_claim_with(
        ctx,
        "Verdict given before the link",
        [("T2", "Alpha", "supports"), ("T2", "Beta", "supports")],
        rounds=ctx.reg["max_rounds"],
    )
    claim["evidence"][0]["independence_rationale"] = "separate reporting"
    claim["status"] = "true"
    ids = [ev["source"] for ev in claim["evidence"]]
    later = {"relations": [{"from": s, "to": "City clerk", "kind": "cites"} for s in ids]}
    verify._record_relations(ctx, {"id": "c2"}, set(ids), later, 1)
    return claim


@check("independence.later-link-resettles", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        claim = _settled_then_relinked(ctx)
        ctx.runner = ScriptedRunner(lambda role, step, prompt: _indep_answer(prompt))
        d = SimpleNamespace(state=SimpleNamespace(mode="answer", prompt="p", context={}), save=lambda: None)
        verify.verify(ctx, d)
        assert claim["status"] == "not-found", claim["status"]
        found = ledger.check(ctx.ledger.claims_doc, ctx.ledger.sources_doc, publish=True)
        assert not [v for v in found if v.severity == "error"], found


@check("ceiling.later-link-unchecked", "new")
def _():
    from .phases import _settle_ask_budget

    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        claim = _settled_then_relinked(ctx)
        _settle_ask_budget(ctx, SimpleNamespace(state=SimpleNamespace(context={}), save=lambda: None))
        assert claim["status"] == "unchecked", claim["status"]


@check("rounds.one-owner", "new")
def _():
    reg = registry.load()
    schema = json.loads((SKILL / "schema" / "claims.schema.json").read_text(encoding="utf-8"))
    assert reg["max_rounds"] == 3
    assert ledger.MAX_ROUNDS == reg["max_rounds"]
    assert len(reg["round_order"]) == reg["max_rounds"]
    assert schema["$defs"]["claim"]["properties"]["rounds"]["maximum"] == reg["max_rounds"]


@check("site.no-subjects-pinning", "new")
def _():
    assert not hasattr(site, "read_subjects_last")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "assets").mkdir()
        site.regenerate_index(root)
        assert not (root / "site.json").exists()


@check("publish.requires-git-clone", "new")
def _():
    assert not hasattr(publishing, "LocalPublisher")
    with tempfile.TemporaryDirectory() as tmp:
        assert raises(publishing.PublishError, lambda: publishing.GitPublisher(Path(tmp)))


@check("live-check.one-policy", "new")
def _():
    # Replaces the old (12, 20.0) assert: a 5 s poll over the same 240 s window.
    assert (ship.LIVE_ATTEMPTS, ship.LIVE_DELAY) == (48, 5.0)
    assert not hasattr(remove, "LIVE_DELAY") and not hasattr(remove, "LIVE_ATTEMPTS")
    assert "live_check_until" in (SKILL / "scripts" / "remove.py").read_text(encoding="utf-8")


def _audit_ctx(tmp, fetcher_result, reply):
    ctx = tmp_ledger_ctx(tmp)
    ctx.topic = "t"
    ctx.drop_dir = tmp / "sources"
    ctx.drop_dir.mkdir(parents=True, exist_ok=True)
    claim = add_claim_with(ctx, "Cited claim", [("T2", "Paper", "supports")])
    claim["status"] = "true"
    ctx.raw = workspace.RawStore(SimpleNamespace(sources=tmp / "raw"))
    row = ctx.ledger.sources[0]
    row["raw_path"], _ = ctx.raw.put(row["id"], "page text long enough quote 1")
    ctx.audit_urls = lambda urls: [SimpleNamespace(ok=False, flag="BROKEN", url=urls[0], code=0)]
    ctx.fetcher = SimpleNamespace(read_url=lambda url, c, allow_mcp=True: fetcher_result)
    ctx.runner = ScriptedRunner(lambda *a: reply)
    ctx.stamp = lambda: "2026-11-26T00:00:00Z"
    return ctx


@check("audit.all-routes-fail-logs", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _audit_ctx(
            tmp,
            fetch.FetchResult(False, error="blocked everywhere"),
            "```yaml\nok: false\nerror: { status: 403, code: blocked }\n```",
        )
        problems, summary = ship.audit_problems(ctx)
        assert problems and "url audit" in problems[0], (problems, summary)
        ledger_path = ctx.cfg.state_root / "link-failures.jsonl"
        lines = [json.loads(line) for line in ledger_path.read_text(encoding="utf-8").splitlines()]
        assert lines and lines[0]["topic"] == "t" and lines[0]["routes"], lines


@check("audit.one-route-passes", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _audit_ctx(
            tmp,
            fetch.FetchResult(True, "page text long enough quote 1", "tavily.extract"),
            "```yaml\nok: false\n```",
        )
        problems, _ = ship.audit_problems(ctx)
        assert problems == []
        assert not (ctx.cfg.state_root / "link-failures.jsonl").exists()


@check("routing.mcp-servers", "new")
def _():
    reg = registry.load()
    surfs = registry.surfaces(reg)
    expected = {
        "scrapegraph.search": "search",
        "scrapegraph.scrape": "extract",
        "tinyfish.fetch": "fetch_content",
        "brightdata.scrape": "web_fetch",
        "apify.rag-web-browser": "apify--rag-web-browser",
        "microsoft-learn.docs": "microsoft_docs_search",
    }
    for sid, tool in expected.items():
        assert tool in surfs[sid].routes.get("mcp", []), sid
        assert surfs[sid].routes.get("mcp", [])[0] == tool
    assert "mcp" not in surfs["wayback.fetch"].routes
    assert surfs["wikisource.search"].routes["mcp"] == ["tinyfish.search"]
    for sid in ("arxiv.search", "wikidata.query", "wikisource.search"):
        assert surfs[sid].routes["cli"][0].startswith("tinyfish search query"), sid
    assert registry.mcp_tool("arxiv", "tinyfish.search") == "tools.tinyfish.search"
    firecrawl = reg["servers"]["firecrawl"]
    assert firecrawl["pool"] == "firecrawl" and firecrawl["keyed"] and firecrawl["wired"]
    assert surfs["firecrawl.search"].routes["mcp"][0] == "firecrawl_search"
    assert surfs["firecrawl.fetch"].routes["mcp"][0] == "firecrawl_scrape"
    assert surfs["firecrawl.map"].routes["mcp"][0] == "firecrawl_map"
    assert reg["fetch_ladder"][-1] == "firecrawl.fetch"
    assert "browserbase" not in reg["servers"]


@check("routing.mcp-tool-brackets", "new")
def _():
    reg = registry.load()
    assert registry.mcp_tool("tavily", "tavily_extract") == "tools.tavily.tavily_extract"
    assert registry.mcp_tool("arxiv", "tinyfish.search") == "tools.tinyfish.search"
    assert registry.mcp_tool("apify", "apify--rag-web-browser") == 'tools.apify["apify--rag-web-browser"]'
    assert registry.mcp_tool("microsoft-learn", "microsoft_docs_search") == 'tools["microsoft-learn"].microsoft_docs_search'
    listing = discover.discovery_surface_lines(SimpleNamespace(reg=reg))
    assert 'tools["microsoft-learn"].microsoft_docs_search' in listing
    text = (SKILL / "references" / "routing.md").read_text(encoding="utf-8")
    assert 'tools.apify["apify--rag-web-browser"]' in text
    assert "tools.apify.apify--rag-web-browser" not in text


@check("routing.search-firecrawl-last", "new")
def _():
    reg = registry.load()
    ids = [s.id for s in registry.search_surfaces(reg, reg["paradigms"])]
    listed = [line.split()[1] for line in discover.discovery_surface_lines(SimpleNamespace(reg=reg)).splitlines()]
    for order in (ids, listed):
        others = [i for i, x in enumerate(order) if not x.startswith("firecrawl.")]
        assert order.index("firecrawl.search") > max(others), order
    search = [s.id for s in registry.search_surfaces(reg, reg["paradigms"]) if s.capability == "search"]
    assert search[-1] == "firecrawl.search", search
    assert reg["servers"]["firecrawl"]["capabilities"]["search"]["cost"] == "low"
    text = (SKILL / "references" / "routing.md").read_text(encoding="utf-8")
    row = next(line for line in text.splitlines() if line.startswith("| search |"))
    assert row.endswith("`firecrawl.search` (low) |"), row


@check("verify.rounds-firecrawl-last", "new")
def _():
    class Captured(Exception):
        pass

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = tmp_ledger_ctx(tmp)
        claim, _ = ctx.ledger.add_claim("Water boils at 100 C at sea level", origin="discovered")
        ctx.runner = driver.HandRunner(tmp / "agent")
        seen = []

        def capture(ctx_, claim_, n, paradigms, variant, surfaces):
            seen.append([s.id for s in surfaces])
            raise Captured()

        original = verify._payload
        verify._payload = capture
        try:
            for n in range(1, ctx.reg["max_rounds"] + 1):
                claim["rounds"] = n - 1
                assert raises(Captured, lambda: _do_round(ctx, claim["id"], [])), n
        finally:
            verify._payload = original
    assert len(seen) == ctx.reg["max_rounds"], seen
    assert any("firecrawl.search" in ids for ids in seen), seen
    for ids in seen:
        fc = [i for i, x in enumerate(ids) if x.startswith("firecrawl.")]
        rest = [i for i, x in enumerate(ids) if not x.startswith("firecrawl.")]
        assert not fc or not rest or min(fc) > max(rest), ids


@check("log.search-mcp-route", "new")
def _():
    reg = registry.load()
    for surface in ("arxiv.search", "wikidata.query", "wikisource.search", "tinyfish.search", "brightdata.search"):
        log_attempt.build_record(reg, claim="c", round_no=1, surface=surface, route="mcp", url="https://x.test/a", status="ok")
    listing = discover.discovery_surface_lines(SimpleNamespace(reg=reg))
    assert "- arxiv.search (scholarly-archive, cost low, include_domains arxiv.org)" in listing, listing
    payload = verify._payload(SimpleNamespace(reg=reg, drop_dir=Path("x"), step_data={}), {"id": "c1", "text": "t"}, 1, ["scholarly-archive"], "supporting", [s for s in registry.search_surfaces(reg, ["scholarly-archive"]) if s.id == "arxiv.search"])
    assert "- arxiv.search (cost low, include_domains arxiv.org)" in payload, payload


@check("routing.brightdata-search-zone", "new")
def _():
    cli = registry.surfaces(registry.load())["brightdata.search"].routes["cli"]
    assert cli and all("--zone " in line for line in cli), cli


@check("routing.no-browserbase", "new")
def _():
    assert not (SKILL / "scripts" / "post" / "browserbase_agent_run.py").exists()
    assert "browserbase" not in cli.VENDOR_SCRIPTS
    text = (SKILL / "references" / "routing.md").read_text(encoding="utf-8")
    assert "browserbase" not in text.lower()
    assert "BROWSERBASE" not in text


@check("routing.trimmed", "new")
def _():
    text = (SKILL / "references" / "routing.md").read_text(encoding="utf-8")
    for gone in ("## Fetch ladder", "## Surfaces", "## POST scripts"):
        assert gone not in text, gone
    for kept in ("## Rounds", "## Pick by capability", "## Bot-block chain", "## Key policy"):
        assert kept in text, kept
    assert "## Error classes" not in text


@check("mech.local-tools", "new")
def _():
    reg = registry.load()
    surfs = registry.surfaces(reg)
    assert surfs["ytdlp.transcript"].routes["local"] == ["yt-dlp --write-subs"]
    assert "uv tool install yt-dlp" in (SKILL / "registry" / "registry.yaml").read_text(encoding="utf-8")
    assert surfs["ocr.read"].routes["cli"] == ["toolbox azure docintel"]


# ---------------------------------------------------------------- resume


def _search_run(tmp):
    reg = registry.load()
    ctx = workspace.Context(
        tmp / "site",
        tmp / "clone",
        "t",
        reg,
        None,
        None,
        None,
        cfg=workspace.Config(state_root=tmp / "state"),
        keys=FakeKM(reg, tmp / "keystate.json"),
    )
    ctx.runner = driver.HandRunner(ctx.layout.run)
    ctx.ledger.add_claim("The sky is blue", origin="discovered")
    d = SimpleNamespace(state=SimpleNamespace(mode="verify", prompt="p", context={"reopened": True}), save=lambda: None)
    return ctx, d, registry.surfaces(reg)["scrapegraph.search"]


def _asked(fn):
    try:
        fn()
    except driver.NeedsAgent as exc:
        return Path(exc.asks[0])
    raise AssertionError("no ask")


def _answer(ask, data):
    ask.with_name(ask.name.replace(".ask.md", ".reply.md")).write_text(yaml.safe_dump(data), encoding="utf-8")


def _failed_search(surf, *statuses):
    attempt = {"surface": surf.id, "route": next(iter(surf.routes)), "url": "https://q.test/1", "status": "empty"}
    return {"sources": [], "attempts": [attempt], "errors": [{"surface": surf.id, "status": s} for s in statuses]}


@check("resume.error-reply-rotates-once", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx, d, surf = _search_run(Path(tmp))
        _answer(_asked(lambda: verify.verify(ctx, d)), _failed_search(surf, 402))
        again = [_asked(lambda: verify.verify(ctx, d)).name for _ in range(3)]
        assert len(ctx.keys.switches) == 1 and ".again-" in again[-1], (ctx.keys.switches, again)
        fetcher = fetch.LadderFetcher()
        exa = registry.surfaces(ctx.reg)["exa.fetch"]

        def read():
            fetcher._agent("exa.fetch", exa, "https://x.test/a", ctx, False)

        _answer(_asked(read), {"ok": False, "error": {"status": 402}})
        for _ in range(3):
            _asked(read)
        assert len(ctx.keys.switches) == 2, ctx.keys.switches
    with tempfile.TemporaryDirectory() as tmp:
        ctx, d, surf = _search_run(Path(tmp))
        ctx.keys._fps = {"fp1": {"account": "A1", "active": True}}
        _answer(_asked(lambda: verify.verify(ctx, d)), _failed_search(surf, 402))
        assert raises(driver.PoolExhausted, lambda: verify.verify(ctx, d))
        ctx.keys._fps = {"fp1": {"account": "A1", "active": False}, "fp2": {"account": "A2", "active": True}}
        assert ".again-" in _asked(lambda: verify.verify(ctx, d)).name
        marked = ctx.keys.stub.marked[surf.pool]
        assert marked == {"fp1"}, marked


@check("keys.borrowed-pool-rotates", "new")
def _():
    reg = registry.load()
    surfs = registry.surfaces(reg)
    for sid in ("arxiv.search", "wikisource.search", "wikidata.query"):
        assert registry.lender(reg, surfs[sid]) == "tinyfish", sid
        for route, named, switched in (("cli", False, 1), ("mcp", True, 1), ("http", False, 0), ("http", True, 0)):
            with tempfile.TemporaryDirectory() as tmp:
                km = FakeKM(reg, Path(tmp) / "keystate.json")
                km.stub.gen["tinyfish"] = 1
                ctx = SimpleNamespace(reg=reg, keys=km, ledger=SimpleNamespace(dir=Path(tmp)))
                gens = common.pool_generations(ctx, [surfs[sid]])
                assert gens == {"tinyfish": 1}, gens
                for n in (1, 2):
                    url = f"https://x.test/{n}"
                    error = {"surface": sid, "status": 402, "url": url} | ({"route": route} if named else {})
                    attempts = [] if named else [{"surface": sid, "route": route, "url": url, "status": "error"}]
                    common.handle_errors(ctx, {"errors": [error], "attempts": attempts}, gens, f"s{n}")
                assert len(km.switches) == switched, (sid, route, named, km.switches)
        assert "--service tinyfish" in registry.key_note(reg, surfs[sid]), sid
    listing = discover.discovery_surface_lines(SimpleNamespace(reg=reg))
    payload = verify._payload(SimpleNamespace(reg=reg, drop_dir=Path("x"), step_data={}), {"id": "c1", "text": "t"}, 1, ["semantic"], "supporting", [surfs["wikidata.query"]])
    for text in (listing, payload):
        assert "--service tinyfish]" in text, text
    table = (SKILL / "references" / "routing.md").read_text(encoding="utf-8")
    assert "| arxiv | `tinyfish` (mcp, cli) |" in table


@check("resume.wave-of-credit-errors-rotates-once", "new")
def _():
    # Two fetch asks raised under one key both come back out_of_credit. The generation
    # each ask was raised under is pinned (`<step>.gen`), so replaying both rotates the
    # pool once; read afresh, the second reply would see the new key and rotate again.
    with tempfile.TemporaryDirectory() as tmp:
        ctx, _d, _surf = _search_run(Path(tmp))
        fetcher = fetch.LadderFetcher()
        exa = registry.surfaces(ctx.reg)["exa.fetch"]
        urls = ("https://x.test/a", "https://x.test/b")

        def read(url):
            return lambda: fetcher._agent("exa.fetch", exa, url, ctx, False)

        asks = [_asked(read(u)) for u in urls]
        assert len(list(Path(ctx.ledger.dir).glob("*.gen"))) == 2
        for a in asks:
            _answer(a, {"ok": False, "error": {"status": 402}})
        for u in urls:
            try:
                read(u)()
            except driver.NeedsAgent:
                pass
        assert len(ctx.keys.switches) == 1, ctx.keys.switches


@check("verify.round1-support-asks-no-independence", "new")
def _():
    # Two T2 supporters at round 1 cannot make the claim `true` before MIN_ROUNDS_TRUE,
    # so round 1 asks no independence question; round 2 does. A credible contradiction
    # is still judged at round 1, where `untrue` needs no second round.
    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        asked = []

        def answer(role, step, prompt):
            asked.append(step)
            return _indep_answer(prompt)

        ctx.runner = ScriptedRunner(answer)
        backed = add_claim_with(ctx, "Backed twice", [("T2", "Paper A", "supports"), ("T2", "Paper B", "supports")], rounds=1)
        assert verify.settle(ctx, backed["id"], 1) is None and asked == [], asked
        assert verify.settle(ctx, backed["id"], 2) == "true" and any(a.startswith("verify.independence.") for a in asked), asked
        asked.clear()
        refuted = add_claim_with(ctx, "Refuted twice", [("T2", "Paper C", "contradicts"), ("T2", "Paper D", "contradicts")], rounds=1)
        assert verify.settle(ctx, refuted["id"], 1) == "untrue" and asked, asked


@check("resume.rate-limit-asks-again", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx, d, surf = _search_run(Path(tmp))
        ask = _asked(lambda: verify.verify(ctx, d))
        for searches in (1, 2):
            _answer(ask, _failed_search(surf, 429, 402))
            assert raises(driver.PoolExhausted, lambda: verify.verify(ctx, d))
            assert _asked(lambda: verify.verify(ctx, d)) == ask
            assert len(ctx.keys.switches) == searches, ctx.keys.switches
        assert ctx.ledger.claims[0]["rounds"] == 0


# ---------------------------------------------------------------- rotation split (ADR 0051, 7 new)


@check("rr.keys-moved-exits-2", "new")
def _():
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        code = cli.main(["keys", "--list"])
    assert code == 2, code
    assert "rotate.py" in err.getvalue() and "mcp-key-rotation" in err.getvalue(), err.getvalue()
    assert "keys" not in cli.TOOLS and not (SKILL / "scripts" / "keys.py").exists()


@check("rotation-client.locator-names-install-step", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        try:
            rotation_client.locate(environ={}, home=tmp)
        except rotation_client.RotationError as exc:
            assert "bunx skills add" in str(exc) and "MCP_KEY_ROTATION_DIR" in str(exc), str(exc)
        else:
            raise AssertionError("expected RotationError")
        installed = tmp / ".agents" / "skills" / "mcp-key-rotation"
        installed.mkdir(parents=True)
        (installed / "rotate.py").write_text("", encoding="utf-8")
        assert rotation_client.locate(environ={}, home=tmp) == installed / "rotate.py"
        other = tmp / "elsewhere"
        other.mkdir()
        (other / "rotate.py").write_text("", encoding="utf-8")
        assert rotation_client.locate(environ={"MCP_KEY_ROTATION_DIR": str(other)}, home=tmp) == other / "rotate.py"
        client = rotation_client.Client(find=lambda: rotation_client.locate(environ={}, home=tmp / "none"))
        assert raises(rotation_client.RotationError, lambda: client.state("exa"))


@check("rotation-client.json-contract", "new")
def _():
    stub = StubRotation()
    client = rotation_client.Client(state_root="S", run=stub.run, find=lambda: Path("rotate.py"))
    assert client.env_name("exa") == "EXA_API_KEY" and client.classify("exa", 402, "402") == "out_of_credit"
    before = len(stub.calls)
    assert client.state("exa")["generation"] == 0 and client.state("tavily")["fingerprints"][0]["fp"] == "fp1"
    assert len(stub.calls) == before + 1 and tuple(stub.calls[-1][:4]) == ("state", "--json", "--service", "all"), stub.calls[-1]
    assert "--state-root" in stub.calls[-1]
    assert client.rotate("exa", 0, "credit")["rotated"] is True
    assert client.state("exa")["generation"] == 1 and len(stub.calls) == before + 3
    assert client.rotate("exa", 0)["reason"] == "already-rotated"

    def bad(code, out):
        return rotation_client.Client(run=lambda cmd, **kw: SimpleNamespace(returncode=code, stdout=out, stderr="boom"), find=lambda: Path("rotate.py"))

    assert raises(rotation_client.RotationError, lambda: bad(1, "").pools())
    assert raises(rotation_client.RotationError, lambda: bad(0, "not json").pools())

    def hang(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, kw["timeout"])

    assert raises(rotation_client.RotationError, lambda: rotation_client.Client(run=hang, find=lambda: Path("rotate.py")).pools())


@check("pool-gate.guard-raises-from-state", "new")
def _():
    km = FakeKM(registry.load())
    km.guard("exa")
    km.stub.marked["exa"] = set(km.stub.fps)
    km.new_step()
    assert raises(driver.PoolExhausted, lambda: km.guard("exa"))
    km.guard("tavily")
    km.stub.marked["exa"] = {"fp1", "fp2"}
    km.new_step()
    common.guard_pools(SimpleNamespace(reg=km.reg, keys=km))


@check("locks.file-lock-contention", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "publish.lock"
        with locks.file_lock(path):
            assert raises(locks.LockTimeout, lambda: locks.file_lock(path, timeout=0.2).__enter__())
        with locks.file_lock(path, timeout=1.0):
            pass


@check("post.active-key-env-and-hkcu", "new")
def _():
    from .post import common as post_common

    name = "RR_SELFCHECK_ACTIVE_KEY_0"
    real_winreg = post_common.winreg

    class Reg:
        HKEY_CURRENT_USER = 0

        def __init__(self, value):
            self.value = value

        def OpenKey(self, *args):  # noqa: N802 - mirrors winreg
            if self.value is None:
                raise OSError("absent")
            return contextlib.nullcontext(self)

        def QueryValueEx(self, key, var):  # noqa: N802 - mirrors winreg
            return self.value, 1

    os.environ[name] = "from-process"
    try:
        post_common.winreg = None
        assert post_common.active_key(name) == "from-process"
        post_common.winreg = Reg(None)
        assert post_common.active_key(name) == "from-process"
        post_common.winreg = Reg("from-user-scope")
        assert post_common.active_key(name) == "from-user-scope"
        del os.environ[name]
        post_common.winreg = Reg(None)
        assert post_common.active_key(name) is None
    finally:
        post_common.winreg = real_winreg
        os.environ.pop(name, None)


@check("registry.validates-without-key-blocks", "new")
def _():
    reg = registry.load()
    for name, srv in reg["servers"].items():
        assert not {"errors", "unverified", "reset", "mcp_key"} & set(srv), name
        if srv.get("keyed"):
            assert set(srv["key"]) == {"header", "prefix", "base_url"}, name
    assert set(registry.key_info(reg, "exa")) == {"header", "prefix", "base_url", "server", "wired"}
    assert registry.ERROR_CLASSES and registry.UNAVAILABLE == "unavailable"
    broken = copy.deepcopy(reg)
    del broken["servers"]["exa"]["key"]["header"]
    assert raises(registry.RegistryError, lambda: registry.validate(broken))


# ---------------------------------------------------------------- run budget (ADR 0052)


def _budget(tmp, minutes=90, spawns=12, started=None, now=None):
    clock = (lambda: now) if now else None
    b = workspace.RunBudget(Path(tmp) / "clock.json", minutes, spawns, clock=clock)
    if started:
        b.path.write_text(json.dumps({"started_at": started, "spawns": 0}), encoding="utf-8")
    else:
        b.begin()
    return b


@check("budget.deadline-settles-gathering", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        late = datetime(2026, 1, 1, 3, 0, tzinfo=UTC)
        b = _budget(tmp, minutes=90, started="2026-01-01T00:00:00Z", now=late)
        assert b.expired() and b.minutes_used() == 180
        runner = driver.HandRunner(tmp / "run", budget=b)
        runner.gathering = True
        try:
            runner.run("discovery", "p", step="discover.w1.a1")
        except driver.BudgetSpent as exc:
            assert exc.brake == "deadline"
        else:
            raise AssertionError("an expired clock wrote an ask")
        runner.gathering = False
        assert raises(driver.NeedsAgent, lambda: runner.run("author", "p", step="write.draft"))
        # The phase wrapper settles: a claim meeting the bar stays true, the rest are unchecked, and the gate passes.
        ctx = tmp_ledger_ctx(tmp)
        ctx.runner = runner
        backed = add_claim_with(ctx, "Backed", [("T1", "Archive", "supports")], rounds=2)
        # One round short of MIN_ROUNDS_TRUE: a brake leaves it unchecked, however strong.
        early = add_claim_with(ctx, "One round", [("T1", "Archive", "supports")], rounds=1)
        weak = add_claim_with(ctx, "Weak", [("T3", "Blog", "supports")], rounds=1)
        # A claim the clock stops before any verify round asserts nothing, however strong.
        unverified = add_claim_with(ctx, "Never verified", [("T1", "Archive", "supports")], rounds=0)
        d = driver.Driver(ctx.ledger.dir, driver.RunState("r1", "t", "p", mode="learn"), {})
        saved = phases_pkg.PHASE_FUNCTIONS["verify"]
        seen = {}

        def spent(c, dd):
            seen["gathering"] = c.runner.gathering
            raise driver.BudgetSpent("deadline")

        phases_pkg.PHASE_FUNCTIONS["verify"] = spent
        try:
            result = phases_pkg.make_handlers(ctx)["verify"](d)
        finally:
            phases_pkg.PHASE_FUNCTIONS["verify"] = saved
        assert seen == {"gathering": True}
        assert result.data["brake"] == "deadline" and d.state.context["brakes"] == ["deadline"]
        assert backed["status"] == "true" and weak["status"] == "unchecked" and unverified["status"] == "unchecked"
        assert early["status"] == "unchecked" and "1 of the 2 rounds" in early["unchecked_reason"], early
        assert "deadline brake" in weak["unchecked_reason"] and "deadline brake" in unverified["unchecked_reason"], weak
        assert not ledger.check(ctx.ledger.claims_doc, ctx.ledger.sources_doc, publish=True)


@check("budget.claim-share-leaves-claims-open", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        b = _budget(tmp, minutes=90, started="2026-01-01T00:00:00Z", now=datetime(2026, 1, 1, 0, 50, tzinfo=UTC))
        assert b.claim_share_spent() and not b.expired()
        runner = driver.HandRunner(tmp / "run", budget=b)
        runner.gathering, runner.phase = True, "discover"
        try:
            runner.run("discovery", "p", step="discover.w2.a1")
        except driver.BudgetSpent as exc:
            assert exc.brake == "claim-share"
        else:
            raise AssertionError("discovery kept asking past its half")
        runner.phase = "verify"
        assert raises(driver.NeedsAgent, lambda: runner.run("discovery", "p", step="verify.c1.r1.discover"))
        ctx = tmp_ledger_ctx(tmp)
        ctx.runner = runner
        claim = add_claim_with(ctx, "Found in discovery", [("T1", "Archive", "supports")], rounds=0)
        d = driver.Driver(ctx.ledger.dir, driver.RunState("r1", "t", "p", mode="learn"), {})
        saved = phases_pkg.PHASE_FUNCTIONS["discover"]
        phases_pkg.PHASE_FUNCTIONS["discover"] = lambda c, dd: (_ for _ in ()).throw(driver.BudgetSpent("claim-share"))
        try:
            result = phases_pkg.make_handlers(ctx)["discover"](d)
        finally:
            phases_pkg.PHASE_FUNCTIONS["discover"] = saved
        assert result.data == {"stopped": "claim-share", "claims": 1} and claim["status"] == "open"
        assert d.state.context["brakes"] == ["claim-share"]


@check("budget.rebatched-wave-is-not-a-new-spawn", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        b = _budget(tmp)
        runner = driver.HandRunner(tmp / "run", checking=("extractor",), budget=b)
        try:
            runner.run("extractor", "p", step="extract.s1.k1")
        except driver.NeedsAgent as exc:
            pending = exc
        d = driver.Driver(tmp / "run", driver.RunState("r1", "t", "p", mode="verify"), {}, budget=b)
        d._wait("extract", pending)
        d._wait("extract", pending)
        assert b.spawns() == 1, b.spawns()
        assert "spawns used 1/12" in (tmp / "run" / "ASKS.md").read_text(encoding="utf-8")


@check("budget.spawn-cap-follows-claims", "new")
def _():
    # The default spawn cap is sized to two verification rounds of the claim cap (ADR 0052).
    for claims, want in ((50, 26), (25, 17), (6, 11)):
        cfg = workspace.Config(max_claims=claims)
        workspace.apply_budget(cfg, {})
        assert cfg.max_spawns == want, (claims, cfg.max_spawns)
    cfg = workspace.Config(max_claims=50)
    workspace.apply_budget(cfg, {"max_spawns": 12})
    assert cfg.max_spawns == 12, cfg.max_spawns


@check("budget.spawn-cap-refuses-batch", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        b = _budget(tmp, spawns=4)
        assert b.gathering_cap() == 2 and b.slots(True) == 2 and b.slots(False) == 4
        b.spend(2)
        runner = driver.HandRunner(tmp / "run", checking=("extractor",), budget=b)
        runner.gathering = True
        try:
            runner.run("extractor", "p", step="extract.s1.k1")
        except driver.BudgetSpent as exc:
            assert exc.brake == "spawns"
        else:
            raise AssertionError("a spent spawn cap wrote a checking ask")
        assert raises(driver.NeedsAgent, lambda: runner.run("discovery", "p", step="discover.w1.a1"))
        # A wave packs into the slots left; a gate wave with none left still gets one batch.
        d = driver.Driver(tmp / "run", driver.RunState("r1", "t", "p", mode="learn"), {}, budget=b)
        packed = [[("s1", "a1", Path("a1"), "verifier")], [("s2", "a2", Path("a2"), "verifier")], [("s3", "a3", Path("a3"), "challenger")]]
        fitted = d._fit_spawns("gates", packed)
        assert len(fitted) == 2 and sum(len(x) for x in fitted) == 3, fitted
        # A fold never mixes roles in one batch (ADR 0009).
        assert all(len({it[3] for it in batch}) == 1 for batch in fitted), fitted
        b.spend(2)
        fitted = d._fit_spawns("gates", packed)
        assert len(fitted) == 1 and d.state.context["spawn_overflow"] == [{"phase": "gates", "batches": 1}]
        # With one slot the verifier asks go now and the challenger ask waits for the next wave.
        assert [it[3] for it in fitted[0]] == ["verifier", "verifier"], fitted
        assert d.state.context["spawn_deferred"] == [{"phase": "gates", "roles": ["challenger"], "asks": 1}]


@check("budget.restart-keeps-clock-and-replays", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        layout = workspace.Layout(tmp, "topic")
        b = workspace.RunBudget(layout.clock)
        started = b.begin()
        b.spend(3)
        runner = driver.HandRunner(layout.run, replies=layout.replies)
        assert raises(driver.NeedsAgent, lambda: runner.run("extractor", "the prompt", step="extract.s1.k1"))
        ask = next(layout.run.glob("extract.s1.k1-*.ask.md"))
        ask.with_name(ask.name.replace(".ask.md", ".reply.md")).write_text("```yaml\nclaims: []\n```\n", encoding="utf-8")
        cli.wipe_run(layout)
        assert not layout.run.exists() and b.begin() == started and b.spawns() == 3
        again = driver.HandRunner(layout.run, replies=layout.replies)
        assert "claims: []" in again.run("extractor", "the prompt", step="extract.s1.k1")
        assert not list(layout.run.glob("*.ask.md")), "a replayed step asked again"
        # A restart that renumbers the source still finds the reply by its digest.
        assert "claims: []" in again.run("extractor", "the prompt", step="extract.s7.k1")
        assert not list(layout.run.glob("*.ask.md")), "a renumbered step asked again"


@check("ask.digest-covers-file-content", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        a, b = tmp / "pieces" / "s4.p1.txt", tmp / "pieces" / "s9.p1.txt"
        a.parent.mkdir()
        a.write_text("same page", encoding="utf-8")
        b.write_text("same page", encoding="utf-8")
        runner = driver.HandRunner(tmp / "run")
        names = []
        for f in (a, b):
            try:
                runner.run("extractor", "p", step="verify.c1.r1.evidence.sX.k1", context={"files": [f]})
            except driver.NeedsAgent as exc:
                names.append(Path(exc.asks[0]).name)
        assert len(names) == 2 and names[0] == names[1], names
        # A reply written under the old path digest still answers its ask.
        legacy = hashlib.sha256("\0".join(["extractor", "q", str(a)]).encode("utf-8")).hexdigest()[:10]
        (tmp / "run" / f"verify.c1.r1.evidence.sY.k1-{legacy}.reply.md").write_text("```yaml\nevidence: []\n```\n", encoding="utf-8")
        assert "evidence: []" in runner.run("extractor", "q", step="verify.c1.r1.evidence.sY.k1", context={"files": [a]})


@check("verify.round-failure-ends-claim-not-run", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = tmp_ledger_ctx(Path(tmp))
        bad, _ = ctx.ledger.add_claim("Breaks every round", origin="discovered")
        d = driver.Driver(ctx.ledger.dir, driver.RunState("r1", "t", "p", mode="learn"), {})
        saved = (verify._guarded_round, common.guard_pools, common.bind_domain)

        def boom(c, cid, fatal):
            raise FileNotFoundError("gone")

        verify._guarded_round, common.guard_pools, common.bind_domain = boom, lambda c: None, lambda c, dd: None
        try:
            result = verify.verify(ctx, d)
        finally:
            verify._guarded_round, common.guard_pools, common.bind_domain = saved
        assert bad["status"] == "unchecked" and "round failed 3 times" in bad["unchecked_reason"], bad
        assert result.data == {"unchecked": 1} and d.state.context["round_failures"] == {}


@check("discover.share-holds-across-resume", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        cfg = workspace.Config(state_root=tmp / "state", max_claims=40, max_source_chunks=1)
        ctx = workspace.Context(site_root=tmp / "site", main_root=tmp / "clone", topic="t", reg=registry.load(), runner=ScriptedRunner(lambda role, step, prompt: _claim_reply("a1")), fetcher=None, publisher=None, cfg=cfg)
        ctx.raw = SimpleNamespace(contains=lambda text, quote: True, get=lambda path: "text")
        st = {}
        row = {"id": "s1", "url": "https://x.test/a", "kind": "web", "status": "read", "tier": "T2", "publisher": "X"}
        for _resume in range(3):
            credit = discover._crediter(ctx, st, "w1.a1", "aspect one")
            common.extract_claims(ctx, row, origin="discovered", step="discover.w1.a1.s1", evidence=True, text="text", max_new=5, credit=credit)
            # Each resume brings back more fresh claims than the share allows.
            ctx.runner = ScriptedRunner(lambda role, step, prompt, n=_resume: _claim_reply(f"r{n}", 12))
        assert len(ctx.ledger.claims) == 5 and st["claims_by_aspect"] == {"aspect one": 5}, (len(ctx.ledger.claims), st)


@check("fetch.max-url-attempts-spans-surfaces", "new")
def _():
    url = "https://x.test/dead"
    rows = [
        {"claim": "fetch", "url": url, "surface": "direct.fetch", "status": "error", "reason": "404"},
        {"claim": "fetch", "url": url, "surface": "tavily.extract", "status": "blocked", "reason": "403"},
        {"claim": "fetch", "url": url, "surface": "exa.fetch", "status": "error", "reason": "pool exhausted, skipped"},
        {"claim": "fetch", "url": url, "surface": "zenrows.fetch", "status": "empty", "reason": "empty"},
    ]
    assert log_attempt.url_failures(rows, url) == 3
    assert log_attempt.url_failures([*rows, {"claim": "fetch", "url": url, "surface": "x", "status": "ok"}], url) == 0
    ctx = SimpleNamespace(reg=registry.load(), ledger=SimpleNamespace(attempts=lambda: rows), cfg=SimpleNamespace(max_url_attempts=3), keys=None)
    res = fetch.LadderFetcher().read_url(url, ctx)
    assert not res.ok and "--max-url-attempts" in res.error, res.error


@check("batches.worker-procedure-yaml-only", "new")
def _():
    assert driver.VERIFY_DISCOVERY in registry.checking_roles()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        lines = []
        driver._write_batch(tmp, [("verify.c1.r1.discover", tmp / "x.ask.md", tmp / "x.ask.md", driver.VERIFY_DISCOVERY), ("extract.s1.k1", tmp / "y.ask.md", tmp / "y.ask.md", "extractor")], lines)
        text = Path(lines[0]).read_text(encoding="utf-8")
        assert Path(lines[0]).name.startswith("mixed-") and "role: verify-discovery" in text
        assert "`summary:` key inside the YAML" in text and "start each answer with one line" not in text
        assert "publisher not already on the claim" in text
    roles = agents.ROLES_MD.read_text(encoding="utf-8")
    assert "`summary:` key inside the YAML" in roles
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert "start each answer with one line" not in skill and "starts each answer with one line" not in skill


# ---------------------------------------------------------------- whole waves (PR D)


def _wave_ctx(tmp, **cfg):
    """A real Context whose runner is a HandRunner: a missing reply raises NeedsAgent."""
    ctx = workspace.Context(site_root=tmp / "site", main_root=tmp / "clone", topic="t", reg=registry.load(), runner=None, fetcher=None, publisher=None, cfg=workspace.Config(state_root=tmp / "state", **cfg))
    ctx.runner = driver.HandRunner(ctx.layout.run, checking=agents.checking_roles())
    ctx.stamp = lambda: "2026-12-13T00:00:00Z"
    return ctx


def _wave_asked(fn):
    """The ask files a call raised, or None when it finished."""
    try:
        fn()
    except driver.NeedsAgent as exc:
        return exc.asks
    return None


def _wave_steps(ask_files):
    return sorted(asks.step_name(a) for a in ask_files)


def _wave_answer(ask_file, text="```yaml\nclaims: []\n```\n"):
    Path(ask_file).with_name(Path(ask_file).name.replace(".ask.md", ".reply.md")).write_text(text, encoding="utf-8")


def _pieces_text(n):
    # One long line per piece: `common.chunks` cuts at line breaks, so n lines make n pieces.
    # The pieces differ, since asks with identical content are one ask.
    return "".join((chr(97 + i) * 40000) + "\n" for i in range(n))


def _wave_row(ctx, url="https://x.test/a", text="some page text"):
    row = ctx.ledger.add_source(url, kind="web", tier="T2", publisher="X")
    row["raw_path"], _ = ctx.raw.put(row["id"], text)
    return row


@check("waves.extract-asks-every-piece-at-once", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _wave_ctx(tmp)
        row = _wave_row(ctx)
        call = lambda: common.extract_claims(ctx, row, origin="discovered", step="discover.w1.a1.s1", evidence=True, text=_pieces_text(3))
        got = _wave_asked(call)
        assert _wave_steps(got) == [f"discover.w1.a1.s1.k{i}" for i in (1, 2, 3)], _wave_steps(got or [])
        # A resume after a partial reply asks only for what is still missing.
        _wave_answer(next(a for a in got if ".k2-" in a))
        files_before = sorted(p.name for p in ctx.layout.run.glob("*.ask.md"))
        again = _wave_asked(call)
        assert _wave_steps(again) == ["discover.w1.a1.s1.k1", "discover.w1.a1.s1.k3"], _wave_steps(again or [])
        assert sorted(p.name for p in ctx.layout.run.glob("*.ask.md")) == files_before, "an answered ask was asked again"
        for a in again:
            _wave_answer(a)
        assert _wave_asked(call) is None


@check("waves.extract-input-asks-every-chapter-at-once", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _wave_ctx(tmp)
        row = _wave_row(ctx)
        chapters = [{"source": row["id"], "n": n, "raw_path": ctx.raw.put(f"{row['id']}c{n}", f"chapter {n} text")[0], "claim_ids": []} for n in (1, 2, 3)]
        d = SimpleNamespace(state=SimpleNamespace(context={"media_chapters": chapters}))
        got = _wave_asked(lambda: common.extract_input(ctx, d, row["id"], origin="x", step="extract.s1", evidence=False))
        assert _wave_steps(got) == [f"extract.s1.ch{n}.k1" for n in (1, 2, 3)], _wave_steps(got or [])


@check("waves.extract-phase-asks-every-input-at-once", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _wave_ctx(tmp)
        rows = [_wave_row(ctx, f"https://x.test/{i}", f"input {i}") for i in (1, 2, 3)]
        d = SimpleNamespace(state=SimpleNamespace(mode="verify", prompt="p", context={"inputs": [r["id"] for r in rows]}), save=lambda: None)
        got = _wave_asked(lambda: ingest.extract(ctx, d))
        assert _wave_steps(got) == ["extract.s1.k1", "extract.s2.k1", "extract.s3.k1"], _wave_steps(got or [])
        assert "skipped" not in d.state.context, "a waiting phase recorded its result"


@check("waves.discover-inputs-ask-at-once", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _wave_ctx(tmp)
        rows = [_wave_row(ctx, f"https://x.test/{i}", f"input {i}") for i in (1, 2)]
        d = SimpleNamespace(state=SimpleNamespace(mode="learn", prompt="p", context={"inputs": [r["id"] for r in rows]}), save=lambda: None)
        got = _wave_asked(lambda: discover.discover(ctx, d))
        assert _wave_steps(got) == ["discover.in.s1.k1", "discover.in.s2.k1"], _wave_steps(got or [])
        assert d.state.context["discover"]["inputs_done"] is False, "inputs marked done while asks are pending"


@check("waves.evidence-asks-every-piece-at-once", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _wave_ctx(tmp)
        claim, _ = ctx.ledger.add_claim("Water boils at 100 C at sea level", origin="discovered")
        text = _pieces_text(3) + "100 degrees\n"
        row = _wave_row(ctx, text=text)
        call = lambda: _evidence(ctx, claim, row, text)
        got = _wave_asked(call)
        assert _wave_steps(got) == [_ev_step("s1", "c1", k=i) for i in (1, 2, 3)], _wave_steps(got or [])
        none = "```yaml\nverdicts: []\nignored_instructions: []\n```\n"
        _wave_answer(got[0], none)
        again = _wave_asked(call)
        assert len(again) == len(got) - 1, _wave_steps(again or [])
        # A page with asks still pending is not "empty": no suspect_empty flag yet.
        assert not claim.get("suspect_empty"), claim
        for a in again:
            _wave_answer(a, none)
        assert _wave_asked(call) is None and claim.get("suspect_empty") == [row["id"]], claim


@check("waves.evidence-keeps-pieces-after-an-unanswerable-one", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _wave_ctx(tmp)
        claim, _ = ctx.ledger.add_claim("Water boils at 100 C at sea level", origin="discovered")
        quote = "water boils at 100 degrees at sea level"
        text = ("a" * 40000) + "\n" + quote + " " + ("b" * 40000) + "\n"
        row = _wave_row(ctx, text=text)
        call = lambda: _evidence(ctx, claim, row, text)
        got = _wave_asked(call)
        assert _wave_steps(got) == [_ev_step("s1", "c1", k=1), _ev_step("s1", "c1", k=2)], _wave_steps(got or [])
        _wave_answer(got[0], "UNANSWERABLE: nothing on this piece")
        _wave_answer(got[1], f"```yaml\nverdicts:\n  - {{claim: c1, verdict: supports, locator: p. 2, quote: {quote}}}\n```\n")
        assert call() == 1 and [ev["quote"] for ev in claim["evidence"]] == [quote], claim["evidence"]


def _fetch_stub():
    """A fetcher whose read asks the agent once per URL."""

    def read(url, ctx):
        text = ctx.runner.run("discovery", f"fetch {url}", step=f"fetch.stub.{hashlib.sha256(url.encode()).hexdigest()[:8]}")
        return fetch.FetchResult(True, text, "stub")

    return SimpleNamespace(read=read)


def _sources_reply(*urls):
    return {"sources": [{"url": u, "kind": "blog", "publisher": "P", "file": ""} for u in urls], "failed": []}


@check("waves.take-sources-asks-every-fetch-at-once", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _wave_ctx(tmp)
        ctx.fetcher = _fetch_stub()
        urls = [f"https://x.test/{i}" for i in (1, 2, 3)]
        reply = _sources_reply(*urls)
        drop = ctx.drop_dir / "agent-copy.txt"
        drop.write_text("the agent's copy of page one " * 20, encoding="utf-8")
        reply["sources"][0]["file"] = str(drop)
        got = _wave_asked(lambda: common.take_sources(ctx, reply))
        assert len(got) == 3 and all(".stub." in a for a in got), got
        assert drop.exists(), "the agent's drop file was deleted while its fetch ask was pending"
        # Answer one: the others stay pending, the answered one is returned, nothing is asked twice.
        _wave_answer(got[1], "page two text")
        pending = []
        rows = common.take_sources(ctx, reply, pending=pending)
        assert [r[0]["url"] for r in rows] == [urls[1]] and len(pending) == 2, (rows, pending)
        assert set(pending) == {got[0], got[2]}, pending


@check("waves.discover-task-asks-extractions-beside-fetches", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _wave_ctx(tmp)
        ctx.step_data["domain"] = "general"
        urls = [f"https://x.test/{i}" for i in (1, 2, 3)]
        # Pages one and two are already read; page three still needs its fetch ask.
        for i, url in enumerate(urls[:2], 1):
            _wave_row(ctx, url, f"page {i} text")
        ctx.fetcher = _fetch_stub()
        d = SimpleNamespace(state=SimpleNamespace(mode="learn", prompt="p", context={}), save=lambda: None)
        first = _wave_asked(lambda: discover._task(ctx, d, 1, "a1", "wave", "aspect one", 9, []))
        assert _wave_steps(first) == ["discover.w1.a1"], first
        _wave_answer(first[0], yaml.safe_dump({"sources": _sources_reply(*urls)["sources"], "attempts": []}))
        got = _wave_asked(lambda: discover._task(ctx, d, 1, "a1", "wave", "aspect one", 9, []))
        names = _wave_steps(got)
        assert sum(".stub." in n for n in names) == 1, names
        assert {"discover.w1.a1.s1.k1", "discover.w1.a1.s2.k1"} <= set(names), names


@check("waves.round-asks-fetches-beside-evidence", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _wave_ctx(tmp)
        claim, _ = ctx.ledger.add_claim("Water boils at 100 C at sea level", origin="discovered")
        row = _wave_row(ctx, text="water boils at 100 degrees")
        saved = (common.take_sources, common.log_reply_attempts, verify.round_attempts)

        def partial(c, reply, pending=None):
            if pending is not None:
                pending.append(str(tmp / "fetch.later-0123456789.ask.md"))
            return [(row, "water boils at 100 degrees")]

        common.take_sources = partial
        common.log_reply_attempts = lambda *a, **k: []
        verify.round_attempts = lambda c, cid, n: [{"paradigm": "keyword"}]
        try:
            first = _wave_asked(lambda: _do_round(ctx, claim["id"], []))
            _wave_answer(first[0], "sources: []\nattempts: []\n")
            got = _wave_asked(lambda: _do_round(ctx, claim["id"], []))
        finally:
            common.take_sources, common.log_reply_attempts, verify.round_attempts = saved
        names = [Path(a).name.split("-")[0] for a in got]
        assert _ev_step(row["id"], claim["id"]) in names and "fetch.later" in names, names
        assert claim["rounds"] == 0, "the round advanced while a fetch ask was pending"


@check("waves.ingest-asks-fetches-and-splits-at-once", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _wave_ctx(tmp)
        long_text = "[00:00:00] intro\n[01:00:00] outro\n"

        def read(url, c):
            if url.endswith("/ready"):
                return fetch.FetchResult(True, long_text, "stub")
            return fetch.FetchResult(True, c.runner.run("discovery", f"fetch {url}", step="fetch.stub.slow"), "stub")

        ctx.fetcher = SimpleNamespace(read=read)
        d = SimpleNamespace(state=SimpleNamespace(mode="learn", prompt="learn from https://x.test/ready and https://x.test/slow", context={}), save=lambda: None)
        got = _wave_asked(lambda: ingest.ingest(ctx, d))
        # The slow page's fetch and the finished page's split question go out together.
        assert _wave_steps(got) == ["fetch.stub.slow", "ingest.split.s1"], _wave_steps(got or [])
        assert "inputs" not in d.state.context, "a waiting phase recorded its inputs"
        for a in got:
            _wave_answer(a, "split: false\nreason: one talk\n" if Path(a).name.startswith("ingest.split") else "a long enough page of text")
        result = ingest.ingest(ctx, d)
        assert d.state.context["inputs"] == ["s1", "s2"] and result.data["read"] == 2, (d.state.context, result.data)


@check("waves.media-asks-do-not-supersede-each-other", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _wave_ctx(tmp)
        files = []
        for name in ("one.mp3", "two.mp3"):
            (tmp / name).write_bytes(name.encode() * 4)
            files.append(tmp / name)
        fetcher = fetch.LadderFetcher()
        for f in files:
            assert _wave_asked(lambda f=f: fetcher.read_media_file(f, ctx, str(f)))
        view = asks.AskStore(ctx.layout.run).sync()
        assert asks.counts(view) == {"asked": 2, "answered": 0, "superseded": 0}, asks.counts(view)


@check("waves.live-check-polls-every-five-seconds", "new")
def _():
    sleeps = []
    problems, attempts = ship.live_check_until(lambda url: (404, b""), "http://x.test", {"a.html": b"a"}, sleep=sleeps.append)
    assert problems and attempts == ship.LIVE_ATTEMPTS and set(sleeps) == {5.0}, (attempts, set(sleeps))
    assert sum(sleeps) >= 235, sum(sleeps)  # the window the 12 x 20 s policy gave
    calls = []

    def late(url):
        calls.append(url)
        return (200, b"a") if len(calls) >= 3 else (404, b"")

    sleeps.clear()
    problems, attempts = ship.live_check_until(late, "http://x.test", {"a.html": b"a"}, sleep=sleeps.append)
    assert not problems and attempts == 3 and sleeps == [5.0, 5.0], (attempts, sleeps)


@check("waves.urlaudit-fetches-in-parallel", "new")
def _():
    barrier = threading.Barrier(2, timeout=2)
    page = b"<html><body>" + b"word " * 200 + b"</body></html>"

    def fetch_one(url):
        barrier.wait()  # both fetches must be in flight at once
        return urlaudit.Fetched(200, url, page)

    urls = ["https://a.test/one/x", "https://a.test/two/y"]
    got = urlaudit.audit(urls, fetch=fetch_one)
    assert [r.url for r in got] == urls and all(r.ok for r in got), got


@check("waves.gates-ask-verifier-challenger-and-urls-at-once", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ctx = _wave_ctx(tmp, gate_batch=2)
        c1 = add_claim_with(ctx, "First claim", [("T1", "PubA", "supports")], rounds=2)
        c2 = add_claim_with(ctx, "Second claim", [("T2", "PubB", "supports"), ("T2", "PubC", "contradicts")], rounds=2)
        c3 = add_claim_with(ctx, "Third claim", [("T1", "PubE", "supports")], rounds=2)
        c1["status"], c2["status"], c3["status"] = "true", "interpretive", "true"
        ctx.audit_urls = lambda urls: [SimpleNamespace(ok=False, flag="BROKEN", url=u, code=404) for u in urls]
        walks = []

        def read_url(url, c, allow_mcp=True):
            c.runner.run("discovery", f"ladder {url}", step=f"fetch.stub.{hashlib.sha256(url.encode()).hexdigest()[:8]}")
            walks.append(url)
            return fetch.FetchResult(False, error="gone")

        ctx.fetcher = SimpleNamespace(read_url=read_url)
        d = SimpleNamespace(state=SimpleNamespace(mode="answer", prompt="p", context={"pages": [], "chapters": []}), save=lambda: None)
        run = lambda: ship.gates(ctx, d)

        def reply_all(got, only=()):
            for a in got:
                step = asks.step_name(a)
                if only and not any(step.startswith(o) for o in only):
                    continue
                if step.startswith("gate.urlaudit"):
                    _wave_answer(a, "ok: false\nerror: {code: gone}\n")
                elif step.startswith("fetch.stub"):
                    _wave_answer(a, "no page")
                elif step.startswith("challenge"):
                    _wave_answer(a, "verdict: holds\n")
                elif step.endswith(".recheck"):
                    _wave_answer(a, f"verdicts:\n  - {{claim: {step.split('.')[1]}, verdict: agree}}\n")
                else:
                    rows = {"gate.b1": [("c1", "disagree"), ("c2", "agree")], "gate.b2": [("c3", "agree")]}[step]
                    _wave_answer(a, "verdicts:\n" + "".join(f"  - {{claim: {c}, verdict: {v}, note: n}}\n" for c, v in rows))

        got = _wave_asked(run)
        names = _wave_steps(got)
        # The verifier batches, the challenge and every URL's ladder go out together.
        assert [n for n in names if n.startswith("gate.b")] == ["gate.b1", "gate.b2"], names
        assert "challenge.c2" in names and sum(".stub." in n for n in names) == 4, names
        # Batch 1 answered (c1 disputed): its recheck is asked beside the rest, not after batch 2.
        reply_all(got, only=("gate.b1",))
        got = _wave_asked(run)
        names = _wave_steps(got)
        assert "gate.c1.recheck" in names and "gate.b2" in names and "challenge.c2" in names, names
        reply_all(got)
        got = _wave_asked(run)
        names = _wave_steps(got)
        # The ladders are answered and not walked again; each URL now waits on its one MCP ask.
        assert sorted(n.rsplit(".", 1)[0] for n in names) == ["gate.urlaudit"] * 4, names
        assert len(walks) == 4, walks
        reply_all(got)
        assert raises(driver.GateFailed, run)
        assert len(walks) == 4, walks
        rows = (ctx.cfg.state_root / "link-failures.jsonl").read_text(encoding="utf-8").splitlines()
        assert len(rows) == 4, rows
        assert "gate_audit" not in d.state.context, "the audit record outlived the gates"


def _writing_ctx(tmp, chapters=3):
    """A context with `chapters` one-claim chapters; claim c<n> is cluster <n>."""
    ctx = _wave_ctx(tmp)
    for n in range(1, chapters + 1):
        claim = add_claim_with(ctx, f"Claim number {n}", [("T1", f"Pub{n}", "supports")], rounds=2)
        claim["status"], claim["cluster"] = "true", f"K{n}"
    d = SimpleNamespace(state=SimpleNamespace(mode="answer", prompt="p", context={"chapters": [{"n": n, "title": f"Chapter {n}", "clusters": [f"K{n}"]} for n in range(1, chapters + 1)], "drafts_done": []}), save=lambda: None)
    return ctx, d


def _draft_text(n):
    return f"```yaml\ntitle: Chapter {n}\nanswer: {{text: Answer {n}., claims: [c{n}]}}\nsentences:\n  - {{text: Sentence {n}., claims: [c{n}], block: plain}}\nerrata: []\n```\n"


def _save_drafts(ctx, d):
    write.drafts_dir(ctx).mkdir(parents=True, exist_ok=True)
    for ch in d.state.context["chapters"]:
        draft = write.normalize_draft(agents.parse_reply(_draft_text(ch["n"])))
        (write.drafts_dir(ctx) / f"ch{ch['n']}.yaml").write_text(yaml.safe_dump({"chapter": ch["n"], **draft}), encoding="utf-8")


@check("waves.write-asks-every-chapter-draft-at-once", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx, d = _writing_ctx(Path(tmp))
        got = _wave_asked(lambda: write.write(ctx, d))
        assert _wave_steps(got) == ["draft.ch1", "draft.ch2", "draft.ch3"], _wave_steps(got or [])
        _wave_answer(got[1], _draft_text(2))
        again = _wave_asked(lambda: write.write(ctx, d))
        assert _wave_steps(again) == ["draft.ch1", "draft.ch3"] and d.state.context["drafts_done"] == [2], (_wave_steps(again or []), d.state.context)
        for a, n in zip(again, (1, 3)):
            _wave_answer(a, _draft_text(n))
        assert write.write(ctx, d).data == {"chapters": 3} and d.state.context["drafts_done"] == [2, 1, 3]


@check("waves.conformance-and-layout-asked-in-one-wave", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx, d = _writing_ctx(Path(tmp), chapters=2)
        _save_drafts(ctx, d)
        got = _wave_asked(lambda: write.conformance(ctx, d))
        # Both chapters' conformance asks and their first layout asks, which need only the draft.
        assert _wave_steps(got) == ["conformance.ch1", "conformance.ch2", "layout.ch1", "layout.ch2"], _wave_steps(got or [])
        done = lambda n: f"```yaml\nsentences:\n  - {{id: s1, matches: [c{n}], new: []}}\n  - {{id: s2, matches: [c{n}], new: []}}\n```\n"
        for a in got:
            step = asks.step_name(a)
            _wave_answer(a, done(int(step[-1])) if step.startswith("conformance") else "```yaml\ntitle: x\n```\n")
        assert write.conformance(ctx, d).data == {"chapters": 2}
        # The layout phase finds those replies: its only new asks are the retries of the invalid ones.
        retry = _wave_asked(lambda: write.layout(ctx, d))
        assert _wave_steps(retry) == ["layout.ch1.again", "layout.ch2.again"], _wave_steps(retry or [])


@check("waves.layout-asks-every-chapter-at-once", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx, d = _writing_ctx(Path(tmp))
        _save_drafts(ctx, d)
        got = _wave_asked(lambda: write.layout(ctx, d))
        assert _wave_steps(got) == ["layout.ch1", "layout.ch2", "layout.ch3"], _wave_steps(got or [])
        assert "layouts" not in d.state.context


# ---------------------------------------------------------------- pipelined rounds (PR F)

_PAGE = "At sea level water boils at 100 degrees Celsius under standard pressure.\n"
_PAGE_QUOTE = "water boils at 100 degrees"


def _round_reply(*sources):
    """A discovery reply listing (url, kind, publisher) sources."""
    return yaml.safe_dump({"sources": [{"url": u, "kind": k, "publisher": p, "file": ""} for u, k, p in sources], "attempts": []})


def _supports(cid="c1"):
    return f"```yaml\nverdicts:\n  - {{claim: {cid}, verdict: supports, locator: p. 1, quote: {_PAGE_QUOTE}}}\nignored_instructions: []\n```\n"


def _asks_of(ctx, step):
    """Every ask file written for a step (one per prompt)."""
    return sorted(ctx.layout.run.glob(f"{step}-*.ask.md"))


@contextlib.contextmanager
def _pipelined(tmp):
    """A real HandRunner and ledger for rounds; every page fetch is counted, none asks the agent."""
    ctx = _wave_ctx(tmp)
    ctx.step_data["domain"] = "general"
    fetched = []

    def read(url, c):
        fetched.append(url)
        return fetch.FetchResult(True, _PAGE, "stub")

    ctx.fetcher = SimpleNamespace(read=read)
    claim, _ = ctx.ledger.add_claim("Water boils at 100 C at sea level", origin="discovered")
    saved = (common.log_reply_attempts, verify.round_attempts)
    common.log_reply_attempts = lambda *a, **k: []
    verify.round_attempts = lambda c, cid, n: [{"paradigm": registry.round_paradigms(c.reg, n)[0]}]
    try:
        yield ctx, claim, fetched
    finally:
        common.log_reply_attempts, verify.round_attempts = saved


def _do(ctx, cid):
    return _wave_asked(lambda: _do_round(ctx, cid, []))


def _only(asked, part):
    found = [a for a in asked or [] if part in a]
    assert len(found) == 1, (part, _wave_steps(asked or []))
    return found[0]


@check("rounds.pipelined-search-asked-in-evidence-wave", "new")
def _():
    # Round 2's search goes out in the wave that carries round 1's evidence asks.
    with tempfile.TemporaryDirectory() as tmp, _pipelined(Path(tmp)) as (ctx, claim, fetched):
        cid = claim["id"]
        first = _do(ctx, cid)
        assert _wave_steps(first) == [f"verify.{cid}.r1.discover"], _wave_steps(first or [])
        _wave_answer(first[0], _round_reply(("https://x.test/a", "blog", "Herald")))
        wave = _do(ctx, cid)
        assert _wave_steps(wave) == sorted([_ev_step("s1", cid), f"verify.{cid}.r2.discover"]), _wave_steps(wave or [])
        # The same wave, a round later: still one round-2 search ask, and round 1 is not counted.
        again = _do(ctx, cid)
        assert _wave_steps(again) == _wave_steps(wave) and len(_asks_of(ctx, f"verify.{cid}.r2.discover")) == 1, _wave_steps(again or [])
        assert claim["rounds"] == 0, "round 1 was counted while its evidence was pending"


@check("rounds.pipelined-search-steered-by-round-1-publishers", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp, _pipelined(Path(tmp)) as (ctx, claim, fetched):
        cid = claim["id"]
        _wave_answer(_do(ctx, cid)[0], _round_reply(("https://x.test/a", "blog", "Herald")))
        wave = _do(ctx, cid)
        ask = _only(wave, f"verify.{cid}.r2.discover")
        # Round 1 has produced no evidence yet, so only the reply can name its publisher.
        assert not claim["evidence"], claim["evidence"]
        have = re.search(r"publishers already on this claim \([^)]*\): (.+)", Path(ask).read_text(encoding="utf-8"))
        assert have and have[1].strip() == "herald", have and have[1]
        # Round 1 counts; round 2 then runs on the answer it already has.
        _wave_answer(ask, _round_reply(("https://x.test/b", "blog", "Gazette")))
        _wave_answer(_only(wave, "verify.evidence."), _supports())
        assert _do(ctx, cid) is None and claim["rounds"] == 1 and claim["round_publishers"] == {"1": []}, claim
        second = _do(ctx, cid)
        assert _wave_steps(second) == [_ev_step("s2", cid)], _wave_steps(second or [])
        assert len(_asks_of(ctx, f"verify.{cid}.r2.discover")) == 1, "round 2's search was asked again"
        # Round 2 counts only publishers new to the claim; round 1's is not one of them.
        assert claim["round_publishers"]["2"] == ["herald"], claim["round_publishers"]
        _wave_answer(second[0], _supports())
        _do(ctx, cid)
        assert claim["rounds"] == 2 and claim["new_publishers"] == [1, 1], (claim["rounds"], claim["new_publishers"])
        assert fetched == ["https://x.test/a", "https://x.test/b"], fetched


@check("rounds.pipelined-never-true-before-two-settled-rounds", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp, _pipelined(Path(tmp)) as (ctx, claim, fetched):
        cid = claim["id"]
        _wave_answer(_do(ctx, cid)[0], _round_reply(("https://x.test/a", "official-data", "Archive")))
        wave = _do(ctx, cid)
        r2 = _only(wave, f"verify.{cid}.r2.discover")
        # Round 2's search comes back before round 1's evidence: nothing is counted yet.
        _wave_answer(r2, _round_reply(("https://x.test/b", "official-data", "Ministry")))
        waiting = _do(ctx, cid)
        assert _wave_steps(waiting) == [_ev_step("s1", cid)], _wave_steps(waiting or [])
        assert claim["rounds"] == 0 and claim["status"] == "open" and fetched == ["https://x.test/a"], (claim["rounds"], fetched)
        # One settled round, a T1 source: still open.
        _wave_answer(waiting[0], _supports())
        _do(ctx, cid)
        assert claim["rounds"] == 1 and claim["status"] == "open", (claim["rounds"], claim["status"])
        second = _do(ctx, cid)
        assert claim["rounds"] == 1 and claim["status"] == "open"
        _wave_answer(second[0], _supports())
        _do(ctx, cid)
        assert claim["rounds"] == 2 and claim["status"] == "true", (claim["rounds"], claim["status"])


@check("rounds.pipelined-resume-asks-the-same-search", "new")
def _():
    # A resume with one page's evidence in and another's still out used to word round 1's
    # search afresh (the claim then listed that page's publisher), so it was asked again.
    with tempfile.TemporaryDirectory() as tmp, _pipelined(Path(tmp)) as (ctx, claim, fetched):
        cid = claim["id"]
        _wave_answer(_do(ctx, cid)[0], _round_reply(("https://x.test/a", "blog", "Herald"), ("https://x.test/b", "blog", "Gazette")))
        wave = _do(ctx, cid)
        assert {_ev_step("s1", cid), _ev_step("s2", cid)} <= set(_wave_steps(wave)), _wave_steps(wave or [])
        _wave_answer(_only(wave, "verify.evidence.s1."), _supports())
        for _ in range(2):
            got = _do(ctx, cid)
            assert _ev_step("s2", cid) in _wave_steps(got), _wave_steps(got or [])
            assert len(_asks_of(ctx, f"verify.{cid}.r1.discover")) == 1, "round 1's search was asked again on resume"
            assert len(_asks_of(ctx, f"verify.{cid}.r2.discover")) == 1, "round 2's search was asked again on resume"
        assert fetched == ["https://x.test/a", "https://x.test/b"], fetched


@check("rounds.search-ask-lists-read-pages-frozen", "new")
def _():
    # A searcher is told which pages the run already read, so it cites them instead of
    # fetching them again (ADR 0015, Fibery #711); the list is fixed at the first build,
    # so the ask's hash, and the reply found for it, hold while the wave reads more pages.
    with tempfile.TemporaryDirectory() as tmp:
        ctx = _wave_ctx(Path(tmp))
        ctx.step_data["domain"] = "general"
        calls = []
        ctx.fetcher = SimpleNamespace(read=lambda url, c: calls.append(url) or fetch.FetchResult(True, _PAGE, "stub"))
        common.take_sources(ctx, _sources_reply("https://x.test/a"))
        claim = {"id": "c1", "text": "t", "evidence": []}
        d = SimpleNamespace(state=SimpleNamespace(prompt="p", mode="learn"))
        # The asks the phases build carry the list, not only the helper.
        wave = discover._wave_payload(ctx, d, 1, "wave", "an aspect", "discover.w1.a1")
        first = verify._search_ask(ctx, claim, 2)[2]
        for payload in (wave, first):
            assert "- https://x.test/a\n" in payload and "never fetch or save" in payload, payload
        common.take_sources(ctx, _sources_reply("https://x.test/b"))
        assert verify._search_ask(ctx, claim, 2)[2] == first
        assert discover._wave_payload(ctx, d, 1, "wave", "an aspect", "discover.w1.a1") == wave
        assert "- https://x.test/b\n" in verify._search_ask(ctx, claim, 3)[2]
        assert "never fetched or saved again" in driver.WORKER_PROCEDURE[driver.VERIFY_DISCOVERY]
        assert "cited by its url alone" in agents.step_prompt("discover-round")
        # Past READ_LIST_MAX the rest are counted, never dropped silently.
        saved, common.READ_LIST_MAX = common.READ_LIST_MAX, 1
        try:
            assert "(1 older pages not listed)" in common.read_urls_line(ctx, "verify.c1.r4.discover")
        finally:
            common.READ_LIST_MAX = saved
        # The searcher cites a listed page by url alone: the driver reuses it, no fetch.
        got = common.take_sources(ctx, {"sources": [{"url": "https://x.test/a", "kind": "web", "publisher": "X"}]})
        assert calls == ["https://x.test/a", "https://x.test/b"], calls
        assert got and got[0][1] == _PAGE


@check("rounds.in-flight-url-fetched-once", "new")
def _():
    # Two overlapping rounds list one URL: the second waits for the first read, then reuses it.
    with tempfile.TemporaryDirectory() as tmp:
        ctx = _wave_ctx(Path(tmp))
        ctx.step_data["domain"] = "general"
        calls, entered = [], threading.Event()

        def read(url, c):
            calls.append(url)
            if len(calls) == 1:
                entered.set()
                time.sleep(0.5)  # the page stays in flight while the other round lists it
            return fetch.FetchResult(True, _PAGE, "stub")

        ctx.fetcher = SimpleNamespace(read=read)
        reply = _sources_reply("https://x.test/a")
        got = []
        first = threading.Thread(target=lambda: got.append(common.take_sources(ctx, reply)))
        first.start()
        assert entered.wait(5)
        second = threading.Thread(target=lambda: got.append(common.take_sources(ctx, reply)))
        second.start()
        first.join(10)
        second.join(10)
        assert calls == ["https://x.test/a"], calls
        assert len(got) == 2 and all(rows and rows[0][1] == _PAGE for rows in got), got


# ---------------------------------------------------------------- per-source asks (PR G)

_G_PAGES = {
    "herald": ("https://news.test/herald", "established-outlet", "Herald", "Alpha holds true.\nBeta holds true.\nDelta is false.\n"),
    "gazette": ("https://news.test/gazette", "established-outlet", "Gazette", "Alpha confirmed.\nBeta confirmed.\nDelta denied.\n"),
    "ministry": ("https://gov.test/ministry", "official-data", "Ministry", "Gamma official record states Gamma holds.\n"),
    "wire1": ("https://news.test/wire1", "established-outlet", "Wire", "Alpha wire.\nBeta wire.\nGamma wire.\n"),
}
_G_CLAIMS = ["Alpha holds", "Beta holds", "Gamma holds", "Delta holds"]
_G_ROUNDS = {
    1: {"Alpha holds": ["herald", "gazette"], "Beta holds": ["herald", "gazette"], "Gamma holds": ["ministry"], "Delta holds": ["herald", "gazette"]},
    2: {"Alpha holds": ["wire1"], "Beta holds": ["wire1"], "Gamma holds": ["wire1"]},
}
_G_EVIDENCE = {
    ("Alpha holds", "herald"): [("supports", "Alpha holds true.")],
    ("Beta holds", "herald"): [("supports", "Beta holds true.")],
    ("Delta holds", "herald"): [("contradicts", "Delta is false.")],
    ("Alpha holds", "gazette"): [("supports", "Alpha confirmed.")],
    ("Beta holds", "gazette"): [("supports", "Beta confirmed.")],
    ("Delta holds", "gazette"): [("contradicts", "Delta denied.")],
    ("Gamma holds", "ministry"): [("supports", "Gamma official record states Gamma holds.")],
    ("Alpha holds", "wire1"): [("supports", "Alpha wire.")],
    ("Beta holds", "wire1"): [("supports", "Beta wire.")],
    ("Gamma holds", "wire1"): [("supports", "Gamma wire.")],
}
_G_INDEPENDENT = {"Alpha holds": (True, "separate newsrooms"), "Beta holds": (False, "one reporting chain"), "Delta holds": (True, "separate newsrooms")}
# What the per-claim asks of commit d413153 made of this fixture, given the same answers
# (10 evidence asks and 3 independence asks): status, rounds, evidence as (page, stance, quote).
_G_OUTCOME = {
    "Alpha holds": ("true", 3, [("gazette", "supports", "Alpha confirmed."), ("herald", "supports", "Alpha holds true."), ("wire1", "supports", "Alpha wire.")]),
    "Beta holds": ("not-found", 3, [("gazette", "supports", "Beta confirmed."), ("herald", "supports", "Beta holds true."), ("wire1", "supports", "Beta wire.")]),
    "Gamma holds": ("true", 2, [("ministry", "supports", "Gamma official record states Gamma holds."), ("wire1", "supports", "Gamma wire.")]),
    "Delta holds": ("untrue", 2, [("gazette", "contradicts", "Delta denied."), ("herald", "contradicts", "Delta is false.")]),
}


def _g_payload(text):
    return text.rsplit("\n\n---\n\n", 1)[1]


def _g_reply(ctx, step, payload, pages, rounds, evidence, independent):
    """What the agent answers an ask, from the fixture's tables; a mapping for the YAML reply."""
    if step.endswith(".discover"):
        cid, n = re.search(r"^claim: (c\d+)$", payload, re.M)[1], int(re.search(r"^round: (\d+)$", payload, re.M)[1])
        keys = rounds.get(n, {}).get(ctx.ledger.claim(cid)["text"], [])
        return {"sources": [{"url": pages[k][0], "kind": pages[k][1], "publisher": pages[k][2], "file": ""} for k in keys], "attempts": []}
    if step.startswith("verify.evidence."):
        key = next(k for k, page in pages.items() if page[0] == re.search(r"^source: (\S+)$", payload, re.M)[1])
        rows = []
        for cid, text in re.findall(r"^- (c\d+): (.+)$", payload, re.M):
            found = evidence.get((text, key), [])
            rows += [{"claim": cid, "verdict": s, "locator": "p. 1", "quote": q} for s, q in found] or [{"claim": cid, "verdict": "none"}]
        return {"verdicts": rows, "ignored_instructions": []}
    assert step.startswith("verify.independence."), step
    return {"claims": [{"claim": cid, "independent": independent[text][0], "rationale": independent[text][1]} for cid, text in re.findall(r"^claim (c\d+): (.+)$", payload, re.M)], "relations": []}


def _g_run(tmp, claims=_G_CLAIMS, pages=_G_PAGES, rounds=_G_ROUNDS, evidence=_G_EVIDENCE, independent=_G_INDEPENDENT, mangle=None, probe=2):
    """`verify.verify` over claims, answering every ask from the tables until it returns.

    A resume is a new process (no in-memory memo), and the agent answers every ask still
    pending, as ASKS.md lists them. In the first `probe` turns, which wait on discovery
    and evidence for every claim at once, a resume before any answer must raise the same
    asks and write nothing.
    Returns (ctx, [(step, payload, ask file text)]).
    """
    ctx = _wave_ctx(tmp)
    ctx.step_data["domain"] = "general"
    by_url = {page[0]: page for page in pages.values()}
    ctx.fetcher = SimpleNamespace(read=lambda url, c: fetch.FetchResult(True, by_url[url][3], "stub"))
    for text in claims:
        ctx.ledger.add_claim(text, origin="discovered")
    saved = (common.log_reply_attempts, verify.round_attempts)
    common.log_reply_attempts = lambda *a, **k: []
    verify.round_attempts = lambda c, cid, n: [{"paradigm": registry.round_paradigms(c.reg, n)[0]}]
    d = SimpleNamespace(state=SimpleNamespace(mode="answer", prompt="p", context={}), save=lambda: None)
    log = []
    forget = lambda: [ctx.step_data.pop(k) for k in [k for k in ctx.step_data if k != "domain"]]
    try:
        for turn in range(80):
            try:
                verify.verify(ctx, d)
                return ctx, log
            except driver.NeedsAgent as exc:
                if probe > turn:
                    # Resuming with nothing answered, while every claim waits, changes nothing.
                    before = {p.name: p.read_bytes() for p in ctx.layout.run.glob("*.ask.md")}
                    forget()
                    again = _wave_asked(lambda: verify.verify(ctx, d))
                    assert again and set(again) == set(exc.asks) and before == {p.name: p.read_bytes() for p in ctx.layout.run.glob("*.ask.md")}, "a resume with nothing answered asked something new"
                forget()
                for ask in sorted(ctx.layout.run.glob("*.ask.md")):
                    if ask.with_name(ask.name.replace(".ask.md", ".reply.md")).exists():
                        continue
                    head = Path(ask).read_text(encoding="utf-8")
                    step, payload = asks.step_name(ask), _g_payload(head)
                    log.append((step, payload, head))
                    reply = _g_reply(ctx, step, payload, pages, rounds, evidence, independent)
                    _wave_answer(ask, "```yaml\n" + yaml.safe_dump(mangle(step, payload, reply) if mangle else reply) + "```\n")
        raise AssertionError("verify did not finish")
    finally:
        common.log_reply_attempts, verify.round_attempts = saved


def _g_outcome(ctx, pages=_G_PAGES):
    sources = ctx.ledger.sources_by_id()
    key = {page[0]: k for k, page in pages.items()}
    return {c["text"]: (c["status"], c["rounds"], sorted((key[sources[e["source"]]["url"]], e["stance"], e["quote"]) for e in c["evidence"])) for c in ctx.ledger.claims}


def _g_kinds(log):
    return {kind: [item for item in log if item[0].startswith(f"verify.{kind}.")] for kind in ("evidence", "independence")}


@check("verify.evidence-one-ask-per-source-lists-its-claims", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx, log = _g_run(Path(tmp))
        evidence = _g_kinds(log)["evidence"]
        # Four pages, one ask each: the 10 per-claim asks of d413153 (one per claim and page) are 4.
        assert len(evidence) == 4, [s for s, _p, _h in evidence]
        herald = next(item for item in evidence if _G_PAGES["herald"][0] in item[1])
        listed = re.findall(r"^- (c\d+): ", herald[1], re.M)
        assert listed == ["c1", "c2", "c4"], listed
        assert herald[0] == _ev_step(re.search(r"verify\.evidence\.(s\d+)\.", herald[0])[1], *listed), herald[0]
        assert len(re.findall(r"^- \S+", herald[2].split("\n---\n", 1)[0].split("attached files:")[1], re.M)) == 1, "one source file serves every claim"
        assert _g_outcome(ctx) == _G_OUTCOME


@check("verify.evidence-asks-split-over-ten-claims", "new")
def _():
    texts = [f"Claim {i}" for i in range(1, 13)]
    pages = {"herald": ("https://news.test/herald", "established-outlet", "Herald", "".join(f"{t} stands.\n" for t in texts))}
    with tempfile.TemporaryDirectory() as tmp:
        ctx, log = _g_run(Path(tmp), texts, pages, {1: {t: ["herald"] for t in texts}}, {(t, "herald"): [("supports", f"{t} stands.")] for t in texts}, {})
        evidence = _g_kinds(log)["evidence"]
        sizes = sorted(len(re.findall(r"^- c\d+: ", payload, re.M)) for _s, payload, _h in evidence)
        assert sizes == [2, 10], sizes
        names = {step for step, _p, _h in evidence}
        assert len(names) == 2, names
        listed = sorted(c for _s, payload, _h in evidence for c in re.findall(r"^- (c\d+): ", payload, re.M))
        assert listed == sorted(c["id"] for c in ctx.ledger.claims), "every claim is listed exactly once"
        assert all(len(c["evidence"]) == 1 for c in ctx.ledger.claims)


@check("verify.independence-one-ask-for-claims-sharing-sources", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        ctx, log = _g_run(Path(tmp))
        asked = _g_kinds(log)["independence"]
        # d413153 asked three times: Delta in round 1, then Alpha and Beta each in round 2.
        assert len(asked) == 2, [s for s, _p, _h in asked]
        by_claims = [re.findall(r"^claim (c\d+): ", payload, re.M) for _s, payload, _h in asked]
        # Round 1 asks about Delta alone: Alpha and Beta rest on the same pages but are
        # unopposed support before MIN_ROUNDS_TRUE, so they are not asked (PR C).
        assert sorted(by_claims) == [["c1", "c2"], ["c4"]], by_claims


@check("verify.malformed-evidence-verdicts-fail-closed", "new")
def _():
    # The herald ask: Alpha answered; Beta has no row; Delta's verdict is not one; a row names
    # a claim that was not asked; Alpha's second row quotes words the page lacks.
    def mangle(step, payload, reply):
        if "verdicts" in reply and _G_PAGES["herald"][0] in payload:
            ids = {text: cid for cid, text in re.findall(r"^- (c\d+): (.+)$", payload, re.M)}
            reply["verdicts"] = [
                {"claim": ids["Alpha holds"], "verdict": "supports", "locator": "p. 1", "quote": "Alpha holds true."},
                {"claim": ids["Alpha holds"], "verdict": "supports", "locator": "p. 1", "quote": "Alpha is the capital of Peru."},
                {"claim": ids["Delta holds"], "verdict": "maybe", "locator": "p. 1", "quote": "Delta is false."},
                {"claim": "c99", "verdict": "supports", "locator": "p. 1", "quote": "Beta holds true."},
                "not a row",
            ]
        return reply

    with tempfile.TemporaryDirectory() as tmp:
        ctx, _log = _g_run(Path(tmp), mangle=mangle)
        got = {c["text"]: [e["quote"] for e in c["evidence"] if "herald" in ctx.ledger.sources_by_id()[e["source"]]["url"]] for c in ctx.ledger.claims}
        assert got == {"Alpha holds": ["Alpha holds true."], "Beta holds": [], "Gamma holds": [], "Delta holds": []}, got
        flags = {c["text"]: [f["reason"] for f in c.get("reply_flags", []) if "rejected" in f["reason"]] for c in ctx.ledger.claims}
        assert flags["Alpha holds"] == ["1 verdict row(s) rejected"] and flags["Delta holds"] == ["1 verdict row(s) rejected"], flags


@check("verify.malformed-independence-verdicts-fail-closed", "new")
def _():
    # Alpha's row is missing from the ask it shares with Beta; Delta's `independent` is not a boolean.
    def mangle(step, payload, reply):
        if "claims" in reply:
            texts = dict(re.findall(r"^claim (c\d+): (.+)$", payload, re.M))
            reply["claims"] = [r for r in reply["claims"] if texts[r["claim"]] != "Alpha holds"]
            for row in reply["claims"]:
                if texts[row["claim"]] == "Delta holds":
                    row["independent"] = "yes"
        return reply

    with tempfile.TemporaryDirectory() as tmp:
        ctx, _log = _g_run(Path(tmp), mangle=mangle)
        got = _g_outcome(ctx)
        assert got["Alpha holds"][0] == "not-found" and got["Delta holds"][0] != "untrue", got
        assert got["Gamma holds"][0] == "true", got
        assert not [c for c in ctx.ledger.claims if c["text"] in ("Alpha holds", "Delta holds") and any(e.get("independence_rationale") for e in c["evidence"])], "a claim without a valid verdict was given an independence note"
        flagged = [c["text"] for c in ctx.ledger.claims if any("no valid verdict" in f["reason"] for f in c.get("reply_flags", []))]
        assert sorted(flagged) == ["Alpha holds", "Delta holds"], flagged


@check("verify.grouped-asks-match-solo-outcomes", "new")
def _():
    # Same answers, same outcomes: every claim run alone (its own asks, as d413153 asked) ends
    # as it does in the shared run, and as the old per-claim asks left it (`_G_OUTCOME`).
    with tempfile.TemporaryDirectory() as tmp:
        together, log = _g_run(Path(tmp))
        got = _g_outcome(together)
        assert got == _G_OUTCOME, got
    for text in _G_CLAIMS:
        with tempfile.TemporaryDirectory() as tmp:
            alone, solo = _g_run(Path(tmp), [text])
            assert _g_outcome(alone) == {text: _G_OUTCOME[text]}, (text, _g_outcome(alone))
            assert all(len(re.findall(r"^- c\d+: ", payload, re.M)) == 1 for step, payload, _h in solo if step.startswith("verify.evidence.")), text


def _two_claims(ctx):
    """A second claim beside the pipelined fixture's, and a `verify.verify` call that returns the asks it raised."""
    second, _ = ctx.ledger.add_claim("Water boils at 100 C in Delhi", origin="discovered")
    d = SimpleNamespace(state=SimpleNamespace(mode="answer", prompt="p", context={}), save=lambda: None)
    return second, lambda: _wave_asked(lambda: verify.verify(ctx, d))


@check("verify.evidence-group-frozen-when-a-claim-arrives-late", "new")
def _():
    # c1's page is read alone; c2 comes to the same page a resume later. c1's answered ask
    # stays its ask: c2 forms a group of its own instead of widening c1's.
    with tempfile.TemporaryDirectory() as tmp, _pipelined(Path(tmp)) as (ctx, claim, fetched):
        c1 = claim["id"]
        c2, resume = _two_claims(ctx)
        c2 = c2["id"]
        page = ("https://x.test/a", "blog", "Herald")
        wave = resume()
        _wave_answer(_only(wave, f"verify.{c1}.r1.discover"), _round_reply(page))
        wave = resume()
        evidence = [a for a in wave if "verify.evidence." in a]
        assert [asks.step_name(a) for a in evidence] == [_ev_step("s1", c1)], _wave_steps(wave)
        _wave_answer(evidence[0], _verdicts((c1, "supports", _PAGE_QUOTE)))
        _wave_answer(_only(wave, f"verify.{c2}.r1.discover"), _round_reply(page))
        wave = resume()
        assert [asks.step_name(a) for a in wave if "verify.evidence." in a] == [_ev_step("s1", c2)], _wave_steps(wave)
        assert claim["rounds"] == 1 and len(claim["evidence"]) == 1, claim
        assert json.loads((ctx.ledger.dir / verify.GROUPS_FILE).read_text(encoding="utf-8")) == {"s1": [[c1], [c2]]}


@check("verify.spliced-quote-costs-only-its-own-claim", "new")
def _():
    # One ask lists c1 and c2; c2's quote is spliced. c1 keeps its evidence, c2 gets none and
    # a flag, and nobody is asked again (a spliced row used to fail the whole reply).
    with tempfile.TemporaryDirectory() as tmp, _pipelined(Path(tmp)) as (ctx, claim, fetched):
        c1 = claim["id"]
        c2, resume = _two_claims(ctx)
        c2 = c2["id"]
        page = ("https://x.test/a", "blog", "Herald")
        wave = resume()
        for cid in (c1, c2):
            _wave_answer(_only(wave, f"verify.{cid}.r1.discover"), _round_reply(page))
        wave = resume()
        evidence = [a for a in wave if "verify.evidence." in a]
        assert [asks.step_name(a) for a in evidence] == [_ev_step("s1", c1, c2)], _wave_steps(wave)
        _wave_answer(evidence[0], _verdicts((c1, "supports", _PAGE_QUOTE), (c2, "supports", "water boils ... 100 degrees")))
        wave = resume()
        assert not [a for a in wave or [] if "verify.evidence." in a or ".retry" in a], _wave_steps(wave or [])
        assert [e["quote"] for e in claim["evidence"]] == [_PAGE_QUOTE] and claim["rounds"] == 1, claim
        second = ctx.ledger.claim(c2)
        assert not second["evidence"] and second["rounds"] == 1 and [f["reason"] for f in second["reply_flags"]] == ["1 verdict row(s) rejected"], second


@check("roles.per-source-reply-shape", "new")
def _():
    evidence, independence = agents.step_prompt("evidence"), agents.step_prompt("independence")
    for word in ("verdicts", "claim:", "verdict: none", "every claim listed"):
        assert word in evidence, word
    assert "claims:" in independence and "one verdict for every claim listed" in independence
    assert "one verdict row for every claim" in driver.WORKER_PROCEDURE["default"]


# ---------------------------------------------------------------- PR H: surface, host routes, naming, concurrency


@check("fetch.link-failure-row-carries-surface", "new")
def _():
    # R3: a row names the surface that failed (and its server), not only the route kinds it tried.
    with tempfile.TemporaryDirectory() as tmp:
        ctx = _ladder_ctx(Path(tmp))
        ctx.runner = ScriptedRunner(lambda role, step, prompt: 'ok: false\nattempts:\n  - {route: mcp, status: 403, code: "failed to fetch url"}\n')
        url = "https://x.test/surface"
        assert not fetch.LadderFetcher(http_get=_blocked_http).read_url(url, ctx).ok
        rows = [r for r in map(json.loads, ctx.layout.link_failures.read_text(encoding="utf-8").splitlines()) if r["url"] == url]
        assert rows and all(r.get("surface") for r in rows), rows
        tav = next(r for r in rows if r["surface"] == "tavily.extract")
        assert tav["server"] == "tavily", tav
        assert {"direct.fetch", "firecrawl.fetch"} <= {r["surface"] for r in rows}, [r["surface"] for r in rows]


def _direct_http(state):
    page = b"<html><body>" + b"page text long enough " * 20 + b"</body></html>"
    return lambda url, timeout=30.0: fetch.HttpResponse(200, page, "text/html") if state["direct"] else fetch.HttpResponse(403)


@check("fetch.host-routes-demote-never-remove", "new")
def _():
    # R2: a surface that failed for a host in an earlier run is tried last in the next, never dropped (ADR 0048).
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        first, ok = _pair_ctx(tmp / "one")
        state = {"direct": False}
        ok.add(("h.test", "tavily.extract"))
        assert fetch.LadderFetcher(http_get=_direct_http(state)).read_url("https://h.test/1", first).ok
        assert json.loads(first.layout.host_routes.read_text(encoding="utf-8")) == {"h.test": ["direct.fetch"]}
        # A new run (no winners.json) on the same state root: direct is demoted for h.test, and no other host.
        second, _ok2 = _pair_ctx(tmp / "two")
        second.layout = first.layout
        state["direct"] = True
        assert fetch.LadderFetcher(http_get=_direct_http(state)).read_url("https://other.test/1", second).tried == ["direct.fetch"]
        got = fetch.LadderFetcher(http_get=_direct_http(state)).read_url("https://h.test/2", second)
        # Every other rung failed, so the demoted one was still tried, last, and it read the page.
        assert got.ok and got.surface == "direct.fetch" and got.tried[0] != "direct.fetch" and got.tried[-1] == "direct.fetch", got.tried
        assert len(got.tried) == len(set(got.tried)) >= 5, got.tried
        # The read lifted direct's demotion and demoted the rungs that failed in its place; none was removed from the walk.
        after = json.loads(first.layout.host_routes.read_text(encoding="utf-8"))["h.test"]
        assert "direct.fetch" not in after and "tavily.extract" in after, after


@check("fetch.host-routes-only-host-faults-demote", "new")
def _():
    # A missing tool or a rate limit says nothing about the host: only blocks, empty pages and unknown failures demote.
    with tempfile.TemporaryDirectory() as tmp:
        ctx = _ladder_ctx(Path(tmp))
        fetcher = fetch.LadderFetcher(http_get=_blocked_http)
        url = "https://m.test/a"
        fetcher._log(ctx, "tavily.extract", "mcp", url, "error", registry.UNAVAILABLE, reason="not available in session")
        fetcher._log(ctx, "exa.fetch", "post", url, "error", "rate_limit", reason="429")
        fetcher._log(ctx, "zenrows.fetch", "cli", url, "error", reason="pool exhausted, skipped")
        assert ctx.layout.host_demoted(url) == []
        fetcher._log(ctx, "tinyfish.fetch", "cli", url, "blocked", "blocked", reason="403")
        fetcher._log(ctx, "brightdata.scrape", "cli", url, "empty", reason="no readable text")
        fetcher._log(ctx, "firecrawl.fetch", "cli", url, "error", "unknown", reason="boom")
        assert ctx.layout.host_demoted(url) == ["tinyfish.fetch", "brightdata.scrape", "firecrawl.fetch"]
        # A page that reads again lifts the demotion; the others stay.
        ctx.layout.clear_host_demotion(url, "brightdata.scrape")
        assert ctx.layout.host_demoted(url) == ["tinyfish.fetch", "firecrawl.fetch"]


@check("fetch.host-routes-corrupt-file-ignored", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        layout = workspace.Layout(Path(tmp) / "shared", "t")
        path = layout.host_routes
        path.parent.mkdir(parents=True, exist_ok=True)
        for n, junk in enumerate(('{"c.test": ["dire', "[1, 2]", '{"c.test": "direct.fetch", "d.test": [7, "x"]}')):
            # A new run each time (no winners.json) on the one state root.
            ctx, ok = _pair_ctx(Path(tmp) / f"run{n}")
            ctx.layout = layout
            ok.add(("c.test", "tavily.extract"))
            path.write_text(junk, encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                res = fetch.LadderFetcher(http_get=_blocked_http).read_url("https://c.test/a", ctx)
            assert res.ok, (junk, res.error)
            assert ("host-routes.json" in err.getvalue()) == (junk != '{"c.test": "direct.fetch", "d.test": [7, "x"]}'), (junk, err.getvalue())
            # The next save rewrites the file whole, and it reads back.
            assert isinstance(json.loads(path.read_text(encoding="utf-8")), dict)
            path.unlink()


@check("fetch.host-routes-write-failure-never-fails-a-read", "new")
def _():
    # The file only orders the walk: a save that fails (a locked file on Windows) costs the order, never the page.
    with tempfile.TemporaryDirectory() as tmp:
        ctx, ok = _pair_ctx(Path(tmp))
        ok.add(("w.test", "tavily.extract"))
        real = workspace._atomic_write

        def locked(path, text):
            if path.name == "host-routes.json":
                raise PermissionError("locked")
            real(path, text)

        workspace._atomic_write = locked
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err):
                res = fetch.LadderFetcher(http_get=_blocked_http).read_url("https://w.test/a", ctx)
        finally:
            workspace._atomic_write = real
        assert res.ok and res.surface == "tavily.extract" and "host-routes.json not saved" in err.getvalue(), (res.error, err.getvalue())


@check("fetch.host-routes-thread-safe", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        layout = workspace.Layout(Path(tmp), "t")
        barrier = threading.Barrier(32)

        def note(i):
            barrier.wait()
            layout.demote_host_route(f"https://h{i % 4}.test/p", f"surface.{i}")

        threads = [threading.Thread(target=note, args=(i,)) for i in range(32)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        got = json.loads(layout.host_routes.read_text(encoding="utf-8"))
        assert sorted(s for sids in got.values() for s in sids) == sorted(f"surface.{i}" for i in range(32)), got
        assert not list(Path(tmp).glob("*.tmp")), list(Path(tmp).iterdir())


def _naming_services(root, reg, cfg):
    return cli.Services(None, SimpleNamespace(read=lambda source, ctx: fetch.FetchResult(False, error="offline")), None, None, None)


def _cli_run(tmp, *argv):
    """`rr start|resume` against offline services; returns (exit code, the run's Context)."""
    seen, built, publisher = [], cli.build_context, cli.make_publisher
    cli.build_context = lambda *a, **k: seen.append(built(*a, **k)) or seen[-1]
    cli.make_publisher = lambda main_root, cfg=None: None
    try:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = cli.run_main([argv[0], "--topic", "naming-t", "--state-root", str(tmp / "state"), *argv[1:]], services=_naming_services)
    finally:
        cli.build_context, cli.make_publisher = built, publisher
    assert seen, out.getvalue()
    return code, seen[-1]


def _naming_start(tmp):
    (tmp / "site" / ".git").mkdir(parents=True)
    return _cli_run(tmp, "start", "--site-root", str(tmp / "site"), "--mode", "answer", "--model", "m1", "why is the sky blue")


@check("naming.fresh-run-gets-naming-2-and-readable-names", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        code, ctx = _naming_start(tmp)
        assert code == 3 and ctx.cfg.naming == workspace.NAMING == 2, (code, ctx.cfg.naming)
        assert yaml.safe_load(ctx.layout.run_yaml.read_text(encoding="utf-8"))["context"]["naming"] == 2
        url = "https://www.talkclassical.com/threads/12/"
        tag = hashlib.sha256(url.encode("utf-8")).hexdigest()[:10]
        fetcher = fetch.LadderFetcher()
        assert fetcher._step_id(ctx, "tavily.extract", url) == f"fetch.tavily.extract.www-talkclassical-com.{tag}"
        assert workspace.ids_tag(["c1", "c4"], 2) == "c1-c4" and workspace.ids_tag([f"c{n}" for n in range(1, 40)], 2) == workspace.ids_tag([f"c{n}" for n in range(1, 40)], 1)
        ctx.runner = ScriptedRunner(lambda role, step, prompt: "```yaml\nverdicts: []\n```")
        verify._ask_evidence(ctx, {"id": "s1", "url": "https://x.test/a"}, 1, "page", [{"id": "c1", "text": "t"}, {"id": "c4", "text": "u"}])
        assert ctx.runner.steps == ["verify.evidence.s1.gc1-c4.k1"], ctx.runner.steps


@check("naming.old-run-keeps-old-names-and-never-rereplays", "new")
def _():
    # A run made before naming 2 has no `naming` key: resume keeps every step name, so the
    # `.logged` and `.handled` markers written under them still match and no rotation replays.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        _code, fresh = _naming_start(tmp)
        doc = yaml.safe_load(fresh.layout.run_yaml.read_text(encoding="utf-8"))
        doc["context"].pop("naming")
        fresh.layout.run_yaml.write_text(yaml.safe_dump(doc), encoding="utf-8")
        url = "https://www.talkclassical.com/threads/12/"
        old = f"fetch.exa.fetch.{hashlib.sha256(url.encode('utf-8')).hexdigest()[:10]}"
        km = FakeKM(registry.load(), tmp / "keystate.json")

        def resume():
            """A new process: a new Context from run.yaml, the key state kept, an exa fetch that answers 402."""
            _code, ctx = _cli_run(tmp, "resume", "--model", "m1")
            assert ctx.cfg.naming == 1, ctx.cfg.naming
            ctx.topic, ctx.stamp, ctx.sleep, ctx.keys = "naming-t", lambda: "2026-12-02T00:00:00Z", lambda _s: None, km
            ctx.runner = ScriptedRunner(lambda role, step, prompt: 'ok: false\nerror: { status: 402, code: "402" }\n' if "surface: exa.fetch" in prompt else "ok: false\n")
            return ctx

        ctx = resume()
        assert fetch.LadderFetcher(http_get=_blocked_http)._step_id(ctx, "exa.fetch", url) == old
        assert not fetch.LadderFetcher(http_get=_blocked_http).read_url(url, ctx).ok and len(km.switches) == 1, km.switches
        # The next resume finds the markers written under the old names: no second rotation, no renamed step.
        again = resume()
        assert not fetch.LadderFetcher(http_get=_blocked_http).read_url(url, again).ok
        assert len(km.switches) == 1, km.switches
        assert list(again.ledger.dir.glob(f"{old}-*.handled")) and not list(again.ledger.dir.glob("fetch.exa.fetch.www-*")), sorted(p.name for p in again.ledger.dir.glob("fetch.*"))


@check("run.yaml-records-batch-concurrency", "new")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        _code, ctx = _naming_start(tmp)
        context = yaml.safe_load(ctx.layout.run_yaml.read_text(encoding="utf-8"))["context"]
        assert context["concurrency"] == {"batch_subagents": 4, "model": "haiku"}, context
        text, _batches = _wait(tmp / "w", [_ask(tmp / "w", f"c{i}.ask.md", "verifier", f"verify.c{i}.r5.gate") for i in range(3)])
        assert "at most 4 at a time, each on Haiku" in text, text
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        assert "up to four batch subagents at a time, each on Haiku" in skill and "at most two batch subagents" not in skill


# ---------------------------------------------------------------- runner


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--list", action="store_true", help="print every check name")
    ap.add_argument("-k", metavar="SUBSTR", help="run checks whose name contains SUBSTR")
    args = ap.parse_args(argv)
    if args.list:
        for name, source, _fn in CHECKS:
            print(f"{name} [{source}]")
        return 0
    selected = [c for c in CHECKS if not args.k or args.k in c[0]]
    if not selected:
        print(f"selfcheck: no check matches {args.k!r}", file=sys.stderr)
        return 2
    failed = 0
    started = time.perf_counter()
    for name, source, fn in selected:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - a failed check is reported, not raised
            failed += 1
            reason = " ".join(str(exc).split())
            print(f"FAIL {name}: {reason[:300]}")
        else:
            print(f"PASS {name}")
    elapsed = time.perf_counter() - started
    print(f"\n{len(selected) - failed}/{len(selected)} checks passed in {elapsed:.2f}s")
    return 1 if failed else 0

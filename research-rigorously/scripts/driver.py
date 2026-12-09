import concurrent.futures as cf
import copy
import hashlib
import inspect
import re
import sys
import traceback
from datetime import UTC, datetime
from pathlib import Path

import yaml

_LEARN_PHASES = [
    "infer_mode",
    "ingest",
    "discover",
    "verify",
    "write",
    "conformance",
    "layout",
    "render",
    "gates",
    "publish",
    "live_check",
]
PHASES = {
    "learn": _LEARN_PHASES,
    "rules": _LEARN_PHASES,
    "answer": _LEARN_PHASES,
    "recommend": _LEARN_PHASES,
    "verify": [
        "infer_mode",
        "ingest",
        "extract",
        "verify",
        "render",
        "gates",
        "publish",
        "live_check",
    ],
}
BOOT_PHASES = ["infer_mode"]
CEILING_PHASES = ("ingest", "discover", "extract", "verify")
WAVE_TIMEOUT = 1800.0

DONE, FAILED, SUSPENDED, RUNNING, WAITING = "done", "failed", "suspended", "running", "waiting"
EXIT = {DONE: 0, FAILED: 1, SUSPENDED: 2, WAITING: 3}


class PoolExhausted(Exception):
    def __init__(self, pool, detail=""):
        super().__init__(f"key pool {pool} exhausted")
        self.pool = pool
        self.detail = detail


class GateFailed(Exception):
    def __init__(self, gate, problems):
        super().__init__(f"gate {gate} failed")
        self.gate = gate
        self.problems = problems


class RateLimited(Exception):
    pass


class AskBudgetExhausted(Exception):
    """The run wrote its last allowed ask; no new ask file is written.

    Raised by HandRunner before it would add an ask beyond `max_asks`, once every
    ask already written has its reply. The phase layer settles the still-open
    claims: those that meet the ledger's true rule become `true`, the rest become
    `unchecked` (verification stopped at the ask limit), and the run continues;
    the gathering phases are the only ones capped, so writing and publishing the
    verified part run without the ceiling.
    """

    def __init__(self, count, max_asks, asks_by_role=None):
        self.count = count
        self.max_asks = max_asks
        self.asks_by_role = dict(asks_by_role or {})
        top = max(self.asks_by_role, key=self.asks_by_role.get) if self.asks_by_role else None
        detail = f"; asks_by_role {self.asks_by_role}" + (f"; largest role {top}" if top else "")
        super().__init__(f"ask budget exhausted: {count} steps asked, limit {max_asks}{detail}")


class PhaseResult:
    def __init__(self, data=None, mode=None):
        self.data = data if data is not None else {}
        self.mode = mode


class RunState:
    def __init__(
        self,
        run_id,
        topic,
        prompt,
        mode=None,
        phase="infer_mode",
        status=RUNNING,
        log=None,
        needs_user=None,
        failure=None,
        created_at="",
        context=None,
        record=None,
    ):
        self.run_id = run_id
        self.topic = topic
        self.prompt = prompt
        self.mode = mode
        self.phase = phase
        self.status = status
        self.log = log if log is not None else []
        self.needs_user = needs_user
        self.failure = failure
        self.created_at = created_at
        self.context = context if context is not None else {}
        self.record = record

    def to_yaml(self):
        return yaml.safe_dump(self.__dict__, sort_keys=False, allow_unicode=True)

    @classmethod
    def from_file(cls, path):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return cls(**{k: v for k, v in data.items() if k in inspect.signature(cls).parameters})


def now():
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_run_id(clock=now):
    return clock().replace(":", "").replace("-", "")


class Driver:
    def __init__(self, run_dir, state, handlers, clock=now):
        self.run_dir = run_dir
        self.state = state
        self.handlers = handlers
        self.clock = clock

    @classmethod
    def start(cls, run_dir, topic, prompt, handlers, run_id=None, clock=now):
        run_dir.mkdir(parents=True, exist_ok=True)
        state = RunState(
            run_id=run_id or new_run_id(clock),
            topic=topic,
            prompt=prompt,
            created_at=clock(),
        )
        d = cls(run_dir, state, handlers, clock)
        d.save()
        return d

    @classmethod
    def resume(cls, run_dir, handlers, clock=now):
        state = RunState.from_file(run_dir / "run.yaml")
        if state.status == DONE:
            return cls(run_dir, state, handlers, clock)
        state.status, state.needs_user, state.failure = RUNNING, None, None
        (run_dir / "NEEDS_YOU.md").unlink(missing_ok=True)
        (run_dir / "ASKS.md").unlink(missing_ok=True)
        d = cls(run_dir, state, handlers, clock)
        d.save()
        return d

    def save(self):
        (self.run_dir / "run.yaml").write_text(self.state.to_yaml(), encoding="utf-8")

    def save_finished(self):
        done = copy.copy(self.state)
        done.status = DONE
        done.phase = "done"
        done.needs_user = None
        done.failure = None
        if done.mode == "verify":
            done.prompt = f"[verify input withheld, sha256 {hashlib.sha256(done.prompt.encode()).hexdigest()[:12]}]"
        (self.run_dir / "run.yaml").write_text(done.to_yaml(), encoding="utf-8")

    def phases(self):
        return PHASES[self.state.mode] if self.state.mode else BOOT_PHASES

    def run(self):
        st = self.state
        if st.status == DONE:
            return EXIT[DONE]
        while st.status == RUNNING:
            phase = st.phase
            handler = self.handlers.get(phase)
            try:
                if handler is None:
                    raise NotImplementedError(f"no handler for phase {phase}")
                result = handler(self) or PhaseResult()
            except NeedsAgent as exc:
                self._wait(phase, exc)
                break
            except PoolExhausted as exc:
                self._suspend(phase, exc)
                break
            except GateFailed as exc:
                self._fail(phase, f"gate {exc.gate} failed", exc.problems)
                break
            except Exception as exc:  # noqa: BLE001 - any phase error is recorded as a failure
                self._fail(
                    phase,
                    f"{type(exc).__name__}: {exc}",
                    traceback.format_exc().splitlines()[-6:],
                )
                break
            st.log.append({"phase": phase, "at": self.clock(), "data": result.data})
            if phase == "infer_mode":
                if result.mode not in PHASES:
                    self._fail(phase, f"infer_mode returned unknown mode {result.mode!r}", [])
                    break
                st.mode = result.mode
            phases = self.phases()
            idx = phases.index(phase)
            if idx + 1 >= len(phases):
                st.status = DONE
                st.phase = "done"
            else:
                st.phase = phases[idx + 1]
            self.save()
        self.save()
        self.write_record()
        return EXIT[st.status]

    def _wait(self, phase, exc):
        st = self.state
        st.status = WAITING
        asks = [str(a) for a in exc.asks]
        # group fresh-subagent asks into batch files
        batches_dir = self.run_dir / "batches"
        batches_dir.mkdir(parents=True, exist_ok=True)
        # parse ask heads
        grouped = {}
        order = []
        for a in asks:
            p = Path(a)
            role = "default"
            step = ""
            fresh = False
            try:
                head = p.read_text(encoding="utf-8").split("---", 1)[0]
                for line in head.splitlines():
                    if line.startswith("role:"):
                        role = _safe_role(line.split(":", 1)[1].strip())
                    elif line.startswith("step:"):
                        step = line.split(":", 1)[1].strip()
                    elif line.startswith("fresh subagent:"):
                        fresh = "yes" in line
            except (OSError, ValueError) as err:
                print(f"warning: unreadable ask head {p}: {err}", file=sys.stderr)
                continue
            if not fresh:
                continue
            grouped.setdefault(role, []).append((step, a, p))
            if role not in order:
                order.append(role)
        batch_lines = []
        for role in order:
            for batch in _pack_by_load(role, sorted(grouped[role], key=lambda x: x[0])):
                _write_batch(batches_dir, role, batch, batch_lines)
        # A checking ask lives only in its batch file; the flat list stays non-checking.
        batched = {a for items in grouped.values() for _, a, _ in items}
        loose = [a for a in asks if a not in batched]
        subagents = f"- Subagents: {len(batch_lines)} (one per batch file under `## batches`)\n" if batch_lines else ""
        (self.run_dir / "ASKS.md").write_text(
            f"# Run {st.run_id} waits on the agent\n\n- Phase: {phase}\n- Progress: {self._progress(asks)}\n{subagents}\nAnswer each ask below yourself (the loading agent). A `fresh subagent: yes` ask is not listed here: it appears only in its batch file under `## batches`, one fresh subagent per batch file that sees only that batch.\n\n" + "".join(f"- {a}\n" for a in loose) + ("\n## batches\n" + "\n".join(batch_lines) if batch_lines else ""),
            encoding="utf-8",
        )

    def _progress(self, asks):
        budget = self.state.context.get("budget") or {}
        agents_dir = Path(asks[0]).parent if asks else None
        steps_asked = ask_count(agents_dir) if agents_dir else 0
        by_role = asks_by_role(agents_dir) if agents_dir else {}
        providers = self.state.context.get("providers")
        prov = f" · providers {','.join(providers)}" if providers else ""
        return f"claims {self._claims_count()}/{budget.get('max_claims', 'default')} · asks {steps_asked}/{budget.get('max_asks', 'default')} · asks_by_role {by_role}{prov}"

    def _claims_count(self):
        path = self.run_dir / "claims.yaml"
        if not path.exists():
            return 0
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return len(data.get("claims") or [])

    def _pending_asks(self):
        pending = []
        for ask in sorted(self.run_dir.glob("*.ask.md")):
            reply = ask.with_name(ask.name.replace(".ask.md", ".reply.md"))
            if not reply.exists():
                pending.append(str(ask))
        return pending

    def _suspend(self, phase, exc):
        st = self.state
        st.status = SUSPENDED
        st.needs_user = f"Key pool {exc.pool} is exhausted during phase {phase}."
        text = f"# Run {st.run_id} needs you\n\n- Topic: {st.topic}\n- Phase: {phase}\n- Reason: {st.needs_user}\n- Detail: {exc.detail or '-'}\n\nAdd keys or wait for the reset window, then resume: re-run the driver on this run directory.\nState is saved; settled claims are kept.\n"
        # Resume deletes ASKS.md, so asks raised before the suspension are listed here.
        pending = self._pending_asks()
        if pending:
            text += "\n## Pending asks\n\n" + "".join(f"{a}\n" for a in pending)
        (self.run_dir / "NEEDS_YOU.md").write_text(text, encoding="utf-8")

    def _fail(self, phase, reason, problems):
        st = self.state
        st.status = FAILED
        st.failure = {
            "phase": phase,
            "reason": reason,
            "problems": [str(p) for p in problems],
        }
        body = "\n".join(f"- {p}" for p in st.failure["problems"]) or "- (none recorded)"
        (self.run_dir / "REPORT.md").write_text(
            f"# Run {st.run_id} failed\n\n- Topic: {st.topic}\n- Mode: {st.mode}\n- Phase: {phase}\n- Reason: {reason}\n\n## Problems\n\n{body}\n\n" + (f"The publish is live and its undo did not finish: run `rr.py resume --topic {st.topic}` to retry it. Do not start a new run.\n" if st.context.get("undo_problems") and not st.context.get("reverted") else "The draft branch keeps the ledger; re-run to resume. If the failed gate is live-check the publish was reverted: start a new run.\n"),
            encoding="utf-8",
        )

    def write_record(self, status=None):
        """Fold the run record into run.yaml: one run-state file."""
        st = self.state
        st.record = {
            "run_id": st.run_id,
            "topic": st.topic,
            "mode": st.mode,
            "status": status or st.status,
            "phases": [{"phase": e["phase"], "at": e["at"]} for e in st.log],
            "failure": st.failure,
            **(st.context.get("record") or {}),
        }
        self.save()


class TaskResult:
    def __init__(self, ok, value=None, error=None, attempts=1, waiting=None):
        self.ok = ok
        self.value = value
        self.error = error
        self.attempts = attempts
        self.waiting = waiting


def run_wave(tasks, fn, size=8, timeout=None, retries=1, max_rate_limit_retries=5):
    results = {}
    queue = list(tasks)
    tries = {k: 0 for k in tasks}
    rl_tries = {k: 0 for k in tasks}
    timed_out = {}
    while queue:
        batch, queue = queue[:size], queue[size:]
        halve = False
        live = []
        for key in batch:
            orig = timed_out.pop(key, None)
            if orig is None:
                live.append(key)
            elif not orig.done():
                results[key] = TaskResult(False, attempts=tries[key], error=f"timeout after {timeout}s (original still running, not re-run)")
            elif orig.exception() is None:
                results[key] = TaskResult(True, orig.result(), attempts=tries[key])
            else:
                live.append(key)
        batch = live
        if not batch:
            continue
        pool = cf.ThreadPoolExecutor(max_workers=len(batch))
        try:
            futures = {pool.submit(fn, tasks[k]): k for k in batch}
            for key in batch:
                tries[key] += 1
            done, pending = cf.wait(futures, timeout=timeout)
            for fut in done:
                key = futures[fut]
                try:
                    results[key] = TaskResult(True, fut.result(), attempts=tries[key])
                except NeedsAgent as exc:
                    results[key] = TaskResult(False, error=str(exc), attempts=tries[key], waiting=exc.asks)
                except AskBudgetExhausted:
                    raise
                except RateLimited:
                    halve = True
                    rl_tries[key] += 1
                    if rl_tries[key] > max_rate_limit_retries:
                        results[key] = TaskResult(False, error="rate limited", attempts=tries[key])
                    else:
                        queue.append(key)
                except Exception as exc:  # noqa: BLE001 - any task error is retried or recorded
                    if tries[key] <= retries:
                        queue.append(key)
                    else:
                        results[key] = TaskResult(False, attempts=tries[key], error=f"{type(exc).__name__}: {exc}")
            for fut in pending:
                key = futures[fut]
                if tries[key] <= retries:
                    timed_out[key] = fut
                    queue.append(key)
                else:
                    results[key] = TaskResult(False, attempts=tries[key], error=f"timeout after {timeout}s (still running)")
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
        if halve:
            size = max(1, size // 2)
    return results, size


class NeedsAgent(Exception):
    """AI steps the loading agent has not answered yet. The run waits; nothing is retried."""

    def __init__(self, asks):
        self.asks = [str(a) for a in asks]
        super().__init__(f"waiting on the agent for {len(self.asks)} step(s)")


def waiting(results):
    asks = [a for r in results.values() for a in (r.waiting or [])]
    return NeedsAgent(dict.fromkeys(asks)) if asks else None


def _safe_role(value):
    """One path component for a role read from an ask head: no separator, no dot-only name."""
    name = re.sub(r"[^A-Za-z0-9_.-]", "_", value).strip("._")
    return name or "default"


def _write_batch(batches_dir, role, batch, batch_lines):
    role = _safe_role(role)
    names = "".join(f"{s}|{a}" for s, a, _ in batch)
    h = hashlib.sha256(names.encode()).hexdigest()[:8]
    path = batches_dir / f"{role}-{h}.batch.md"
    if path.resolve().parent != batches_dir.resolve():
        raise ValueError(f"batch path escapes {batches_dir}: {path}")
    lines = [f"# Batch {role} ({len(batch)} asks)\n"]
    for step, ask, pp in batch:
        reply = str(ask).replace(".ask.md", ".reply.md")
        lines.append(f"- ask: {ask}")
        lines.append(f"  reply: {reply}")
        for f in _attached(ask):
            lines.append(f"  source file: {f}")
    lines.append("\nWorker procedure: read each source before answering; a source file listed under several asks is read once and answers each of them; start each answer with one line stating what the page is about; never emit an empty list without reading; never script or template replies; if an ask cannot be answered, write `UNANSWERABLE: <reason>` as the first line of its reply instead.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    batch_lines.append(str(path))


BATCH_LOAD_BYTES = {"default": 250000, "verifier": 60000, "challenger": 60000}
SOLO_ROLES = frozenset({"media"})


def _attached(ask):
    try:
        head = Path(ask).read_text(encoding="utf-8").split("---", 1)[0]
    except OSError as err:
        print(f"warning: unreadable ask {ask}: {err}", file=sys.stderr)
        return []
    out, inside = [], False
    for line in head.splitlines():
        if line.startswith("attached files:"):
            inside = True
        elif inside and line.startswith("- "):
            out.append(line[2:].strip())
        else:
            inside = False
    return out


def _file_bytes(paths):
    total = 0
    for f in paths:
        try:
            total += Path(f).stat().st_size
        except OSError as err:
            print(f"warning: attached file unreadable {f}: {err}", file=sys.stderr)
    return total


MAX_ASKS_PER_BATCH = 20


def _pack_by_load(role, items):
    if role in SOLO_ROLES:
        return [[it] for it in items]
    budget = BATCH_LOAD_BYTES.get(role, BATCH_LOAD_BYTES["default"])
    items = sorted(items, key=lambda it: (_attached(it[1]), it[0]))
    batches, current, load, seen = [], [], 0, set()
    for it in items:
        own = it[2].stat().st_size if it[2].exists() else 0
        listed = _attached(it[1])
        files = [f for f in listed if f not in seen]
        size = own + _file_bytes(files)
        if current and (len(current) >= MAX_ASKS_PER_BATCH or load + size > budget):
            batches.append(current)
            current, load, seen = [], 0, set()
            files = _attached(it[1])
            size = own + _file_bytes(files)
        current.append(it)
        load += size
        seen.update(files)
    if current:
        batches.append(current)
    return batches


GATHERING_STEPS = ("ingest.", "discover.", "extract.", "verify.", "aspects.", "fetch.")


def _gathering_asks(directory):
    return [p for p in directory.glob("*.ask.md") if p.name.startswith(GATHERING_STEPS)]


_DIGEST_TAIL = re.compile(r"-[0-9a-f]{10}$")


def _step_key(path):
    stem = _DIGEST_TAIL.sub("", Path(path).name.removesuffix(".ask.md"))
    parts = stem.split(".")
    if parts[0] == "extract" and len(parts) > 1:
        return f"extract.{parts[1]}"
    return stem


def gathering_steps(directory):
    return {_step_key(p) for p in _gathering_asks(Path(directory))}


def ask_count(directory):
    """Distinct gathering steps asked: a re-ask of one step under a new digest counts once (ADR 0037)."""
    return len(gathering_steps(directory))


def asks_by_role(directory):
    steps = {}
    for p in sorted(Path(directory).glob("*.ask.md")):
        role = "default"
        try:
            for line in p.read_text(encoding="utf-8").split("---", 1)[0].splitlines():
                if line.startswith("role:"):
                    role = line.split(":", 1)[1].strip() or role
        except OSError as err:
            print(f"warning: unreadable ask head {p}: {err}", file=sys.stderr)
        steps.setdefault(role, set()).add(_step_key(p))
    return {role: len(keys) for role, keys in steps.items()}


class HandRunner:
    """Hands every AI step to the agent that loaded the skill; the skill never calls a model.

    A step's prompt goes to `<dir>/<step>-<hash>.ask.md`; the agent writes the reply beside it as
    `.reply.md` and resumes the run. The hash covers role, prompt and attached files, so a changed
    payload asks again instead of reusing a stale reply. Checking roles are marked for a fresh subagent.

    `max_asks` caps steps asked by the gathering phases: the files themselves are
    the counter (a file counts when its name starts with `ingest.`, `discover.`,
    `extract.`, `verify.`, `aspects.` or `fetch.`), so nothing else persists it. Files
    of one step under different digests count once, and an ask that already exists
    is not new. At the limit a run with
    unanswered gathering asks waits for those replies and writes no new ask; once
    every gathering ask has its reply it raises `AskBudgetExhausted`. The phase
    layer clears `max_asks` for every other phase.
    """

    def __init__(self, dir, checking=(), max_asks=None):
        self.dir = Path(dir)
        self.checking = set(checking)
        self.max_asks = max_asks

    def _ask_count(self):
        return ask_count(self.dir)

    def asks_by_role(self):
        return asks_by_role(self.dir)

    @staticmethod
    def _answered(path):
        from .agents import Unanswerable, unanswerable

        text = path.read_text(encoding="utf-8")
        reason = unanswerable(text)
        if reason is not None:
            raise Unanswerable(reason)
        return text

    def run(self, role, prompt, step="", context=None):
        files = [str(f) for f in (context or {}).get("files", ())]
        digest = hashlib.sha256("\0".join([role, prompt, *files]).encode("utf-8")).hexdigest()[:10]
        name = f"{re.sub(r'[^A-Za-z0-9_.-]', '_', step) or 'step'}-{digest}"
        reply = self.dir / f"{name}.reply.md"
        if reply.exists():
            return self._answered(reply)
        # The digest covers role, prompt and files, so an identical ask under a
        # different step name reuses this reply instead of asking twice (ADR 0037).
        twins = sorted(self.dir.glob(f"*-{digest}.reply.md"))
        if twins:
            return self._answered(twins[0])
        ask = self.dir / f"{name}.ask.md"
        if not ask.exists():
            # Same content already asked under another step name: wait for that ask.
            twins = sorted(self.dir.glob(f"*-{digest}.ask.md"))
            if twins:
                raise NeedsAgent([twins[0]])
            steps = gathering_steps(self.dir)
            existing = len(steps)
            if self.max_asks is not None and existing >= self.max_asks and _step_key(ask) not in steps:
                pending = [str(p) for p in sorted(_gathering_asks(self.dir)) if not p.with_name(p.name.replace(".ask.md", ".reply.md")).exists()]
                if pending:
                    # Use the answers already asked for before declaring the budget spent.
                    raise NeedsAgent(pending)
                raise AskBudgetExhausted(existing, self.max_asks, self.asks_by_role())
        self.dir.mkdir(parents=True, exist_ok=True)
        attached = "".join(f"- {f}\n" for f in files)
        ask.write_text(
            f"role: {role}\nstep: {step}\nfresh subagent: {'yes' if role in self.checking else 'no'}\nreply file: {reply}\n" + (f"attached files:\n{attached}" if files else "") + f"\n---\n\n{prompt}\n",
            encoding="utf-8",
        )
        raise NeedsAgent([ask])

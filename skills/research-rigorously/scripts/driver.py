import concurrent.futures as cf
import copy
import hashlib
import inspect
import os
import re
import sys
import time
import traceback
from datetime import UTC, datetime
from pathlib import Path

import yaml

from . import asks as askstore
from . import ledger, log_attempt, workspace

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
# Phases that make claims: they stop at half the clock or batches, leaving the
# rest to verify (ADR 0052).
CLAIM_PHASES = ("discover", "extract")
# Verification rounds search the web for one claim each; they run in fresh-subagent
# batches like the checking roles (ADR 0033, 0052). Wave discovery stays `discovery`.
VERIFY_DISCOVERY = "verify-discovery"
WAVE_TIMEOUT = 1800.0
# The loading agent's policy for a wave's batch subagents, stated in ASKS.md and kept in
# run.yaml; no driver code starts them (ADR 0033).
BATCH_CONCURRENCY = 4
BATCH_MODEL = "haiku"

DONE, FAILED, RUNNING, WAITING = "done", "failed", "running", "waiting"
EXIT = {DONE: 0, FAILED: 1, WAITING: 3}
# A failure report's restart line: the prompt file it names and the flag that raises each brake.
RESTART_PROMPT = "restart-prompt.txt"
BRAKE_FLAGS = {"asks": "--max-asks", "deadline": "--max-minutes", "spawns": "--max-spawns", "claim-share": "--max-minutes or --max-spawns"}


def _shell_quote(value):
	"""Quote a value for PowerShell: single quotes, an inner quote doubled.

	A backslash or comma is quoted too: a POSIX parse drops a bare backslash, and PowerShell splits a bare comma into an array.
	"""
	text = str(value)
	return text if re.fullmatch(r"[\w@%+=:./-]+", text) else "'" + text.replace("'", "''") + "'"


# This skill's entry script, resolved from this file so a printed command names the installed copy.
RR_SCRIPT = Path(__file__).resolve().parent.parent / "rr.py"


def rr_command(*args):
	"""An `rr` command line that runs as printed: `uv run <this rr.py> <args>`, each part quoted for PowerShell."""
	return " ".join(["uv run", _shell_quote(RR_SCRIPT), *(str(a) for a in args)])


def resume_command(topic, state_root):
	"""The `resume` line for a topic, with its state root, so it runs as printed."""
	return rr_command("resume", "--topic", topic, "--state-root", _shell_quote(Path(state_root).expanduser().resolve()))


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


class BudgetSpent(AskBudgetExhausted):
	"""A hard brake fired in a gathering phase: the wall clock or the spawn cap (ADR 0052).

	Settled like the ask ceiling (open claims that meet the true rule after
	`verify.MIN_ROUNDS_TRUE` rounds stay `true`, the rest become `unchecked`), but
	at once: asks still waiting for a reply are abandoned, not waited on.
	"""

	def __init__(self, brake, detail=""):
		self.brake = brake
		self.count, self.max_asks, self.asks_by_role = 0, 0, {}
		Exception.__init__(self, f"run budget spent: {brake}" + (f" ({detail})" if detail else ""))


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
	def __init__(self, run_dir, state, handlers, clock=now, budget=None):
		self.run_dir = run_dir
		self.state = state
		self.handlers = handlers
		self.clock = clock
		# workspace.RunBudget, or None for no clock and no spawn cap (ADR 0052).
		self.budget = budget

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
		for stale in batches_dir.glob("*.batch.md"):
			try:
				stale.unlink()
			except OSError as err:
				print(f"warning: stale batch file kept {stale}: {err}", file=sys.stderr)
		store = askstore.AskStore(Path(asks[0]).parent if asks else self.run_dir, self.state.context.get("model"))
		view = store.sync()
		# parse ask heads
		grouped = {}
		order = []
		not_pending = set()
		for a in asks:
			p = Path(a)
			head = askstore.read_head(p)
			if head is None or not head["fresh"]:
				continue
			role, step = _safe_role(head["role"]), head["step"]
			rec = view.get(askstore.ask_name(p))
			if rec is not None and rec["status"] == askstore.ANSWERED:
				not_pending.add(a)
				continue
			grouped.setdefault(role, []).append((step, a, p))
			if role not in order:
				order.append(role)
		packed = [[(*it, role) for it in batch] for role in order for batch in _pack_by_load(role, sorted(grouped[role], key=lambda x: x[0]))]
		packed = self._fit_spawns(phase, packed)
		batch_lines = []
		assignment = {}
		for batch in packed:
			batch_id = _write_batch(batches_dir, batch, batch_lines)
			assignment.update({askstore.ask_name(p): batch_id for _s, _a, p, _r in batch})
		store.batched(assignment)
		if self.budget is not None:
			# Only a batch holding an ask never batched before is a new spawn: a wave
			# re-listed after a resume reuses the subagent it already paid for.
			fresh = sum(1 for batch in packed if any(not (view.get(askstore.ask_name(p)) or {}).get("batch") for _s, _a, p, _r in batch))
			if fresh:
				self.budget.spend(fresh)
		# A checking ask lives only in its batch file; the flat list stays non-checking.
		batched = {a for items in grouped.values() for _, a, _ in items}
		spawns = f"; spawns used {self.budget.spawns()}/{self.budget.max_spawns}" if self.budget is not None and self.budget.max_spawns is not None else ""
		loose = [a for a in asks if a not in batched and a not in not_pending]
		subagents = f"- Subagents: {len(batch_lines)} (one per batch file under `## batches`{spawns}); run at most {BATCH_CONCURRENCY} at a time, each on {BATCH_MODEL.capitalize()}\n" if batch_lines else ""
		if getattr(self, "_deferred", 0):
			subagents += f"- Deferred: {self._deferred} asks wait for the next wave (spawn cap; a batch never mixes roles)\n"
		(self.run_dir / "ASKS.md").write_text(
			f"# Run {st.run_id} waits on the agent\n\n- Phase: {phase}\n- Progress: {self._progress(asks)}\n{subagents}\nAnswer each ask below yourself (the loading agent). A `fresh subagent: yes` ask is not listed here: it appears only in its batch file under `## batches`, one fresh subagent per batch file that sees only that batch.\n\n" + "".join(f"- {a}\n" for a in loose) + ("\n## batches\n" + "\n".join(batch_lines) if batch_lines else ""),
			encoding="utf-8",
		)

	def _fit_spawns(self, phase, packed):
		"""Hold the wave to the batches the spawn cap still allows (ADR 0052).

		A gathering wave never reaches here with no slot left: the hand runner
		settles the run first. A gate wave that finds the cap spent still gets one
		batch, so the fail-closed gates can run; the overflow is recorded.

		A fold merges batches of one role only, never across roles: a mixed batch
		would have a verifier read in the extractor's context (ADR 0009). When the
		slots are fewer than the roles, the later roles wait for the next wave and
		are listed in `spawn_deferred`; their asks stay pending and are asked again.
		"""
		self._deferred = 0
		if self.budget is None or not packed:
			return packed
		slots = self.budget.slots(phase in CEILING_PHASES)
		if slots is None or len(packed) <= slots:
			return packed
		if slots == 0:
			self.state.context.setdefault("spawn_overflow", []).append({"phase": phase, "batches": 1})
			slots = 1
		by_role = {}
		for batch in packed:
			by_role.setdefault(batch[0][3], []).append(batch)
		kept = list(by_role)[:slots]
		deferred = [r for r in by_role if r not in kept]
		if deferred:
			self._deferred = sum(len(b) for r in deferred for b in by_role[r])
			self.state.context.setdefault("spawn_deferred", []).append({"phase": phase, "roles": deferred, "asks": self._deferred})
		# One slot per kept role, the rest to the roles holding the most batches.
		share = {r: 1 for r in kept}
		for r in sorted(kept, key=lambda r: -len(by_role[r]))[: slots - len(kept)]:
			share[r] += 1
		out = []
		for r in kept:
			items = [it for batch in by_role[r] for it in batch]
			n = min(share[r], len(by_role[r]))
			size = -(-len(items) // n)
			out += [items[i : i + size] for i in range(0, len(items), size)]
		return out

	def _progress(self, asks):
		budget = self.state.context.get("budget") or {}
		agents_dir = Path(asks[0]).parent if asks else None
		view = askstore.AskStore(agents_dir, write=False).sync() if agents_dir else {}
		steps_asked = len(askstore.gathering_steps(view))
		providers = self.state.context.get("providers")
		prov = f" · providers {','.join(providers)}" if providers else ""
		clock = f" · {self.budget.line()}" if self.budget is not None else ""
		aspects = (self.state.context.get("discover") or {}).get("claims_by_aspect")
		by_aspect = f" · claims_by_aspect {dict(sorted(aspects.items()))}" if aspects else ""
		unavailable = log_attempt.unavailable(ledger.load_attempts(self.run_dir / "attempts.jsonl"), self._claims(), self.state.context.get("failed_tasks"), self._sources())
		listed = f" · unavailable {len(unavailable)}" if unavailable else ""
		return f"claims {len(self._claims())}/{budget.get('max_claims', 'default')}{by_aspect} · asks {steps_asked}/{budget.get('max_asks', 'default')}{clock} · asks_by_role {askstore.by_role(view)} · asks_status {askstore.counts(view)}{listed}{prov}"

	def _sources(self):
		path = self.run_dir / "sources.yaml"
		return ledger.load_sources(path).get("sources") or [] if path.exists() else []

	def _claims(self):
		path = self.run_dir / "claims.yaml"
		if not path.exists():
			return []
		data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
		return data.get("claims") or []

	def _fail(self, phase, reason, problems):
		st = self.state
		st.status = FAILED
		st.failure = {
			"phase": phase,
			"reason": reason,
			"problems": [str(p) for p in problems],
		}
		body = "\n".join(f"- {p}" for p in st.failure["problems"]) or "- (none recorded)"
		brakes = st.context.get("brakes") or []
		braked = ""
		if brakes and phase not in ("live_check", "publish"):
			raise_flags = " or ".join(dict.fromkeys(BRAKE_FLAGS.get(b, "--max-minutes") for b in brakes))
			braked = f"Gathering stopped at a brake ({', '.join(brakes)}): resume cannot gather more. On the user's word, run {self.restart_command()} with a larger {raise_flags}; it replays every answered ask and keeps the clock.\n"
		(self.run_dir / "REPORT.md").write_text(
			f"# Run {st.run_id} failed\n\n- Topic: {st.topic}\n- Mode: {st.mode}\n- Phase: {phase}\n- Reason: {reason}\n\n## Problems\n\n{body}\n\n" + (f"The publish is live and its undo did not finish: run `{self.resume_command()}` to retry it. Do not start a new run.\n" if st.context.get("undo_problems") and not st.context.get("reverted") else (f"The publish was reverted: start a new run with {self.restart_command()}; answered replies are replayed.\n" if phase == "live_check" else f"Fix the cause, then `{self.resume_command()}` re-runs phase {phase}; the ledger and every answered ask are kept. Never edit run.yaml or the ledger by hand.\n")) + braked,
			encoding="utf-8",
		)

	def resume_command(self):
		"""The `resume` line a failure report names."""
		return resume_command(self.state.topic, self.run_dir.parent.parent)

	def restart_command(self):
		"""The `start --restart` line a failure report names, with every flag the topic's start set, so it runs as printed.

		The prompt goes to `RESTART_PROMPT` beside the report; `start` reads it before the wipe.
		"""
		st, ctx = self.state, self.state.context
		state_root = Path(self.run_dir.parent.parent).expanduser().resolve()
		prompt_file = self.run_dir / RESTART_PROMPT
		prompt_file.write_text(st.prompt or "", encoding="utf-8")
		budget = ctx.get("budget") or {}
		flags = [
			("--site-root", ctx.get("site_root")),
			("--site-url", ctx.get("site_url")),
			("--state-root", state_root),
			("--topic", st.topic),
			("--mode", ctx.get("mode_override") or st.mode),
			("--kind", ctx.get("course_kind")),
			("--subject", ctx.get("subject")),
			("--model", ctx.get("model")),
			("--providers", ",".join(ctx.get("providers") or [])),
		]
		# An unset --max-asks follows --max-claims, so only an explicit one is carried.
		flags += [(f"--{key.replace('_', '-')}", budget.get(key)) for key in workspace.BUDGET_KEYS if key != "max_asks" or ctx.get("max_asks_explicit")]
		parts = [rr_command("start"), *(f"{flag} {_shell_quote(value)}" for flag, value in flags if value not in (None, ""))]
		if ctx.get("allow_kind_downgrade"):
			parts.append("--allow-kind-downgrade")
		parts += ["--restart", f"--prompt-file {_shell_quote(prompt_file.expanduser().resolve())}"]
		return "`" + " ".join(parts) + "`"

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
	# A brake or a failed gate ends the wave, raised once the batch is read so what the other tasks did is not lost.
	stop = None
	retrying = {}  # the error of a task queued for its retry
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
				except (AskBudgetExhausted, GateFailed) as exc:
					stop = stop or exc
				except RateLimited:
					halve = True
					rl_tries[key] += 1
					if rl_tries[key] > max_rate_limit_retries:
						results[key] = TaskResult(False, error="rate limited", attempts=tries[key])
					else:
						queue.append(key)
				except Exception as exc:  # noqa: BLE001 - any task error is retried or recorded
					error = f"{type(exc).__name__}: {exc}"
					if tries[key] <= retries:
						queue.append(key)
						retrying[key] = error
					else:
						results[key] = TaskResult(False, attempts=tries[key], error=error)
			for fut in pending:
				key = futures[fut]
				if tries[key] <= retries:
					timed_out[key] = fut
					queue.append(key)
				else:
					results[key] = TaskResult(False, attempts=tries[key], error=f"timeout after {timeout}s (still running)")
		finally:
			pool.shutdown(wait=False, cancel_futures=True)
		if stop:
			for key, error in retrying.items():
				results.setdefault(key, TaskResult(False, attempts=tries[key], error=error))
			stop.results = results
			raise stop
		if halve:
			size = max(1, size // 2)
	return results, size


def note_failure(d, task, error):
	"""A wave task that raised is never dropped in silence (ADR 0050): said in the run output now, and on the run's `unavailable` list until a later try of it succeeds."""
	error = " ".join(str(error).split())
	d.state.context.setdefault("failed_tasks", {})[task] = error
	print(f"failed task: {task}: {error}", file=sys.stderr)


class NeedsAgent(Exception):
	"""AI steps the loading agent has not answered yet. The run waits; nothing is retried."""

	def __init__(self, asks):
		self.asks = list(dict.fromkeys(str(a) for a in asks))
		super().__init__(f"waiting on the agent for {len(self.asks)} step(s)")


def waiting(results):
	asks = [a for r in results.values() for a in (r.waiting or [])]
	return NeedsAgent(asks) if asks else None


def gather(items, fn):
	"""`fn(item)` for every item, going on past a NeedsAgent: whole waves.

	An independent ask never waits for another's answer. Returns (values, wait): the
	values of the calls that finished and one NeedsAgent naming every ask the others
	raised, or None. Only NeedsAgent is caught; a failure still stops the caller. A
	caller that must not act on a partial set raises `wait` before using `values`.
	"""
	values, asks = [], []
	for item in items:
		try:
			values.append(fn(item))
		except NeedsAgent as exc:
			asks += exc.asks
	return values, (NeedsAgent(asks) if asks else None)


def _safe_role(value):
	"""One path component for a role read from an ask head: no separator, no dot-only name."""
	name = re.sub(r"[^A-Za-z0-9_.-]", "_", value).strip("._")
	return name or "default"


# A reply is one fenced YAML block with nothing outside it (roles.md); the one-line
# page summary is a `summary:` key inside it, never a line before the fence.
WORKER_COMMON = "put a one-line `summary:` key inside the YAML stating what the page or search found; write nothing outside the one fenced YAML block; never script or template replies; if an ask cannot be answered, write `UNANSWERABLE: <reason>` as the first line of its reply instead."
WORKER_PROCEDURE = {
	"default": "read each source before answering; a source file listed under several asks is read once and answers each of them; an evidence ask lists several claims for one source: give one verdict row for every claim listed (`verdict: none` when the source says nothing about it); an independence ask lists several claims resting on one set of sources: give one verdict for every claim listed; never emit an empty list without reading; " + WORKER_COMMON,
	VERIFY_DISCOVERY: "each ask is one verification round for one claim: search with only the surfaces the ask lists, save each page's text in the sources dir it names (a page the ask lists as already read is cited by its url alone, never fetched or saved again), and report every attempt; the round must add a source from a publisher not already on the claim (the ask lists them), so never return the claim's own pages; when no such source turns up, return `sources: []` with your attempts; " + WORKER_COMMON,
}


def _write_batch(batches_dir, batch, batch_lines):
	roles = list(dict.fromkeys(_safe_role(r) for *_x, r in batch))
	label = roles[0] if len(roles) == 1 else "mixed"
	names = "".join(f"{s}|{a}" for s, a, _p, _r in batch)
	h = hashlib.sha256(names.encode()).hexdigest()[:8]
	path = batches_dir / f"{label}-{h}.batch.md"
	if path.resolve().parent != batches_dir.resolve():
		raise ValueError(f"batch path escapes {batches_dir}: {path}")
	lines = [f"# Batch {label} ({len(batch)} asks)\n"]
	for step, ask, pp, role in batch:
		reply = str(ask).replace(".ask.md", ".reply.md")
		lines.append(f"- ask: {ask}")
		lines.append(f"  reply: {reply}")
		if len(roles) > 1:
			lines.append(f"  role: {role}")
		for f in _attached(ask):
			lines.append(f"  source file: {f}")
	for role in roles:
		lead = "Worker procedure" if len(roles) == 1 else f"Worker procedure ({role} asks)"
		lines.append(f"\n{lead}: {WORKER_PROCEDURE.get(role, WORKER_PROCEDURE['default'])}")
	path.write_text("\n".join(lines) + "\n", encoding="utf-8")
	batch_lines.append(str(path))
	return path.name.removesuffix(".batch.md")


BATCH_LOAD_BYTES = {"default": 250000, "verifier": 60000, "challenger": 60000}
SOLO_ROLES = frozenset({"media"})


def _attached(ask):
	head = askstore.read_head(ask)
	return head["files"] if head else []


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


# Attached-file hashes keyed by (path, mtime, size): a replayed ask re-reads no source file.
_CONTENT_HASHES = {}


def _with_digest(directory, digest, suffix):
	"""The files in `directory` named `*-<digest><suffix>`, sorted, from one listing (a glob's matches, without its cost)."""
	tail = os.path.normcase(f"-{digest}{suffix}")
	try:
		names = os.listdir(directory)
	except OSError:
		return []
	return sorted(directory / n for n in names if os.path.normcase(n).endswith(tail))


class HandRunner:
	"""Hands every AI step to the agent that loaded the skill; the skill never calls a model.

	A step's prompt goes to `<dir>/<step>-<hash>.ask.md`; the agent writes the reply beside it as
	`.reply.md` and resumes the run. The hash covers role, prompt and attached files, so a changed
	payload asks again instead of reusing a stale reply. Checking roles are marked for a fresh subagent.

	`max_asks` caps steps asked by the gathering phases, counted from `asks.jsonl`
	(`scripts/asks.py`, synced from the ask and reply files before every count): a
	step counts when its name starts with `ingest.`, `discover.`, `extract.`,
	`verify.`, `aspects.` or `fetch.`. Rows of one step under different digests
	count once, and an ask that already exists is not new. At the limit a run with
	unanswered gathering asks waits for those replies and writes no new ask; once
	every gathering ask has its reply it raises `AskBudgetExhausted`. The phase
	layer clears `max_asks` for every other phase.
	"""

	def __init__(self, dir, checking=(), max_asks=None, model=None, budget=None, replies=None):
		self.dir = Path(dir)
		self.checking = set(checking)
		self.max_asks = max_asks
		self.store = askstore.AskStore(self.dir, model)
		# workspace.RunBudget; its brakes apply while `gathering` is set (ADR 0052).
		self.budget = budget
		self.gathering = False
		self.phase = None
		# Replies kept by `start --restart` (`<topic>/replies/`), replayed by name.
		self.replies = Path(replies) if replies else None

	def _ask_count(self):
		return len(askstore.gathering_steps(self.store.sync()))

	def asks_by_role(self):
		return askstore.by_role(self.store.sync())

	@staticmethod
	def _answered(path):
		from .agents import Unanswerable, unanswerable

		text = path.read_text(encoding="utf-8")
		reason = unanswerable(text)
		if reason is not None:
			raise Unanswerable(reason)
		return text

	@staticmethod
	def _content(path):
		"""An attached file's content hash, computed once per file version in this process."""
		try:
			st = Path(path).stat()
			key = (str(path), st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
			if key in _CONTENT_HASHES:
				return _CONTENT_HASHES[key]
			digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
			# A file changed within the clock's resolution could keep its stamps: hash it again next time.
			if time.time_ns() - st.st_mtime_ns > 2_000_000_000:
				_CONTENT_HASHES[key] = digest
			return digest
		except OSError:
			return str(path)

	def _replay(self, name, digest, reply):
		"""A reply kept by `start --restart` for the same payload (ADR 0052).

		Same step name first; else any kept reply with the same digest, since a
		restart can renumber the sources and claims that step names carry.
		"""
		if self.replies is None:
			return False
		kept = self.replies / f"{name}.reply.md"
		if not kept.is_file():
			kept = next(iter(_with_digest(self.replies, digest, ".reply.md")), None)
		if kept is None:
			return False
		self.dir.mkdir(parents=True, exist_ok=True)
		reply.write_bytes(kept.read_bytes())
		return True

	def _by_name(self, base):
		"""The newest reply to the step `base`, whatever its digest."""
		found = [p for p in self.dir.glob("*.reply.md") if re.fullmatch(rf"{re.escape(base)}-[0-9a-f]{{10}}\.reply\.md", p.name)]
		return max(found, key=lambda p: p.stat().st_mtime, default=None)

	def run(self, role, prompt, step="", context=None):
		files = [str(f) for f in (context or {}).get("files", ())]
		# The digest covers attached files by content, not path: a restart that
		# renumbers sources still finds the same ask (ADR 0052).
		digest = hashlib.sha256("\0".join([role, prompt, *map(self._content, files)]).encode("utf-8")).hexdigest()[:10]
		base = re.sub(r"[^A-Za-z0-9_.-]", "_", step) or "step"
		name = f"{base}-{digest}"
		reply = self.dir / f"{name}.reply.md"
		if reply.exists() or self._replay(name, digest, reply):
			self.store.answered(name, reply)
			return self._answered(reply)
		# A reply written before content digests (path digest) still answers its ask.
		legacy = self.dir / f"{base}-{hashlib.sha256(chr(0).join([role, prompt, *files]).encode('utf-8')).hexdigest()[:10]}.reply.md"
		if files and legacy.exists():
			self.store.answered(askstore.ask_name(legacy), legacy)
			return self._answered(legacy)
		# A run made before claims asks stated a maximum holds replies to other words: the step name finds them.
		if (context or {}).get("by_name") and (old := self._by_name(base)):
			self.store.answered(askstore.ask_name(old), old)
			return self._answered(old)
		if self.gathering and self.budget is not None:
			if self.budget.expired():
				raise BudgetSpent("deadline", f"{self.budget.max_minutes} minutes")
			if role in self.checking and self.budget.slots(True) == 0:
				raise BudgetSpent("spawns", f"{self.budget.spawns()} of {self.budget.max_spawns} batches, gate batches kept")
			if self.phase in CLAIM_PHASES and self.budget.claim_share_spent():
				raise BudgetSpent("claim-share", "discovery used half the clock or batches")
		# The digest covers role, prompt and files, so an identical ask under a
		# different step name reuses this reply instead of asking twice (ADR 0037).
		twins = _with_digest(self.dir, digest, ".reply.md")
		if twins:
			return self._answered(twins[0])
		ask = self.dir / f"{name}.ask.md"
		if not ask.exists():
			# Same content already asked under another step name: wait for that ask.
			twins = _with_digest(self.dir, digest, ".ask.md")
			if twins:
				self.store.asked(askstore.ask_name(twins[0]), role, bump=False)
				raise NeedsAgent([twins[0]])
			view = self.store.sync()
			steps = askstore.gathering_steps(view)
			existing = len(steps)
			if self.max_asks is not None and existing >= self.max_asks and askstore.ceiling_key(askstore.step_name(ask)) not in steps:
				pending = [str(self.dir / f"{n}.ask.md") for n in askstore.pending(view, gathering=True)]
				if pending:
					# Use the answers already asked for before declaring the budget spent.
					raise NeedsAgent(pending)
				raise AskBudgetExhausted(existing, self.max_asks, self.asks_by_role())
		self.dir.mkdir(parents=True, exist_ok=True)
		self.store.asked(name, role)
		attached = "".join(f"- {f}\n" for f in files)
		text = f"role: {role}\nstep: {step}\nfresh subagent: {'yes' if role in self.checking else 'no'}\nreply file: {reply}\n" + (f"attached files:\n{attached}" if files else "") + f"\n---\n\n{prompt}\n"
		if not ask.exists() or ask.read_text(encoding="utf-8") != text:
			ask.write_text(text, encoding="utf-8")
		raise NeedsAgent([ask])

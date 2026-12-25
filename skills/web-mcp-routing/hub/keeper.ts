// The keeper: one short check, which the scheduled task (task.ps1) runs at log on and every minute. Run it with
// `bun keeper.ts <installed folder>`; without one, the folder it is in counts as installed.
//
// The Hub and the keeper in charge run from copies of the installed files (copies.ts). Installed files that differ, and
// are the same at two checks in a row, are copied and their Hub is tried on a spare port. It takes over once no call
// runs, and is undone when it ends three times in its first ten minutes. After those their keeper takes over too.
import { existsSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { copyIn, hubOf, inCharge, keeperOf, prune, putInCharge, versionAt } from "./copies";
import { folder, log, logFile } from "./log";
import { notify } from "./notify";
import { says } from "./says";
import { config } from "./settings";
import { COMMAND_MS, holderOf, isRunning, loggedOnAt, processOf } from "./windows";

/** What the check address says. */
type Answer = { name: string; version: string; calls?: number; faults: { service: string; file: string }[] };

/** The Hub on record, which the keeper started or has taken on record: `at` when, by the keeper's clock, and `started`
 *  its start time as Windows knows the process. */
type HubRecord = { pid: number; at: number; started?: string };

/** What one check keeps for the next. */
type State = {
	/** No other process is ever stopped. */
	hub?: HubRecord;
	/** When a check last got no answer from it. */
	missedAt?: number;
	/** The other program on the port that the owner has been told of. */
	named?: string;
	/** The process of which the owner has been told, once, that the keeper can do nothing about it. */
	toldOf?: number;
	/** When the Hub ended by itself or was replaced; what is older than ten minutes is dropped at the next time. */
	crashes?: number[];
	/** When the owner was last told that it keeps crashing. */
	crashNoticeAt?: number;
	/** The keys files at fault at the last check, and whether the owner has been told of each. */
	faults?: Record<string, "seen" | "told">;
	/** The last line logged about the port or an unprovable Hub, and the last failure: each is written once, also while
	 *  the notification about it cannot be shown. */
	logged?: string;
	failed?: string;
	/** The version of the copy the Hub is run from. */
	runs?: string;
	/** Installed files that differ from that copy, as the last check saw them. */
	seen?: string;
	/** A version whose Hub has answered on trial and waits until no call runs. */
	ready?: string;
	/** Since a swap, until the new Hub has run for ten minutes: when it was, the last good version, and how often the
	 *  new Hub has ended. */
	fresh?: { since: number; good: string; ends: number };
	/** Versions whose Hub did not answer or kept ending, which are not tried again. */
	rejected?: string[];
	/** The version whose keeper failed when it was to take over, which is not tried again. */
	failedKeeper?: string;
	/** What the owner is still to be told about an update. */
	news?: string;
};

/** Two checks without an answer count as two in a row only when less than this apart. */
const MISS_MS = 3 * 60_000;
/** Three crashes within ten minutes are worth a notification, at most one an hour, and undo an update that has had no
 *  ten minutes yet. */
const CRASHES = 3;
const CRASH_SPAN_MS = 10 * 60_000;
const CRASH_NOTICE_MS = 60 * 60_000;

/** Whether what a file holds is a state: a damaged one must not stop every check after it. */
function isState(saved: unknown): saved is State {
	const record = (value: unknown): value is Record<string, unknown> =>
		typeof value === "object" && value !== null && !Array.isArray(value);
	const absentOr = (value: unknown, fits: (value: unknown) => boolean) => value === undefined || fits(value);
	const number = (value: unknown) => typeof value === "number";
	const text = (value: unknown) => typeof value === "string";
	if (!record(saved)) return false;
	const { hub, missedAt, named, toldOf, crashes, crashNoticeAt, faults, logged, failed } = saved;
	const { runs, seen, ready, fresh, rejected, failedKeeper, news } = saved;
	// The process number goes into a command, and that process may be stopped.
	const hubFits = (value: unknown) =>
		record(value) && Number.isInteger(value.pid) && number(value.at) && absentOr(value.started, text);
	const freshFits = (value: unknown) =>
		record(value) && number(value.since) && text(value.good) && number(value.ends);
	return absentOr(hub, hubFits)
		&& [missedAt, toldOf, crashNoticeAt].every((value) => absentOr(value, number))
		&& [named, logged, failed, runs, seen, ready, failedKeeper, news].every((value) => absentOr(value, text))
		&& absentOr(crashes, (value) => Array.isArray(value) && value.every(number))
		&& absentOr(fresh, freshFits)
		&& absentOr(rejected, (value) => Array.isArray(value) && value.every(text))
		&& absentOr(
			faults,
			(value) => record(value) && Object.values(value).every((v) => v === "seen" || v === "told"),
		);
}

const stateFile = join(folder, "keeper.json");
let state: State = load();
function load(): State {
	try {
		const saved = JSON.parse(readFileSync(stateFile, "utf8"));
		if (isState(saved)) return saved;
		throw new Error("not a state");
	} catch (error) {
		if ((error as { code?: string }).code !== "ENOENT") log("keeper: its state could not be read, started over");
		return {};
	}
}
let unsaved = false;
/** A state that cannot be written, as on a full disk, must not keep the Hub down: the check goes on, so a missing Hub
 *  is still started. What needs the check before it, as replacing a frozen Hub does, waits until the state can be
 *  written again. False when it was not written. */
function save(): boolean {
	try {
		writeFileSync(`${stateFile}.tmp`, JSON.stringify(state));
		renameSync(`${stateFile}.tmp`, stateFile);
		return true;
	} catch (error) {
		if (!unsaved) log(`keeper: cannot write its state: ${(error as Error).message}`);
		unsaved = true;
		return false;
	}
}

/** Shows a notification, and only then notes the owner as told. What cannot be noted would show again at every check,
 *  so it waits until the state can be written. It shows again only if writing fails right after it was shown. */
async function tell(notice: string, note: () => void) {
	if (!save()) return;
	await notify(notice);
	note();
	save();
}

/** Whether `at` lies less than `span` before now. A time after now, from before the clock was set back, does not. */
const within = (at: number | undefined, span: number, now: number) => at !== undefined && at <= now && now - at < span;

/** What the check address answers, or nothing when the answer is no Hub's or none comes in time. */
async function ask(url = `http://127.0.0.1:${config.port}`): Promise<Answer | undefined> {
	try {
		const r = await fetch(`${url}/check`, {
			signal: AbortSignal.timeout(config.checkMs),
			// Bun sends even a loopback address to a proxy named in the environment. Its types leave `false` out.
			proxy: false,
		} as object);
		const answer = (await r.json()) as Answer;
		return answer.name === "web-data-hub" && Array.isArray(answer.faults) ? answer : undefined;
	} catch {
		return undefined;
	}
}

function start(now: number) {
	// Detached, so that it outlives this check; no window, and no hold on the folder it runs from.
	const child = Bun.spawn([process.execPath, config.script ?? hubOf(state.runs!)], {
		cwd: folder,
		// Bun lets 256 requests of a process be under way at once, and each app's listening stream is one: tool calls
		// would wait behind them while the check address still answers.
		// https://bun.com/docs/runtime/networking/fetch
		env: { ...process.env, BUN_CONFIG_MAX_HTTP_REQUESTS: "2000" },
		detached: true,
		stdio: ["ignore", "ignore", "ignore"],
		windowsHide: true,
	});
	child.unref();
	log(`keeper: started the Hub, process ${child.pid}`);
	state.hub = { pid: child.pid, at: now };
	save(); // at once: a Hub that is not on record could never be replaced
	noteStartTime(state.hub);
}

/** The start time, with the number, is what proves later that a process is this Hub. */
function noteStartTime(hub: HubRecord) {
	hub.started = processOf(hub.pid)?.started;
	save();
}

/** Whether the Hub on record may still be running. Without a start time, any process with its number passes. */
function stillThere({ pid, started }: HubRecord): boolean {
	if (!isRunning(pid)) return false;
	if (!started) return true;
	const found = processOf(pid);
	// Taken for ended, a frozen Hub would be off the record and never replaced: look again at the next check.
	if (found && !found.started) throw new Error(`the start time of process ${pid} could not be read`);
	return found?.started === started;
}

const recentCrashes = (now: number) => (state.crashes ?? []).filter((at) => within(at, CRASH_SPAN_MS, now));

/** Forget the Hub on record, so that the next step, or the next check, starts one. */
function forget() {
	delete state.hub;
	delete state.missedAt;
	save();
}

/** The logon time only tells one end from another: a reading that fails must not leave the Hub down. */
function logonTime() {
	try {
		return loggedOnAt();
	} catch (error) {
		log(`keeper: the logon time could not be read: ${(error as Error).message.split(/\r?\n/)[0]}`);
		return undefined;
	}
}

/** The Hub ended by itself or was replaced. Three such ends in the ten minutes after a swap undo the swap. */
function died(now: number) {
	state.crashes = [...recentCrashes(now), now];
	const { fresh, runs } = state;
	if (!fresh || !within(fresh.since, CRASH_SPAN_MS, now) || ++fresh.ends < CRASHES) return;
	log(`keeper: version ${runs} ended three times and is undone: back to ${fresh.good}`);
	(state.rejected ??= []).push(runs!);
	state.news = says.updateCrashed(runs!, logFile);
	state.runs = fresh.good;
	// These ends were the undone version's: no notification that the Hub keeps crashing.
	state.crashes = state.crashes.filter((at) => at < fresh.since);
	delete state.fresh;
}

/** The Hub on record is gone, and the keeper did not stop it. */
function ended({ pid, at }: HubRecord, now: number) {
	// Logging off and restarting the PC end it too, and are no crash.
	const logonAt = logonTime();
	// A logon after now, by a clock that has since been set back, tells nothing.
	if (logonAt !== undefined && logonAt <= now && at < logonAt) {
		log(`keeper: the Hub, process ${pid}, ended with an earlier logon`);
	} else {
		log(`keeper: the Hub, process ${pid}, ended`);
		died(now);
	}
	forget();
}

/** Stops a process that is proven to be the Hub. */
async function stop(pid: number) {
	process.kill(pid);
	// Its port is free only once it has gone.
	for (let i = 0; i < 100 && isRunning(pid); i++) await Bun.sleep(50);
	if (isRunning(pid)) throw new Error(`the Hub, process ${pid}, could not be stopped`);
}

async function replace(pid: number, now: number) {
	await stop(pid);
	log(`keeper: replaced the Hub, process ${pid}, which gave no answer at two checks in a row`);
	died(now);
	forget();
	start(now);
}

async function tellOfCrashes(now: number) {
	const { length } = recentCrashes(now);
	if (length < CRASHES || within(state.crashNoticeAt, CRASH_NOTICE_MS, now)) return;
	await tell(says.keepsCrashing(length, logFile), () => (state.crashNoticeAt = now));
}

function logOnce(line: string) {
	if (state.logged === line) return;
	log(line);
	state.logged = line;
	save();
}

/** The keeper can do nothing about this process: the owner is told once of its number. */
async function tellOfProcess(pid: number, line: string, notice: string) {
	if (state.toldOf === pid) return;
	logOnce(line);
	await tell(notice, () => (state.toldOf = pid));
}

/** Another program has the port: it is named once, and left alone. */
async function tellOfForeign(pid: number) {
	const program = processOf(pid)?.name;
	const notice = says.portHeld(config.port, program, pid);
	if (!program) {
		const line = `keeper: port ${config.port} is held by process ${pid}, which cannot be named`;
		// One that has ended since the port was read cannot be named either, so the first check only logs it.
		if (state.logged !== line) return logOnce(line);
		return tellOfProcess(pid, line, notice);
	}
	if (program === state.named) return;
	logOnce(`keeper: port ${config.port} is held by another program: ${program} (process ${pid})`);
	await tell(notice, () => (state.named = program));
}

/** By all the keeper knows this is its Hub, frozen, but it cannot prove it: only the owner can end it. */
const tellOfStuck = (pid: number) =>
	tellOfProcess(
		pid,
		`keeper: process ${pid} cannot be proven to be the Hub, and is left as it is`,
		says.frozenUnproven(pid),
	);

/** A fault is told once, when two checks in a row have seen it: one check alone may catch a file half saved. */
async function tellOfFaults(faults: Answer["faults"]) {
	const known = state.faults ?? {};
	state.faults = Object.fromEntries(faults.map(({ file }) => [file, known[file] ?? "seen"]));
	save();
	for (const { service, file } of faults) {
		if (known[file] !== "seen") continue;
		await tell(says.keysFault(service, file), () => (state.faults![file] = "told"));
	}
}

/** A check without an answer breaks the row: only what was already told is still known. */
function forgetSeenFaults() {
	state.faults = Object.fromEntries(Object.entries(state.faults ?? {}).filter(([, known]) => known === "told"));
	save();
}

/** A Hub that answers and is not on record, as when the keeper's state was lost, is taken on record, so that it is
 *  replaced when it freezes. The name in its answer is only a claim, and what is on record may be stopped: the process
 *  on the port must also run this bun, as every Hub that a keeper starts does. */
function takeOnRecord(now: number) {
	const pid = holderOf(config.port);
	const found = pid ? processOf(pid) : undefined;
	if (!pid || !found?.started || !found.sameProgram) return;
	log(`keeper: the Hub that answers, process ${pid}, is now on record`);
	state.hub = { pid, at: now, started: found.started };
	save();
}

async function answered(faults: Answer["faults"], now: number) {
	delete state.missedAt;
	delete state.named;
	delete state.toldOf;
	delete state.logged;
	// Saved before any notification, so that one that fails does not undo what this check saw.
	save();
	const { hub } = state;
	if (hub) {
		// Reading who holds the port is quick, and asking for a start time, which starts PowerShell, is not. So a Hub
		// started by hand that has got the very number on record passes for it here, and is left alone if it freezes.
		// Another Hub may be the one that answered.
		const holds = holderOf(config.port) === hub.pid;
		if (!holds && !stillThere(hub)) ended(hub, now);
		else if (holds && !hub.started) noteStartTime(hub);
	}
	if (!state.hub) takeOnRecord(now);
	await tellOfFaults(faults);
}

/** The check of the Hub on the port, which starts or replaces it. Returns the answer when there was one. */
async function check(now: number): Promise<Answer | undefined> {
	const answer = await ask();
	if (answer) {
		await answered(answer.faults, now);
		return answer;
	}
	forgetSeenFaults();
	if (state.hub && !stillThere(state.hub)) ended(state.hub, now);
	const holder = holderOf(config.port);
	if (holder && holder !== state.hub?.pid) {
		await tellOfForeign(holder);
		return;
	}
	if (!holder && (state.named || state.logged)) {
		delete state.named;
		delete state.logged;
		save();
	}
	// Nothing listens, so a Hub without a start time on record is taken to have gone: what has its number is left alone.
	if (!holder && state.hub && !state.hub.started) ended(state.hub, now);
	if (!state.hub) {
		start(now);
		return;
	}
	const { pid, started } = state.hub;
	// The PC may have slept between two checks, so a miss long ago does not count.
	const second = within(state.missedAt, MISS_MS, now);
	// Without its start time a process cannot be proven to be the Hub, so it is never stopped.
	if (second && started) {
		await replace(pid, now);
		return;
	}
	if (!second) log(`keeper: the Hub, process ${pid}, gave no answer`);
	state.missedAt = now;
	save();
	if (second) await tellOfStuck(pid);
}

/** The installed folder, which the scheduled task names. */
const installed = process.argv[2] ?? import.meta.dir;

/** The copy the Hub is run from: the one on record, or else the one whose keeper is in charge, or else, at the first
 *  check, a new copy of the installed files. */
function findCopy(): string {
	const found = [state.runs, ...inCharge()].find((version) => version && existsSync(hubOf(version)));
	if (found) return (state.runs = found);
	const version = versionAt(installed);
	if (!version || !copyIn(installed, version)) throw new Error(`no Hub can be copied from ${installed}`);
	return (state.runs = version);
}

/** Whether the Hub of this copy answers as itself on a spare port, where it writes nothing, in time. */
async function answersOnTrial(version: string): Promise<boolean> {
	log(`keeper: trying version ${version} on a spare port`);
	const hub = Bun.spawn([process.execPath, hubOf(version)], {
		cwd: folder,
		env: { ...process.env, HUB_PORT: "0", HUB_TRIAL: "1" },
		// It ends when its input does, so it does not outlive a keeper that is cut off.
		stdin: "pipe",
		stdout: "pipe",
		stderr: "ignore",
		windowsHide: true,
	});
	// Ending it ends whatever is waited for below.
	const late = setTimeout(() => hub.kill(), config.answerMs);
	try {
		let printed = "";
		for await (const chunk of hub.stdout) {
			printed += new TextDecoder().decode(chunk);
			const url = printed.match(/(http:\S+)\r?\n/)?.[1];
			if (url) return (await ask(url))?.version === version;
		}
		return false;
	} finally {
		clearTimeout(late);
		hub.kill();
		await hub.exited;
	}
}

/** Stops the Hub and starts that of this version, unless a call may be running. */
async function swap(version: string, now: number) {
	const { hub } = state;
	const holder = holderOf(config.port);
	// What listens must be the Hub on record, and say that no call runs. A frozen one is left to the check.
	if (holder && (holder !== hub?.pid || (await ask())?.calls !== 0)) return;
	if (hub && stillThere(hub)) {
		if (!hub.started) return; // not proven to be the Hub, so never stopped
		await stop(hub.pid);
	}
	log(`keeper: swapping the Hub to version ${version}`);
	// A version that has not had its ten minutes is no good one to go back to: the one before it stays.
	const good = state.fresh?.good ?? state.runs!;
	state.fresh = version === good ? undefined : { since: now, good, ends: 0 };
	state.runs = version;
	delete state.ready;
	delete state.seen;
	forget();
	start(now);
}

/** Tries the installed files once they have been the same at two checks in a row, and swaps the Hub to them. */
async function update(now: number) {
	const version = versionAt(installed);
	if (!version || version === state.runs || state.rejected?.includes(version)) {
		delete state.seen;
		delete state.ready;
		return;
	}
	if (state.ready !== version) {
		delete state.ready;
		// A half-finished install differs from one check to the next.
		if (state.seen !== version) {
			state.seen = version;
			return;
		}
		if (!copyIn(installed, version)) return;
		if (!(await answersOnTrial(version))) {
			log(`keeper: version ${version} did not answer on the spare port, and is not used`);
			(state.rejected ??= []).push(version);
			state.news = says.updateSilent(version, logFile);
			return;
		}
		state.ready = version;
		save();
	}
	await swap(version, now);
}

/** Once the new Hub has run for ten minutes, its keeper takes over. It makes one check first, and the old keeper stays in
 *  charge when that fails. */
function handOver(answer: Answer | undefined, now: number) {
	const { runs, fresh } = state;
	if (!runs || answer?.version !== runs) return;
	if (fresh) {
		if (now - fresh.since < CRASH_SPAN_MS) return;
		delete state.fresh;
	}
	const [keeper] = inCharge();
	if (keeper === runs || state.failedKeeper === runs) return;
	save(); // first: the new keeper reads the state and writes it
	const { exitCode } = Bun.spawnSync([process.execPath, keeperOf(runs), installed], {
		// One that is only proving itself neither updates nor hands over.
		env: { ...process.env, HUB_PROVING: "1" },
		stdio: ["ignore", "ignore", "ignore"],
		windowsHide: true,
		timeout: 2 * COMMAND_MS,
	});
	state = load();
	if (exitCode === 0) {
		log(`keeper: the keeper of version ${runs} is now in charge`);
		putInCharge(runs, keeper);
		return;
	}
	log(`keeper: the keeper of version ${runs} failed, and the old one stays in charge`);
	state.failedKeeper = runs;
	state.news = says.keeperFailed(runs, logFile);
}

try {
	const copy = findCopy();
	if (!inCharge().length) putInCharge(copy);
	const answer = await check(config.now);
	// After the check, so that a new Hub does not wait for the notification.
	await tellOfCrashes(config.now);
	if (!config.proving) {
		await update(config.now);
		handOver(answer, config.now);
		if (state.news) await tell(state.news, () => delete state.news);
		prune([state.runs, state.fresh?.good, state.ready, ...inCharge()]);
	}
	delete state.failed;
	save();
} catch (error) {
	// The task's window is hidden: without this line a keeper that always fails would say nothing.
	const { message } = error as Error;
	if (state.failed !== message) log(`keeper: failed: ${message}`);
	state.failed = message;
	save();
	process.exit(1);
}

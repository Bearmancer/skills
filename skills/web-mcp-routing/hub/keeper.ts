// The keeper: one short check, which the scheduled task (task.ps1) runs at log on and every minute. Run it with
// `bun keeper.ts`.
import { readFileSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { folder, log, logFile } from "./log";
import { notify } from "./notify";
import { says } from "./says";
import { config } from "./settings";
import { holderOf, isRunning, loggedOnAt, processOf } from "./windows";

type Answer = { name: string; faults: { service: string; file: string }[] };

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
};

/** Two checks without an answer count as two in a row only when less than this apart. */
const MISS_MS = 3 * 60_000;
/** Three crashes within ten minutes are worth a notification, at most one an hour. */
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
	// The process number goes into a command, and that process may be stopped.
	const hubFits = (value: unknown) =>
		record(value) && Number.isInteger(value.pid) && number(value.at) && absentOr(value.started, text);
	return absentOr(hub, hubFits)
		&& [missedAt, toldOf, crashNoticeAt].every((value) => absentOr(value, number))
		&& [named, logged, failed].every((value) => absentOr(value, text))
		&& absentOr(crashes, (value) => Array.isArray(value) && value.every(number))
		&& absentOr(
			faults,
			(value) => record(value) && Object.values(value).every((v) => v === "seen" || v === "told"),
		);
}

const stateFile = join(folder, "keeper.json");
const state: State = load();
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
async function ask(): Promise<Answer | undefined> {
	try {
		const r = await fetch(`http://127.0.0.1:${config.port}/check`, {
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
	const child = Bun.spawn([process.execPath, config.script], {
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

/** The Hub on record is gone, and the keeper did not stop it. */
function ended({ pid, at }: HubRecord, now: number) {
	// Logging off and restarting the PC end it too, and are no crash.
	const logonAt = logonTime();
	// A logon after now, by a clock that has since been set back, tells nothing.
	if (logonAt !== undefined && logonAt <= now && at < logonAt) {
		log(`keeper: the Hub, process ${pid}, ended with an earlier logon`);
	} else {
		log(`keeper: the Hub, process ${pid}, ended`);
		state.crashes = [...recentCrashes(now), now];
	}
	forget();
}

async function replace(pid: number, now: number) {
	process.kill(pid);
	// Its port is free only once it has gone.
	for (let i = 0; i < 100 && isRunning(pid); i++) await Bun.sleep(50);
	if (isRunning(pid)) throw new Error(`the Hub, process ${pid}, could not be stopped`);
	log(`keeper: replaced the Hub, process ${pid}, which gave no answer at two checks in a row`);
	state.crashes = [...recentCrashes(now), now];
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

async function check(now: number) {
	const answer = await ask();
	if (answer) return answered(answer.faults, now);
	forgetSeenFaults();
	if (state.hub && !stillThere(state.hub)) ended(state.hub, now);
	const holder = holderOf(config.port);
	if (holder && holder !== state.hub?.pid) return tellOfForeign(holder);
	if (!holder && (state.named || state.logged)) {
		delete state.named;
		delete state.logged;
		save();
	}
	// Nothing listens, so a Hub without a start time on record is taken to have gone: what has its number is left alone.
	if (!holder && state.hub && !state.hub.started) ended(state.hub, now);
	if (!state.hub) return start(now);
	const { pid, started } = state.hub;
	// The PC may have slept between two checks, so a miss long ago does not count.
	const second = within(state.missedAt, MISS_MS, now);
	// Without its start time a process cannot be proven to be the Hub, so it is never stopped.
	if (second && started) return replace(pid, now);
	if (!second) log(`keeper: the Hub, process ${pid}, gave no answer`);
	state.missedAt = now;
	save();
	if (second) await tellOfStuck(pid);
}

try {
	await check(config.now);
	// After the check, so that a new Hub does not wait for the notification.
	await tellOfCrashes(config.now);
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

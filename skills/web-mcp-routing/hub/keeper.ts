// The keeper: one short check, which the scheduled task (task.ps1) runs at log on and every minute. Run it with
// `bun keeper.ts`.
import { readFileSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { folder, log, logFile } from "./log";
import { notify } from "./notify";
import { says } from "./says";
import { config } from "./settings";
import { holderOf, running } from "./windows";

type Answer = { name: string; faults: { service: string; file: string }[] };

/** What one check keeps for the next. */
type State = {
	/** The Hub the keeper started. No other process is ever stopped. */
	hub?: { pid: number; started?: string };
	/** When a check last got no answer from it. */
	missedAt?: number;
	/** The other program on the port that the owner has been told of. */
	named?: string;
	/** When the Hub ended by itself or was replaced, for the last ten minutes. */
	crashes?: number[];
	/** When the owner was last told that it keeps crashing. */
	crashNoticeAt?: number;
	/** The keys files at fault at the last check, and whether the owner has been told of each. */
	faults?: Record<string, "seen" | "told">;
};

/** Two checks without an answer count as two in a row only when less than this apart. */
const MISS_MS = 3 * 60_000;
/** Three crashes within ten minutes are worth a notification, at most one an hour. */
const CRASHES = 3;
const CRASH_SPAN_MS = 10 * 60_000;
const CRASH_NOTICE_MS = 60 * 60_000;

const stateFile = join(folder, "keeper.json");
const state: State = load();
function load(): State {
	try {
		return JSON.parse(readFileSync(stateFile, "utf8"));
	} catch (error) {
		if ((error as { code?: string }).code !== "ENOENT") log("keeper: its state could not be read, started over");
		return {};
	}
}
function save() {
	writeFileSync(`${stateFile}.tmp`, JSON.stringify(state));
	renameSync(`${stateFile}.tmp`, stateFile);
}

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

function start() {
	// Detached, so that it outlives this check; no window, and no hold on the folder it runs from.
	const hub = Bun.spawn([process.execPath, config.script], {
		cwd: folder,
		detached: true,
		stdio: ["ignore", "ignore", "ignore"],
		windowsHide: true,
	});
	hub.unref();
	log(`keeper: started the Hub, process ${hub.pid}`);
	state.hub = { pid: hub.pid };
	save(); // at once: a Hub that is not on record could never be replaced
	state.hub.started = running(hub.pid)?.started;
	save();
}

function isRunning(pid: number) {
	try {
		return process.kill(pid, 0);
	} catch {
		return false;
	}
}

/** Whether the Hub on record is still running, and is the same process. Only a number in use costs a look at it. */
const alive = ({ pid, started }: NonNullable<State["hub"]>) =>
	!!started && isRunning(pid) && running(pid)?.started === started;

const recent = (now: number) => (state.crashes ?? []).filter((at) => now - at < CRASH_SPAN_MS);

/** The Hub on record is gone: it ended by itself, or was replaced. */
function crashed(now: number) {
	state.crashes = [...recent(now), now];
	forget();
}

async function tellOfCrashes(now: number) {
	if (recent(now).length < CRASHES || now - (state.crashNoticeAt ?? 0) < CRASH_NOTICE_MS) return;
	await notify(`The Hub keeps crashing: ${CRASHES} times within ten minutes. See ${logFile}.`);
	state.crashNoticeAt = now;
	save();
}

/** Forget the Hub on record, so that the next step, or the next check, starts one. */
function forget() {
	delete state.hub;
	delete state.missedAt;
	save();
}

async function replace(pid: number, now: number) {
	process.kill(pid);
	// Its port is free only once it has gone.
	for (let i = 0; i < 100 && isRunning(pid); i++) await Bun.sleep(50);
	log(`keeper: replaced the Hub, process ${pid}, which gave no answer at two checks in a row`);
	crashed(now);
	start();
}

/** Another program has the port: it is named once, and left alone. */
async function foreign(pid: number) {
	const program = running(pid)?.name;
	if (!program || program === state.named) return;
	log(`keeper: port ${config.port} is held by another program: ${program} (process ${pid})`);
	await notify(
		`Port ${config.port} is held by another program: ${program} (process ${pid}). `
			+ "The Hub cannot start until that program lets it go.",
	);
	state.named = program;
	save();
}

/** A fault is told once, when two checks in a row have seen it: one check alone may catch a file half saved. */
async function tellOfFaults(faults: Answer["faults"]) {
	const before = state.faults ?? {};
	state.faults = {};
	for (const { service, file } of faults) {
		if (before[file] === "seen") await notify(says.keysFault(service, file));
		state.faults[file] = before[file] ? "told" : "seen";
	}
}

/** A check without an answer breaks the row: only what was already told is still known. */
function forgetSeenFaults() {
	state.faults = Object.fromEntries(Object.entries(state.faults ?? {}).filter(([, known]) => known === "told"));
	save();
}

async function check(now: number) {
	const answer = await ask();
	if (answer) {
		delete state.missedAt;
		delete state.named;
		await tellOfFaults(answer.faults);
		return save();
	}
	forgetSeenFaults();
	if (state.hub && !alive(state.hub)) {
		log(`keeper: the Hub, process ${state.hub.pid}, ended`);
		crashed(now);
	}
	const holder = holderOf(config.port);
	if (holder && holder !== state.hub?.pid) return foreign(holder);
	if (!holder && state.named) {
		delete state.named;
		save();
	}
	if (!state.hub) return start();
	// The PC may have slept between two checks, so a miss long ago does not count.
	if (state.missedAt !== undefined && now - state.missedAt < MISS_MS) return replace(state.hub.pid, now);
	log(`keeper: the Hub, process ${state.hub.pid}, gave no answer`);
	state.missedAt = now;
	save();
}

const now = config.now();
await check(now);
// After the check, so that a new Hub does not wait for the notification.
await tellOfCrashes(now);

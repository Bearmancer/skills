// The keeper: one short check, which the scheduled task (task.ps1) runs at log on and every minute. Run it with
// `bun keeper.ts <installed folder>`; without one, the folder it is in counts as installed. A keeper that has done its
// check to the end says so with a code of its own (copies.ts).
//
// The Hub and the keeper in charge run from copies of the installed files (copies.ts). Installed files that differ, and
// are the same at two checks in a row, are copied and their Hub is tried on a spare port. It takes over once no call
// runs, and is undone when it ends three times before it has proven itself; once it has, their keeper takes over too
// (update.ts).
import { existsSync } from "node:fs";
import { basename } from "node:path";
import { Worker } from "node:worker_threads";
import { copyIn, DONE, hubOf, inCharge, keeperOf, prune, putInCharge, UNTOLD, versionAt } from "./copies";
import { type Answer, ask, forget, noteStartTime, start, stillThere, stop } from "./keeper-hub";
import { APART_MS, type HubRecord, save, state, tell, untold, within } from "./keeper-state";
import { log, logFile } from "./log";
import { says } from "./says";
import { config } from "./settings";
import { handOver, installed, update } from "./update";
import { holderOf, loggedOnAt, processOf } from "./windows";

/** Two checks without an answer count as two in a row only when less than this apart. */
const MISS_MS = 3 * 60_000;
/** Three crashes within ten minutes are worth a notification, at most one an hour. Three ends of an update that has not
 *  proven itself undo it, however far apart they are seen. */
const CRASHES = 3;
const CRASH_SPAN_MS = 10 * 60_000;
const CRASH_NOTICE_MS = 60 * 60_000;

const recentCrashes = (now: number) => (state.crashes ?? []).filter((at) => within(at, CRASH_SPAN_MS, now));

/** The logon time only tells one end from another: a reading that fails must not leave the Hub down. */
function logonTime() {
	try {
		return loggedOnAt();
	} catch (error) {
		log(`keeper: the logon time could not be read: ${(error as Error).message.split(/\r?\n/)[0]}`);
		return undefined;
	}
}

/** The Hub ended by itself or was replaced. Three such ends of a Hub that has not proven itself undo its swap. */
function died(now: number) {
	state.crashes = [...recentCrashes(now), now];
	const { fresh, runs } = state;
	if (!fresh || ++fresh.ends < CRASHES) return;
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

async function replace(pid: number, now: number) {
	if (!(await stop(pid))) return;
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
		// Another Hub may be the one that answered, even one that has got the number on record.
		if (!stillThere(hub)) ended(hub, now);
		else if (!hub.started && holderOf(config.port) === hub.pid) noteStartTime(hub);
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
	// The PC may have slept between two checks, so a miss long ago does not count. One seconds ago is the same miss.
	const missed = within(state.missedAt, MISS_MS, now);
	const second = missed && now - state.missedAt! >= APART_MS;
	// Without its start time a process cannot be proven to be the Hub, so it is never stopped.
	if (second && started) {
		await replace(pid, now);
		return;
	}
	if (missed && !second) return;
	if (!second) log(`keeper: the Hub, process ${pid}, gave no answer`);
	state.missedAt = now;
	save();
	if (second) await tellOfStuck(pid);
}

/** The copy the Hub is run from: the one on record, or else the one whose keeper is in charge, or else, at the first
 *  check, a new copy of the installed files. */
function findCopy(): string {
	const found = [state.runs, ...inCharge()].find((version) => version && existsSync(hubOf(version)));
	if (found) return (state.runs = found);
	const version = versionAt(installed);
	if (!version || !copyIn(installed, version)) throw new Error(`no Hub can be copied from ${installed}`);
	return (state.runs = version);
}

/** A failure is logged once, however many checks in a row it lasts. */
function noteFailure({ message }: Error) {
	if (state.failed !== message) log(`keeper: failed: ${message}`);
	state.failed = message;
}

/** The launcher runs the keeper before the one in charge only when that one has failed. Once may be a passing failure:
 *  the owner is told when it has failed at two checks in a row. */
async function tellOfFallback() {
	const [failing, before] = inCharge();
	if (!failing || before !== basename(import.meta.dir)) return;
	if (state.fellBack !== failing) {
		log(`keeper: the keeper of version ${before} does the check in place of that of ${failing}, which failed`);
		state.fellBack = failing;
		return;
	}
	if (state.toldFellBack === failing) return;
	await tell(says.keeperFellBack(failing, logFile), () => (state.toldFellBack = failing));
}

/** The launcher says when it runs this keeper, the installed one, because every copy it ran has failed. Told as a
 *  fallback is, at two such checks in a row. */
async function tellOfAllFailed() {
	if (process.argv[3] !== "every-copy-failed" || state.allFailed === "told") return;
	if (!state.allFailed) {
		log("keeper: every saved copy of the keeper failed, and the installed one does the check");
		state.allFailed = "seen";
		return;
	}
	await tell(says.keeperAllFailed(logFile), () => (state.allFailed = "told"));
}

// A keeper that hangs would never make way for another: this one ends itself with 1. The timer has a thread of its own,
// which runs also while this one is busy.
const limit = `setTimeout(() => process.kill(process.pid), ${config.limitMs})`;
new Worker(limit, { eval: true }).unref();

try {
	const copy = findCopy();
	// Also when keeper.txt names copies that are gone, and the launcher has run the installed keeper. A new Hub that has
	// not proven itself does not bring its keeper in this way: the last good one stands.
	if (!inCharge().some((version) => existsSync(keeperOf(version)))) putInCharge(state.fresh?.good ?? copy);
	const named = inCharge();
	const self = basename(import.meta.dir);
	const answer = await check(config.now);
	// After the check, so that a new Hub does not wait for the notification.
	await tellOfCrashes(config.now);
	if (!config.proving) {
		await tellOfFallback();
		await tellOfAllFailed();
		await update(config.now);
		handOver(answer, config.now);
		if (state.news) await tell(state.news, () => delete state.news);
		prune([state.runs, state.fresh?.good, state.ready, ...inCharge()]);
	}
	// A copy has done its check, so not every one fails. When it is the one in charge, its earlier failure was a passing
	// one.
	if (named.includes(self)) delete state.allFailed;
	if (self === named[0]) {
		delete state.fellBack;
		delete state.toldFellBack;
	}
	if (untold) noteFailure(untold);
	else delete state.failed;
	save();
	process.exit(untold ? UNTOLD : DONE);
} catch (error) {
	// The task's window is hidden: without this line a keeper that always fails would say nothing.
	noteFailure(error as Error);
	save();
	process.exit(1);
}

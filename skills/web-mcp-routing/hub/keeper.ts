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
import { DONE, hubOf, inCharge, isWhole, keeperOf, prune, UNTOLD, versionAt } from "./copies";
import { type Answer, ask, forget, noteStartTime, start, stillThere, stop } from "./keeper-hub";
import {
	APART_MS,
	type HubRecord,
	NOTICE_GAP_MS,
	save,
	state,
	tell,
	tellOfUnsaved,
	untold,
	within,
} from "./keeper-state";
import { log, logFile } from "./log";
import { says } from "./says";
import { config } from "./settings";
import { handOver, installed, nameInCharge, tryCopyIn, update } from "./update";
import { holderOf, loggedOnAt, processOf } from "./windows";

/** Two checks without an answer count as two in a row only when less than this apart. */
const MISS_MS = 3 * 60_000;
/** Three crashes within ten minutes are worth a notification, at most one an hour. Three ends of an update that has not
 *  proven itself undo it, however far apart they are seen. */
const CRASHES = 3;
const CRASH_SPAN_MS = 10 * 60_000;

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

/** Whether the copy that the Hub is run from was found damaged at this check: an end of the Hub then says nothing of its
 *  version. */
let damaged = false;

/** The Hub ended by itself or was replaced. Three such ends of a Hub that has not proven itself undo its swap. */
function died(now: number) {
	state.crashes = [...recentCrashes(now), now];
	const { fresh, runs } = state;
	// While the copy cannot be read, and is not yet taken for damaged, an end says nothing of the version.
	if (!fresh || (!damaged && state.unreadable?.version === runs)) return;
	// One end after a swap is excused for a damaged copy. A Hub that damages its own copy ends again, and counts.
	if (damaged && !fresh.excused) return void (fresh.excused = true);
	if (++fresh.ends < CRASHES) return;
	log(`keeper: version ${runs} ended three times and is undone: back to ${fresh.good}`);
	(state.rejected ??= []).push(runs!);
	state.runs = fresh.good;
	// These ends were the undone version's: no notification that the Hub keeps crashing.
	state.crashes = state.crashes.filter((at) => at < fresh.since);
	delete state.fresh;
	const back = findCopy(); // the last good copy may be damaged too
	state.news = says.updateCrashed(runs!, logFile, back === fresh.good ? undefined : back);
}

/** The Hub on record is gone, and the keeper did not stop it. */
function ended({ pid, at, blind }: HubRecord, now: number) {
	// Logging off and restarting the PC end it too, and are no crash.
	const logonAt = logonTime();
	// A logon after now, by a clock that has since been set back, tells nothing.
	if (logonAt !== undefined && logonAt <= now && at < logonAt) {
		log(`keeper: the Hub, process ${pid}, ended with an earlier logon`);
	} else {
		log(`keeper: the Hub, process ${pid}, ended`);
		// One started blind that never answered may only have found the port taken.
		if (!blind) died(now);
	}
	forget();
}

async function replace(pid: number, now: number) {
	if (!(await stop(pid))) return;
	log(`keeper: replaced the Hub, process ${pid}, which gave no answer at two checks in a row`);
	died(now);
	forget();
	startHub(now);
}

async function tellOfCrashes(now: number) {
	const { length } = recentCrashes(now);
	if (length < CRASHES || within(state.crashNoticeAt, NOTICE_GAP_MS, now)) return;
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
		else {
			delete hub.blind;
			if (!hub.started && holderOf(config.port) === hub.pid) noteStartTime(hub);
		}
	}
	if (!state.hub) takeOnRecord(now);
	// The look at the Hub is over, and each notification that does show may take its time.
	looked();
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
	let holder: number | undefined;
	try {
		holder = holderOf(config.port);
	} catch (error) {
		// A Hub that finds the port taken ends itself, so none is kept down by what only netstat would tell. Such ends
		// say nothing of its version, and two processes a minute would be of no use. Accepted: a new version that crashes
		// is not undone while the port cannot be read.
		if (!state.hub && !within(state.blindAt, APART_MS, now)) {
			state.blindAt = now;
			startHub(now);
			state.hub!.blind = true;
			save();
		}
		throw error;
	}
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
		startHub(now);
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

/** Whether the copy of this version is whole, after it has been copied anew where the installed files are its version. */
const usable = (version: string) => isWhole(version) || (versionAt(installed) === version && tryCopyIn(version));

/** Whether the copy that the Hub is run from is damaged. A file that cannot be read may be held for a moment, as by a
 *  virus scanner, or for good, as on a bad sector: it counts as damaged once that has lasted APART_MS. */
function isDamaged(version: string): boolean {
	const whole = isWhole(version);
	if (whole !== undefined) {
		delete state.unreadable;
		if (whole) delete state.ranDamaged;
		return !whole;
	}
	const { unreadable } = state;
	// After the clock is set back, the time is counted anew.
	if (unreadable?.version !== version || unreadable.at > config.now) state.unreadable = { version, at: config.now };
	return config.now - state.unreadable!.at >= APART_MS;
}

/** At each check: a damaged copy on record is copied anew where it can be. It stays on record where it cannot, as a sound
 *  Hub may be running: only a Hub about to be started moves to another version (findCopy). */
function mendCopy() {
	const { runs } = state;
	if (!runs) return void findCopy(); // the first check
	damaged = isDamaged(runs);
	if (damaged && usable(runs)) {
		log(`keeper: the copy of version ${runs} was damaged, and is copied anew`);
		delete state.unreadable; // or a short hold later would count as this one lasting
	}
}

/** The copy that a Hub is about to be started from: the one on record, unless it is damaged and cannot be copied anew.
 *  Else the first that is usable of the last good one, those whose keeper is or was in charge, and the installed files. A
 *  version that was rejected runs only when no copy can be read: a damaged one rather than that. Accepted: one that was
 *  rejected wrongly is passed over in the same way. */
function findCopy(): string {
	const { runs, fresh } = state;
	// One that cannot be read just now is kept, and looked at again at the next check.
	if (runs && !isDamaged(runs)) return runs;
	const latest = versionAt(installed);
	const rejected = !!latest && !!state.rejected?.includes(latest);
	const copies = [runs, fresh?.good, ...inCharge()];
	let found = (rejected ? copies : [...copies, latest]).find((version) => version && usable(version));
	if (!found && rejected) {
		found = copies.find((version) => version && existsSync(hubOf(version)));
		if (found && state.ranDamaged !== found) {
			log(`keeper: version ${found} runs from a damaged copy, as the installed version was rejected`);
			state.ranDamaged = found;
		}
		if (!found && usable(latest!)) found = latest;
	}
	if (!found) throw new Error(`no Hub can be copied from ${installed}`);
	if (found !== runs) {
		if (runs) {
			log(`keeper: the copy of version ${runs} is damaged: version ${found} runs instead`);
			// An undone update words this anew, and names what runs.
			state.news = says.otherVersion(runs, found, logFile);
		}
		// What was noted of a trial was noted of the version that no longer runs.
		delete state.fresh;
		// One that has had no trial is proven, and undone, as any update is, where there is a copy to go back to.
		const good = fresh?.good ?? runs;
		if (!copies.includes(found) && good && existsSync(hubOf(good))) {
			state.fresh = { since: config.now, good, ends: 0, checks: 0, at: config.now };
		}
	}
	return (state.runs = found);
}

/** No Hub is started without a look at its copy. */
function startHub(now: number) {
	findCopy();
	start(now);
}

/** A failure is logged once, however many checks in a row it lasts. */
function noteFailure({ message }: Error) {
	if (state.failed === message) return;
	log(`keeper: failed: ${message}`);
	state.failed = message;
	state.failedAt = config.now;
	delete state.toldFailed;
}

/** A check that cannot be done to the end would say so only in the log. Told once, when it has failed so for 30 s: a
 *  keeper that stands in seconds later sees the same failure. */
async function tellOfFailedCheck() {
	const { failed, failedAt, toldFailedAt } = state;
	if (state.toldFailed === failed || within(failedAt, APART_MS, config.now)) return;
	if (within(toldFailedAt, NOTICE_GAP_MS, config.now)) return;
	await tell(says.checkFails(failed!.split(/\r?\n/)[0]!, logFile), () => {
		state.toldFailed = failed;
		state.toldFailedAt = config.now;
	});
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

/** A keeper that hangs would never make way for another: after this long it ends itself with 1. The timer has a thread of
 *  its own, which runs also while this one is busy. Returns what calls it off. */
function endAfter(ms: number): () => void {
	try {
		const timer = new Worker(`setTimeout(() => process.kill(process.pid), ${ms})`, { eval: true });
		timer.unref();
		return () => void timer.terminate();
	} catch (error) {
		log(`keeper: no time limit can be set: ${(error as Error).message}`);
		return () => {};
	}
}

const looked = endAfter(config.checkLimitMs);
endAfter(config.limitMs);

try {
	mendCopy();
	// Also when keeper.txt names copies that are gone, and the launcher has run the installed keeper. A new Hub that has
	// not proven itself does not bring its keeper in this way: the last good one stands.
	if (!inCharge().some((version) => existsSync(keeperOf(version)))) nameInCharge(state.fresh?.good ?? state.runs!);
	const named = inCharge();
	const self = basename(import.meta.dir);
	const answer = await check(config.now);
	looked();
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
	await tellOfUnsaved();
	if (untold) noteFailure(untold);
	else delete state.failed;
	save();
	process.exit(untold ? UNTOLD : DONE);
} catch (error) {
	// The task's window is hidden: without this line a keeper that always fails would say nothing.
	noteFailure(error as Error);
	await tellOfFailedCheck();
	await tellOfUnsaved();
	save();
	process.exit(1);
}

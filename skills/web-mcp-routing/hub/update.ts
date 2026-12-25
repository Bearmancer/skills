// How the keeper updates the Hub to the installed files, and lets their keeper take over.
import { basename } from "node:path";
import { copyIn, DONE, hubOf, inCharge, isWhole, keeperOf, putInCharge, UNTOLD, versionAt } from "./copies";
import { type Answer, ask, forget, start, stillThere, stop } from "./keeper-hub";
import { APART_MS, reload, save, state } from "./keeper-state";
import { folder, log, logFile } from "./log";
import { says } from "./says";
import { config } from "./settings";
import { COMMAND_MS, holderOf } from "./windows";

/** A new Hub has proven itself once it has answered ten checks, each 45 s or more of the keeper's clock after the one
 *  counted before: ten minutes of running, which time that the PC sleeps or is off does not make up. */
const PROOF_CHECKS = 10;
const PROOF_GAP_MS = 45_000;

/** The installed folder, which the scheduled task names. */
export const installed = process.argv[2] ?? import.meta.dir;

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
	// All that takes time is done before the Hub is asked, so that the stop follows its answer at once.
	const there = hub && stillThere(hub) ? hub : undefined;
	// While the state cannot be written, the swap would be forgotten, and made anew at every check.
	if (!save()) return;
	// What listens must be the Hub on record, and say that no call runs. A frozen one is left to the check. One that
	// listens and seems to have ended is left too: the port would not be free for the new one.
	if (holder && (holder !== there?.pid || (await ask())?.calls !== 0)) return;
	if (there) {
		if (!there.started) return; // not proven to be the Hub, so never stopped
		if (!(await stop(there.pid))) return;
	}
	log(`keeper: swapping the Hub to version ${version}`);
	// A version that has not proven itself is no good one to go back to: the one before it stays.
	const good = state.fresh?.good ?? state.runs!;
	state.fresh = version === good ? undefined : { since: now, good, ends: 0, checks: 0, at: now };
	state.runs = version;
	delete state.ready;
	delete state.seen;
	forget();
	start(now);
}

/** Tries the installed files once they have been the same at two checks in a row, and swaps the Hub to them. */
export async function update(now: number) {
	const version = versionAt(installed);
	// A folder that has moved, or cannot be read, would end every update without a word, so it is logged once. So is one
	// that an install is writing just now, and no more is made of it.
	if (version) delete state.unread;
	else if (state.unread !== installed) {
		log(`keeper: no Hub can be read in ${installed}, so no update comes from it`);
		state.unread = installed;
	}
	if (!version || version === state.runs || state.rejected?.includes(version)) {
		delete state.seen;
		delete state.ready;
		return;
	}
	if (state.ready !== version) {
		delete state.ready;
		// A half-finished install differs from one check to the next. After the clock is set back, it is seen anew.
		if (state.seen !== version || now < state.seenAt!) {
			state.seen = version;
			state.seenAt = now;
			return;
		}
		if (now - state.seenAt! < APART_MS) return;
		if (!copiedForUpdate(version, now)) return;
		if (!(await answersOnTrial(version))) {
			// One ended from outside answers no more than a broken one: it is tried a second time at a later check.
			if (state.triedTrial !== version) {
				state.triedTrial = version;
				log(`keeper: version ${version} did not answer on the spare port, and is tried once more`);
				return;
			}
			log(`keeper: version ${version} did not answer on the spare port, and is not used`);
			(state.rejected ??= []).push(version);
			state.news = says.updateSilent(version, logFile);
			return;
		}
		state.ready = version;
		delete state.triedTrial;
		save();
	}
	// Also for one that was tried at an earlier check: no copy is run unless it is whole.
	if (!copiedForUpdate(version, now)) return;
	await swap(version, now);
}

/** Copies the installed files as this version. A copy that cannot be made, as on a full disk, must not cost the check:
 *  it is logged once, and tried again when it is next wanted. */
export function tryCopyIn(version: string): boolean {
	try {
		if (!copyIn(installed, version)) return false;
		delete state.uncopied;
		return true;
	} catch (error) {
		if (state.uncopied !== version) {
			log(`keeper: the copy of version ${version} cannot be made: ${(error as Error).message}`);
			state.uncopiedAt = config.now;
		}
		state.uncopied = version;
		return false;
	}
}

/** tryCopyIn for an update, which the owner waits for: told once, when it still cannot be made at a later check. */
function copiedForUpdate(version: string, now: number): boolean {
	if (tryCopyIn(version)) return true;
	if (state.uncopied === version && state.uncopiedAt !== undefined && now - state.uncopiedAt >= APART_MS) {
		delete state.uncopiedAt; // told
		state.news = says.updateUncopied(version, logFile);
	}
	return false;
}

/** Puts a keeper in charge. False when keeper.txt cannot be written, which must not cost the check: the launcher runs
 *  what it names, or else the installed keeper. It is logged once. */
export function nameInCharge(version: string, before?: string): boolean {
	try {
		putInCharge(version, before);
		delete state.unnamed;
		return true;
	} catch (error) {
		if (state.unnamed !== version) log(`keeper: keeper.txt cannot be written: ${(error as Error).message}`);
		state.unnamed = version;
		return false;
	}
}

/** Counts a check that the new Hub has answered, and says whether that proves it. */
function proves(fresh: NonNullable<typeof state.fresh>, now: number): boolean {
	// The clock has been set back: count on from here, or no check would count until it had caught up.
	if (now < fresh.at) fresh.at = now;
	else if (now - fresh.at >= PROOF_GAP_MS) {
		fresh.at = now;
		fresh.checks++;
	}
	return fresh.checks >= PROOF_CHECKS;
}

/** Once the new Hub has proven itself, its keeper takes over. It makes one check first, and the old keeper stays in
 *  charge when that fails: it is tried a second time at a later check. A check that was done to the end proves it, also
 *  when a notification could not be shown: that stays to be told. */
export function handOver(answer: Answer | undefined, now: number) {
	const { runs, fresh } = state;
	if (!runs || answer?.version !== runs) return;
	if (fresh) {
		if (!proves(fresh, now)) return;
		delete state.fresh;
	}
	const [keeper, before] = inCharge();
	// A damaged copy is still on record while the Hub that has loaded it answers: its keeper is not run.
	if (keeper === runs || state.failedKeeper === runs || !isWhole(runs)) return;
	if (!save()) return; // first: the new keeper reads the state and writes it
	const { exitCode } = Bun.spawnSync([process.execPath, keeperOf(runs), installed], {
		// One that is only proving itself neither updates nor hands over.
		env: { ...process.env, HUB_PROVING: "1" },
		stdio: ["ignore", "ignore", "ignore"],
		windowsHide: true,
		timeout: 2 * COMMAND_MS,
	});
	if (exitCode === DONE || exitCode === UNTOLD) {
		reload();
		// Behind it stands the copy that has just worked: this keeper's, whether it is in charge or stood in for that one. The
		// installed keeper, which has no copy, names none: the launcher runs it last in any case.
		const self = basename(import.meta.dir);
		const behind = [keeper, before].includes(self) ? self : "";
		if (nameInCharge(runs, behind === runs ? "" : behind)) {
			log(`keeper: the keeper of version ${runs} is now in charge`);
		}
		return;
	}
	// The file is not read again: what a keeper that failed has written there is not to be trusted.
	log(`keeper: the keeper of version ${runs} failed, and the old one stays in charge`);
	if (state.triedKeeper !== runs) {
		state.triedKeeper = runs;
		return;
	}
	state.failedKeeper = runs;
	state.news = says.keeperFailed(runs, logFile);
}

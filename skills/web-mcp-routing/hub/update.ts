// How the keeper updates the Hub to the installed files, and lets their keeper take over.
import { copyIn, hubOf, inCharge, keeperOf, putInCharge, versionAt } from "./copies";
import { type Answer, ask, forget, start, stillThere, stop } from "./keeper-hub";
import { reload, save, state } from "./keeper-state";
import { folder, log, logFile } from "./log";
import { says } from "./says";
import { config } from "./settings";
import { COMMAND_MS, holderOf } from "./windows";

/** Within these ten minutes three ends are too many, and before them no new keeper takes over. */
export const CRASH_SPAN_MS = 10 * 60_000;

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
export async function update(now: number) {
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
export function handOver(answer: Answer | undefined, now: number) {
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
	reload();
	if (exitCode === 0) {
		log(`keeper: the keeper of version ${runs} is now in charge`);
		putInCharge(runs, keeper);
		return;
	}
	log(`keeper: the keeper of version ${runs} failed, and the old one stays in charge`);
	state.failedKeeper = runs;
	state.news = says.keeperFailed(runs, logFile);
}

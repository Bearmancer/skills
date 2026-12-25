// What the keeper does with the Hub's process: asks the check address, starts it, proves that a process is it, and
// stops it.
import { hubOf } from "./copies";
import { type HubRecord, save, state, tell } from "./keeper-state";
import { folder, log } from "./log";
import { says } from "./says";
import { config } from "./settings";
import { isRunning, processOf, reach } from "./windows";

/** What the check address says. */
export type Answer = { name: string; version: string; calls?: number; faults: { service: string; file: string }[] };

/** What the check address answers, or nothing when the answer is no Hub's or none comes in time. */
export async function ask(url = `http://127.0.0.1:${config.port}`): Promise<Answer | undefined> {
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

export function start(now: number) {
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
export function noteStartTime(hub: HubRecord) {
	hub.started = processOf(hub.pid)?.started;
	save();
}

/** Whether the Hub on record may still be running. Without a start time, any process with its number passes that this
 *  one may signal. */
export function stillThere({ pid, started }: HubRecord): boolean {
	const kill = reach(pid);
	if (kill === "gone") return false;
	if (kill === "open" && !started) return true;
	const found = processOf(pid);
	if (found && !found.started) {
		// Neither to be signalled nor asked its start time: another user's, which has got the number, as after a restart
		// of the PC. A Hub that runs elevated tells its start time.
		if (kill === "refused") return false;
		// Taken for ended, a frozen Hub would be off the record and never replaced: look again at the next check.
		throw new Error(`the start time of process ${pid} could not be read`);
	}
	return !!found && (!started || found.started === started);
}

/** Forget the Hub on record, so that the next step, or the next check, starts one. */
export function forget() {
	delete state.hub;
	delete state.missedAt;
	save();
}

/** Stops a process that is proven to be the Hub. False when Windows refuses, as for one that runs elevated: the owner is
 *  then told, once of each, as every check would find it again. */
export async function stop(pid: number): Promise<boolean> {
	try {
		process.kill(pid);
	} catch (error) {
		if ((error as { code?: string }).code !== "EPERM") throw error;
		if (state.unstoppable !== pid) {
			log(`keeper: the Hub, process ${pid}, may not be stopped, and is left as it is`);
			await tell(says.unstoppable(pid), () => (state.unstoppable = pid));
		}
		return false;
	}
	// Its port is free only once it has gone.
	for (let i = 0; i < 100 && isRunning(pid); i++) await Bun.sleep(50);
	if (isRunning(pid)) throw new Error(`the Hub, process ${pid}, could not be stopped`);
	return true;
}

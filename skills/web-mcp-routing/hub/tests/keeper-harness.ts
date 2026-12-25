// Runs the real keeper command in a throwaway home folder, on an unused port, with its notifications written to a
// file. Nothing here can reach the real home folder, port 8787, a notification or the Task Scheduler.
import { expect, onTestFinished } from "bun:test";
import { existsSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { isRunning, processOf } from "../windows";
import { HUB, sandbox, SHIPPED, throwawayHome } from "./harness";

export const KEEPER = join(import.meta.dir, "..", "keeper.ts");
const STAND_HUB = join(import.meta.dir, "stand-hub.ts");

/** A port that nothing listens on. */
export function unusedPort(): number {
	const server = Bun.serve({ hostname: "127.0.0.1", port: 0, fetch: () => new Response() });
	const { port } = server;
	server.stop(true);
	if (!port || port === 8787) throw new Error("no unused port");
	return port;
}

/** When the process with this number started, as `Date.now` counts; never, when there is none. */
export function startedMs(pid: number): number {
	const started = processOf(pid)?.started;
	// Windows counts in ten-millionths of a second from 1601.
	return started ? Number(BigInt(started) / 10_000n) - 11_644_473_600_000 : Number.POSITIVE_INFINITY;
}

const read = (path: string) => (existsSync(path) ? readFileSync(path, "utf8") : "");
const logOf = (home: string) => read(join(home, ".rigor", "hub", "hub.log"));

/** Stops every Hub that a keeper in this home has started, by its own log, and removes the folder. A Hub runs from a
 *  folder in it, which Windows lets go only a moment after the process has ended. */
export async function stopStarted(home: string) {
	for (const [, at, pid] of logOf(home).matchAll(/^(\S+) keeper: started the Hub, process (\d+)/gm)) {
		// Windows hands the number of an ended process to a later one, which may be anyone's: that one started after
		// this line was written.
		if (isRunning(Number(pid)) && startedMs(Number(pid)) <= Date.parse(at!)) process.kill(Number(pid));
	}
	await remove(home);
}

/** Removes a folder that a process ran from. */
export async function remove(folder: string) {
	for (let i = 0;; i++) {
		try {
			return rmSync(folder, { recursive: true, force: true });
		} catch (error) {
			if (i === 200) throw error;
			await Bun.sleep(20);
		}
	}
}

export function keeperRig(extra: Record<string, string> = {}) {
	const port = unusedPort();
	const home: string = throwawayHome(() => stopStarted(home));
	const notices = join(home, "notices");
	const env = sandbox(home, {
		HUB_HOME: home,
		HUB_PORT: String(port),
		HUB_SCRIPT: STAND_HUB,
		HUB_NOTIFY_FILE: notices,
		HUB_CHECK_MS: "500",
		// The owner logged on long before any time of a test's clock.
		HUB_LOGON_AT: "0",
		...extra,
	});

	const log = () => logOf(home);

	/** The check address's answer, or nothing when no Hub answers. */
	async function check(): Promise<any> {
		try {
			const r = await fetch(`http://127.0.0.1:${port}/check`, { signal: AbortSignal.timeout(500) });
			return await r.json();
		} catch {
			return undefined;
		}
	}
	async function until(found: () => Promise<boolean>) {
		for (let i = 0; i < 100; i++) {
			if (await found()) return;
			await Bun.sleep(20);
		}
		throw new Error(`waited in vain; the keeper's log:\n${log()}`);
	}
	/** Waits until the Hub answers, and returns its answer. */
	async function hub(): Promise<any> {
		let answer: any;
		await until(async () => !!(answer = await check()));
		return answer;
	}
	const gone = () => until(async () => !(await check()));

	/** One run of the keeper, as the scheduled task makes it, at the time `at` when given. `preload` is code that runs
	 *  before the keeper loads, to stand in for a part of Bun. */
	async function run(at?: number, preload?: string) {
		const script = join(home, "preload.ts");
		if (preload) writeFileSync(script, preload);
		const proc = Bun.spawn([process.execPath, ...(preload ? ["--preload", script] : []), KEEPER], {
			env: at === undefined ? env : { ...env, HUB_NOW: String(at) },
			stdin: "ignore",
			stdout: "ignore",
			stderr: "pipe",
		});
		const code = await proc.exited;
		if (code !== 0) expect(await new Response(proc.stderr).text()).toBe(`exit code ${code}`);
	}

	return {
		home,
		port,
		env,
		run,
		hub,
		gone,
		log,
		notices: (): string[] => read(notices).split("\n").filter(Boolean).map((line) => JSON.parse(line)),
	};
}

/** A stand-in Hub that the keeper did not start, stopped when the test ends. */
export function standHub(env: Record<string, string>, program = process.execPath, after?: () => Promise<unknown>) {
	const other = Bun.spawn([program, STAND_HUB], { env, stdout: "ignore" });
	onTestFinished(async () => {
		other.kill();
		await other.exited;
		await after?.();
	});
	return other;
}

export const MINUTE = 60_000;
/** Some time of day, from which a test counts the minutes of the keeper's clock. */
export const T = Date.parse("2026-12-01T12:00:00Z");
export const freeze = (home: string) => writeFileSync(join(home, "stand-hub"), "freeze");
export const listening = (port: number) =>
	Bun.connect({ hostname: "127.0.0.1", port, socket: { data() {} } }).then(
		(socket) => (socket.end(), true),
		() => false,
	);

/** A keeper that starts the real Hub, whose one service stands at `url`, never at the real one. */
export function withRealHub(url = "http://127.0.0.1:9") {
	const rig = keeperRig({ HUB_SCRIPT: HUB });
	const tavily = JSON.parse(readFileSync(SHIPPED, "utf8")).tavily;
	const balance = tavily.balance.map((b: object) => ({ ...b, url: `${url}/usage/tavily` }));
	rig.env.HUB_SETTINGS = join(rig.home, "services.json");
	writeFileSync(rig.env.HUB_SETTINGS, JSON.stringify({ tavily: { ...tavily, url: `${url}/mcp/tavily`, balance } }));
	return { ...rig, keysFile: join(rig.home, ".secrets", "tavily.env") };
}

/** The keeper's own state file, which a test changes to what a step cut short, or a damaged disk, would leave. */
export const stateOf = (home: string) => join(home, ".rigor", "hub", "keeper.json");

/** As a keeper stopped before it had noted the Hub's start time leaves its state. */
export function forgetStartTime(home: string) {
	const state = JSON.parse(readFileSync(stateOf(home), "utf8"));
	delete state.hub.started;
	writeFileSync(stateOf(home), JSON.stringify(state));
}

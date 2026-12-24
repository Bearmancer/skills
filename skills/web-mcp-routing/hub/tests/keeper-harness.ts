// Runs the real keeper command in a throwaway home folder, on an unused port, with its notifications written to a
// file. Nothing here can reach the real home folder, port 8787, a notification or the Task Scheduler.
import { expect } from "bun:test";
import { existsSync, readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { isRunning } from "../windows";
import { sandbox, throwawayHome } from "./harness";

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

const read = (path: string) => (existsSync(path) ? readFileSync(path, "utf8") : "");
const logOf = (home: string) => read(join(home, ".rigor", "hub", "hub.log"));

/** Stops every Hub that a keeper in this home has started, by its own log, and removes the folder. A Hub runs from a
 *  folder in it, which Windows lets go only a moment after the process has ended. */
export async function stopStarted(home: string) {
	for (const [, pid] of logOf(home).matchAll(/started the Hub, process (\d+)/g)) {
		if (isRunning(Number(pid))) process.kill(Number(pid));
	}
	for (let i = 0;; i++) {
		try {
			return rmSync(home, { recursive: true, force: true });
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
		// The shell started long before any time of a test's clock.
		HUB_SHELL_AT: "0",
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

	/** One run of the keeper, as the scheduled task makes it, at the time `at` when given. */
	async function run(at?: number) {
		const proc = Bun.spawn([process.execPath, KEEPER], {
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

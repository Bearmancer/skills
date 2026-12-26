// Runs the real keeper command in a throwaway home folder, on an unused port, with its notifications written to a
// file. Nothing here can reach the real home folder, port 8787, a notification or the Task Scheduler.
import { expect, onTestFinished } from "bun:test";
import { copyFileSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { filesOf, versionOf } from "../version";
import { fromFileTime, holderOf, isRunning, processOf } from "../windows";
import { HUB, sandbox, SHIPPED, throwawayHome } from "./harness";

export const KEEPER = join(import.meta.dir, "..", "keeper.ts");
/** How a keeper ends when it has done its check to the end, and when it has but could not show a notification. */
const DONE = 10;
export const UNTOLD = 11;
const STAND_HUB = join(import.meta.dir, "stand-hub.ts");

/** A port that nothing listens on, from below those that Windows gives out: one of its own would go to any program that
 *  asks for a port while a test has its Hub down. */
export function unusedPort(): number {
	for (;;) {
		const port = 10_000 + Math.floor(Math.random() * 30_000);
		try {
			Bun.serve({ hostname: "127.0.0.1", port, fetch: () => new Response() }).stop(true);
			return port;
		} catch {
			// Taken, or kept back by Windows: another one.
		}
	}
}

/** Ends a process that may end by itself just before. */
export function end(pid: number) {
	try {
		process.kill(pid);
	} catch (error) {
		if ((error as NodeJS.ErrnoException).code !== "ESRCH") throw error;
	}
}

/** When the process with this number started, as `Date.now` counts; never, when there is none. */
function startedMs(pid: number): number {
	const started = processOf(pid)?.started;
	return started ? fromFileTime(BigInt(started)) : Number.POSITIVE_INFINITY;
}

const read = (path: string) => (existsSync(path) ? readFileSync(path, "utf8") : "");
const logOf = (home: string) => read(join(home, ".rigor", "hub", "hub.log"));

/** Stops every Hub that a keeper in this home has started, by its own log, and removes the folder. A Hub runs from a
 *  folder in it, which Windows lets go only a moment after the process has ended. */
export async function stopStarted(home: string) {
	for (const [, at, pid] of logOf(home).matchAll(/^(\S+) keeper: started the Hub, process (\d+)/gm)) {
		// Windows hands the number of an ended process to a later one, which may be anyone's: that one started after
		// this line was written.
		if (isRunning(Number(pid)) && startedMs(Number(pid)) <= Date.parse(at!)) end(Number(pid));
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
	/** Waits until the port is free: Windows lets it go only some time after the process has ended. */
	const gone = () => until(async () => !(await listening(port)));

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
		if (code !== DONE) throw new Error(`exit code ${code}: ${await new Response(proc.stderr).text()}`);
	}

	return {
		home,
		port,
		env,
		run,
		hub,
		gone,
		log,
		logFile: join(home, ".rigor", "hub", "hub.log"),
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
export function withRealHub(url = "http://127.0.0.1:9", extra: Record<string, string> = {}) {
	const rig = keeperRig({ HUB_SCRIPT: HUB, ...extra });
	const tavily = JSON.parse(readFileSync(SHIPPED, "utf8")).tavily;
	const balance = tavily.balance.map((b: object) => ({ ...b, url: `${url}/usage/tavily` }));
	rig.env.HUB_SETTINGS = join(rig.home, "services.json");
	writeFileSync(rig.env.HUB_SETTINGS, JSON.stringify({ tavily: { ...tavily, url: `${url}/mcp/tavily`, balance } }));
	return { ...rig, keysFile: join(rig.home, ".secrets", "tavily.env") };
}

/** The keeper's own state file, which a test changes to what a step cut short, or a damaged disk, would leave. */
export const stateOf = (home: string) => join(home, ".rigor", "hub", "keeper.json");

export const kept = (home: string): any => JSON.parse(readFileSync(stateOf(home), "utf8"));

/** Write what a test needs into the state, such as what many checks would have left there. */
export function setState(home: string, change: (state: any) => void) {
	const state = kept(home);
	change(state);
	writeFileSync(stateOf(home), JSON.stringify(state));
}

/** As a keeper stopped before it had noted the Hub's start time leaves its state. */
export const forgetStartTime = (home: string) => setState(home, (state) => delete state.hub.started);

/** A Hub that answers on trial, on a spare port, and ends as soon as it is started for real. */
export const crashing = (text: string) => `if (!process.env.HUB_TRIAL) process.exit(1);\n${text}`;

/** Waits until the Hub that the keeper started last has ended. */
export async function hubEnded({ log }: { log: () => string }) {
	const pid = Number([...log().matchAll(/started the Hub, process (\d+)/g)].at(-1)![1]);
	while (isRunning(pid)) await Bun.sleep(20);
}

/** Code for a keeper's preload by which Windows lets it neither signal nor end the process with this number, as with a
 *  Hub that runs elevated. With `closed` it may not open it either, as with the process of another user. */
export const refusing = (pid: number, closed = false) => `
	const kill = process.kill.bind(process);
	process.kill = (pid, signal) => {
		if (pid === ${pid}) throw Object.assign(new Error("refused"), { code: "EPERM" });
		return kill(pid, signal);
	};
	const ffi = require("bun:ffi");
	const { dlopen } = ffi;
	if (${closed}) ffi.dlopen = (library, calls) => {
		const { symbols } = dlopen(library, calls);
		const open = (access, inherit, pid) => (pid === ${pid} ? 0n : symbols.OpenProcess(access, inherit, pid));
		return { symbols: { ...symbols, OpenProcess: open } };
	};
`;

const SOURCE = join(import.meta.dir, "..");

/** A keeper over an installed folder of its own, a copy of the real Hub's files that a test can change as an update
 *  would, run as the scheduled task runs it: by the launcher. Its one service stands at `url`, never at the real one. */
export function updateRig({ url, ...extra }: Record<string, string> = {}) {
	// A version on trial is a real Hub that has just started: it gets longer to answer than a stand-in.
	const rig = withRealHub(url, { HUB_CHECK_MS: "3000", ...extra });
	delete rig.env.HUB_SCRIPT;
	const installed = join(rig.home, "installed");
	mkdirSync(installed);
	for (const name of filesOf(SOURCE)) copyFileSync(join(SOURCE, name), join(installed, name));
	// Without a keys file every test would also be told of the fault.
	writeFileSync(rig.keysFile, "L1=tvly-made-up-update\n");
	const folder = join(rig.home, ".rigor", "hub");

	const exit = async (command: string[], minute: number, code = 0) => {
		const env = { ...rig.env, HUB_NOW: String(T + minute * MINUTE) };
		expect(await Bun.spawn(command, { env, stdout: "ignore", stderr: "ignore" }).exited).toBe(code);
	};
	/** Put the launcher where task.ps1 puts it. */
	const launcher = () => {
		mkdirSync(folder, { recursive: true });
		copyFileSync(join(installed, "launch.js"), join(folder, "launch.js"));
	};
	/** The keeper's check at this minute of its clock. */
	const tick = (minute: number) => {
		const wscript = `${rig.env.SystemRoot}\\System32\\wscript.exe`;
		const launcher = join(folder, "launch.js");
		return exit([wscript, "//B", "//Nologo", "//E:JScript", launcher, process.execPath, installed], minute);
	};

	return {
		...rig,
		installed,
		tick,
		launcher,
		/** One check by the installed keeper itself, with code that runs before it loads. */
		async checkBy(minute: number, preload: string) {
			const script = join(rig.home, "preload.ts");
			writeFileSync(script, preload);
			await exit([process.execPath, "--preload", script, join(installed, "keeper.ts"), installed], minute, DONE);
		},
		/** Leave the installed files as an update that has answered on trial and waits for its swap. */
		stage() {
			const version = versionOf(installed);
			const copy = join(folder, "copies", version);
			mkdirSync(copy);
			for (const name of filesOf(installed)) copyFileSync(join(installed, name), join(copy, name));
			setState(rig.home, (state) => (state.ready = version));
			return version;
		},
		/** A first check of the installed keeper, which leaves a Hub that answers. */
		async install() {
			launcher();
			await exit([process.execPath, join(installed, "keeper.ts")], 0, DONE);
			return rig.hub();
		},
		/** Change one installed file, and return the version the folder then has. */
		change(name: string, to: (text: string) => string = (text) => `${text}\n// changed\n`) {
			writeFileSync(join(installed, name), to(read(join(installed, name))));
			return versionOf(installed);
		},
		/** The versions whose keeper is in charge, and the one before it. */
		inCharge: () => read(join(folder, "keeper.txt")).split("\n").filter(Boolean),
		/** Put an empty keeper in charge, with the keeper of this version before it. */
		breakKeeperInCharge(before: string) {
			const copy = join(folder, "copies", "eeeeeeeeeeee");
			mkdirSync(copy);
			writeFileSync(join(copy, "keeper.ts"), "");
			writeFileSync(join(folder, "keeper.txt"), `eeeeeeeeeeee\n${before}\n`);
		},
		/** Ends the Hub that answers, as a crash would. */
		async crash() {
			const pid = holderOf(rig.port)!;
			process.kill(pid);
			await rig.gone();
		},
	};
}

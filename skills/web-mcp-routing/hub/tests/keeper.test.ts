// The keeper starts the Hub and starts it again, with a stand-in Hub in a throwaway home folder.
import { expect, onTestFinished, test } from "bun:test";
import { copyFileSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createServer } from "node:net";
import { dirname, join } from "node:path";
import { holderOf } from "../windows";
import { sandbox, throwawayHome } from "./harness";
import {
	freeze,
	hubEnded,
	KEEPER,
	keeperRig,
	kept,
	MINUTE,
	stateOf,
	stopStarted,
	T,
	UNTOLD,
	unusedPort,
} from "./keeper-harness";

test("a missing Hub is started, and stays after the keeper has ended", async () => {
	const { run, hub, log, notices } = keeperRig();

	await run();

	const { name, pid } = await hub();
	expect(name).toBe("web-data-hub");
	expect(log()).toContain(`started the Hub, process ${pid}`);
	expect(notices()).toEqual([]);
});

test("the Hub it starts may hold more requests at once than Bun would let it", async () => {
	const { run, hub } = keeperRig();

	await run();

	// Each app's listening stream holds one, and at Bun's 256 a tool call would wait for one of them to close.
	expect((await hub()).requests).toBe("2000");
});

test("a Hub that answers is left as it is", async () => {
	const { run, hub, log } = keeperRig();
	await run();
	const { pid } = await hub();

	await run();

	expect((await hub()).pid).toBe(pid);
	expect(log().match(/started/g)).toHaveLength(1);
});

test("a proxy in the environment does not stand between the keeper and the Hub", async () => {
	const { run, hub, log } = keeperRig({ HTTP_PROXY: "http://127.0.0.1:9" });
	await run(T);
	await hub();

	await run(T + MINUTE);

	expect(log()).not.toContain("gave no answer");
});

test("a crashed Hub is started again, and its end is logged", async () => {
	const { run, hub, gone, log, notices } = keeperRig();
	await run();
	const { pid } = await hub();
	process.kill(pid);
	await gone();

	await run();

	const next = (await hub()).pid;
	expect(next).not.toBe(pid);
	expect(log()).toContain(`the Hub, process ${pid}, ended`);
	expect(notices()).toEqual([]);
});

// The task's action, without the task: wscript.exe, which has no window, runs launch.js, which hides the keeper's.
test("the launcher runs the keeper, waits for it and passes its exit code on", async () => {
	const { env, run, hub, gone, port, log, home } = keeperRig();
	await run(); // the first check makes the copy that the launcher runs
	process.kill((await hub()).pid);
	await gone();
	// Where task.ps1 puts it.
	const script = join(home, ".rigor", "hub", "launch.js");
	copyFileSync(join(import.meta.dir, "..", "launch.js"), script);
	const launch = () => {
		const wscript = `${env.SystemRoot}\\System32\\wscript.exe`;
		const command = [wscript, "//B", "//Nologo", "//E:JScript", script, process.execPath, dirname(KEEPER)];
		return Bun.spawn(command, { env }).exited;
	};

	expect(await launch()).toBe(0);
	const { pid } = await hub();
	expect(log()).toContain(`started the Hub, process ${pid}`);

	process.kill(pid);
	await gone();
	// The port is taken and the notification about it cannot be written, so the keeper fails.
	const other = Bun.serve({ hostname: "127.0.0.1", port, fetch: () => new Response("other") });
	onTestFinished(() => other.stop(true));
	env.HUB_NOTIFY_FILE = join(home, ".secrets"); // a folder
	// The one before the keeper in charge is not run: the check has been done.
	const folder = join(home, ".rigor", "hub");
	const marker = join(home, "fallen-back");
	mkdirSync(join(folder, "copies", "ffffffffffff"));
	const second = `require("node:fs").writeFileSync(${JSON.stringify(marker)}, "");`;
	writeFileSync(join(folder, "copies", "ffffffffffff", "keeper.ts"), second);
	const [first] = readFileSync(join(folder, "keeper.txt"), "utf8").split("\n");
	writeFileSync(join(folder, "keeper.txt"), `${first}\nffffffffffff\n`);
	expect(await launch()).toBe(UNTOLD);
	expect(log()).toContain("keeper: failed");
	expect(existsSync(marker)).toBe(false);
});

for (
	const [name, value] of [
		["HUB_SCRIPT", "1"],
		["HUB_NOTIFY_FILE", "1"],
		["HUB_TOAST_SCRIPT", "1"],
		["HUB_NOW", "1"],
		["HUB_NOW", ""],
		["HUB_CHECK_MS", "1"],
		["HUB_LOGON_AT", "1"],
		["HUB_ANSWER_MS", "1"],
		["HUB_LIMIT_MS", "1"],
		["HUB_CHECK_LIMIT_MS", "1"],
	] as const
) {
	test(`the keeper refuses ${name}=${value} without a throwaway home`, async () => {
		// Should the guard be lost, this keeper would start a Hub in the throwaway home.
		const home: string = throwawayHome(async () => stopStarted(home));
		const env = sandbox(home, { HUB_PORT: String(unusedPort()), [name]: value });

		const proc = Bun.spawn([process.execPath, KEEPER], { env, stdout: "ignore", stderr: "pipe" });

		expect(await new Response(proc.stderr).text()).toContain(`${name} is for tests and needs HUB_HOME`);
		expect(await proc.exited).not.toBe(0);
	});
}

for (
	const [content, said] of [
		["null", "its state could not be read, started over"],
		["[]", "its state could not be read, started over"],
		["{ half", "its state could not be read, started over"],
		["{\"crashes\":5}", "its state's crashes could not be read, dropped"],
		["{\"hub\":{\"pid\":\"1; exit\",\"at\":0}}", "its state's hub could not be read, dropped"],
		["{\"faults\":{\"a\":1}}", "its state's faults could not be read, dropped"],
		// A signal to 0, or below it, would reach a whole group of processes.
		["{\"hub\":{\"pid\":0,\"at\":0}}", "its state's hub could not be read, dropped"],
		["{\"hub\":{\"pid\":-1,\"at\":0}}", "its state's hub could not be read, dropped"],
	] as const
) {
	test(`a state file that holds ${content} is taken only as far as it can be read`, async () => {
		const { run, hub, home, log } = keeperRig();
		mkdirSync(join(home, ".rigor", "hub"), { recursive: true });
		writeFileSync(stateOf(home), content);

		await run(T);
		await run(T + MINUTE);

		expect((await hub()).name).toBe("web-data-hub");
		expect(log()).toContain(said);
		expect(log()).not.toContain("failed");
	});
}

test("a listener that 127.0.0.1 does not reach leaves the port free for the Hub", async () => {
	const { run, hub, port, notices } = keeperRig();
	const other = createServer();
	await new Promise<void>((done) => other.listen({ host: "::", port, ipv6Only: true }, done));
	onTestFinished(() => void other.close());

	await run(T);

	expect((await hub()).name).toBe("web-data-hub");
	expect(notices()).toEqual([]);
});

test("a state file that cannot be written does not keep the Hub down", async () => {
	const { run, hub, gone, home, log, notices } = keeperRig();
	mkdirSync(`${stateOf(home)}.tmp`, { recursive: true }); // as on a full disk: no save succeeds

	await run(T);
	const { pid } = await hub();
	process.kill(pid);
	await gone();
	await run(T + MINUTE);

	expect((await hub()).pid).not.toBe(pid);
	expect(log().match(/cannot write its state/g)).toHaveLength(2); // once a run
	expect(log()).not.toContain("failed");
	// Two checks in a row could not write it.
	expect(notices()).toEqual([expect.stringContaining("cannot write its state")]);
});

test("a notification that cannot be noted down as told waits, and does not show at every check", async () => {
	const { run, port, home, log, notices } = keeperRig();
	mkdirSync(`${stateOf(home)}.tmp`, { recursive: true });
	const other = Bun.serve({ hostname: "127.0.0.1", port, fetch: () => new Response("other") });
	onTestFinished(() => other.stop(true));

	await run(T);
	await run(T + MINUTE);

	// Only that the state cannot be written is told: it needs no note in the state.
	expect(notices()).toEqual([expect.stringContaining("cannot write its state")]);
	expect(log()).toContain("held by another program");
	rmSync(`${stateOf(home)}.tmp`, { recursive: true });
	await run(T + 2 * MINUTE);
	await run(T + 3 * MINUTE);
	expect(notices().slice(1)).toEqual([expect.stringContaining("held by another program")]);
});

test("a log that has reached its size becomes the one old copy, and a new log begins", async () => {
	const { run, home } = keeperRig();
	const file = join(home, ".rigor", "hub", "hub.log");
	const full = `${"a".repeat(1024 * 1024 - 1)}\n`;
	mkdirSync(join(home, ".rigor", "hub"), { recursive: true });
	writeFileSync(`${file}.old`, "the copy before that\n");
	writeFileSync(file, full);

	await run(T);

	expect(readFileSync(`${file}.old`, "utf8")).toBe(full);
	expect(readFileSync(file, "utf8")).toMatch(/^\S+ keeper: started the Hub, process \d+\n$/);
});

test("a log one byte short of its size is written on", async () => {
	const { run, home, log } = keeperRig();
	const file = join(home, ".rigor", "hub", "hub.log");
	mkdirSync(join(home, ".rigor", "hub"), { recursive: true });
	writeFileSync(file, `${"a".repeat(1024 * 1024 - 2)}\n`);

	await run(T);

	expect(existsSync(`${file}.old`)).toBe(false);
	expect(log()).toContain("started the Hub");
});

test("a command that fails without a word is logged with its exit code", async () => {
	const { env, run, home, log } = keeperRig();
	// A Windows folder whose netstat.exe is ping.exe, which says nothing about an option it does not know.
	const system32 = join(home, "windows", "System32");
	mkdirSync(system32, { recursive: true });
	copyFileSync(join(env.SystemRoot!, "System32", "PING.EXE"), join(system32, "netstat.exe"));
	env.SystemRoot = join(home, "windows");

	await expect(run(T)).rejects.toThrow();

	expect(log()).toContain("netstat.exe failed: exit code 1");
});

test("a check of a healthy Hub starts no PowerShell", async () => {
	const { run, hub, log } = keeperRig();
	await run(T);
	await hub();

	await run(
		T + MINUTE,
		`const spawnSync = Bun.spawnSync;
		Bun.spawnSync = ((command: string[], options: object) => {
			if (command[0]!.endsWith("powershell.exe")) throw new Error("PowerShell was started");
			return spawnSync(command, options);
		}) as typeof Bun.spawnSync;`,
	);

	expect(log()).not.toContain("failed");
});

test("a keeper that hangs ends itself with 1, so that the launcher can run another", async () => {
	const { env, run } = keeperRig();
	env.HUB_LIMIT_MS = "800";
	// It is busy for some seconds, and hears nothing meanwhile.
	const busy = `globalThis.fetch = () => {
		for (const end = Date.now() + 4000; Date.now() < end;);
		return Promise.reject(new Error("no answer"));
	};`;

	await expect(run(T, busy)).rejects.toThrow("exit code 1:");
});

test("a state that cannot be written is told once, at the second check, and again after it could be", async () => {
	const { run, home, notices, hub } = keeperRig();
	await run(T);
	await hub();
	const block = `${stateOf(home)}.tmp`;

	mkdirSync(block);
	await run(T + MINUTE);
	expect(notices()).toEqual([]); // a scanner may hold the file for a moment
	await run(T + 2 * MINUTE);
	await run(T + 3 * MINUTE);
	expect(notices()).toEqual([expect.stringContaining("cannot write its state")]);
	rmSync(block, { recursive: true });
	await run(T + 4 * MINUTE);
	mkdirSync(block);
	await run(T + 5 * MINUTE);
	await run(T + 6 * MINUTE);
	expect(notices()).toHaveLength(1); // at most one an hour
	rmSync(block, { recursive: true });
	await run(T + 7 * MINUTE);
	mkdirSync(block);
	await run(T + 66 * MINUTE);
	await run(T + 67 * MINUTE);

	expect(notices()).toHaveLength(2);
});

test("a keeper.txt that cannot be written does not cost the check", async () => {
	const { run, hub, home, log } = keeperRig();
	mkdirSync(join(home, ".rigor", "hub", "keeper.txt.tmp"), { recursive: true });

	await run(T);
	expect((await hub()).name).toBe("web-data-hub");
	await run(T + MINUTE);

	expect(log().match(/keeper\.txt cannot be written/g)).toHaveLength(1);
});

/** As when netstat cannot be run or takes too long. */
const noNetstat = `
	const spawnSync = Bun.spawnSync;
	const failed = { exitCode: 1, stdout: Buffer.from(""), stderr: Buffer.from("netstat is out\\nof order") };
	Bun.spawnSync = (command, options) => command[0].endsWith("netstat.exe") ? failed : spawnSync(command, options);
`;

test("when the port cannot be read and no Hub is on record, one is started all the same", async () => {
	const { run, hub, log } = keeperRig();

	await expect(run(T, noNetstat)).rejects.toThrow("exit code 1:");

	expect((await hub()).name).toBe("web-data-hub");
	expect(log()).toContain("netstat is out");
});

test("a check that keeps failing is told once, when 30 seconds have passed since it first failed", async () => {
	const { run, hub, home, env, logFile, notices } = keeperRig();
	await run(T);
	await hub();
	freeze(home);
	env.HUB_CHECK_MS = "100"; // a frozen Hub answers no check, however long one waits
	const fail = (at: number) => expect(run(at, noNetstat)).rejects.toThrow("exit code 1:");

	await fail(T + MINUTE);
	await fail(T + MINUTE + 10_000); // as the keeper that stands in, seconds later
	expect(notices()).toEqual([]);
	await fail(T + 2 * MINUTE);
	await fail(T + 3 * MINUTE);

	expect(notices()).toEqual([
		`The check of the Hub keeps failing: ${env.SystemRoot}\\System32\\netstat.exe failed: netstat is out. See ${logFile}.`,
	]);
});

test("a keeper that hangs in its look at the Hub ends itself sooner", async () => {
	const { env, run } = keeperRig();
	env.HUB_CHECK_LIMIT_MS = "800";
	const busy = `globalThis.fetch = () => {
		for (const end = Date.now() + 4000; Date.now() < end;);
		return Promise.reject(new Error("no answer"));
	};`;

	await expect(run(T, busy)).rejects.toThrow("exit code 1:");
});

test("the limit for the look at the Hub ends with it", async () => {
	const { env, run, hub } = keeperRig();
	await run(T);
	await hub();
	env.HUB_CHECK_LIMIT_MS = "1000";
	// The last thing a check does: it stands for all that comes after the look at the Hub.
	const slowEnd = `const exit = process.exit;
	process.exit = (code) => {
		for (const end = Date.now() + 1200; Date.now() < end;);
		return exit(code);
	};`;

	await run(T + MINUTE, slowEnd);
});

test("a keeper that cannot set a time limit still does its check", async () => {
	const { run, hub, log } = keeperRig();
	const noThreads = `
		import { syncBuiltinESMExports } from "node:module";
		import threads from "node:worker_threads";
		threads.Worker = class {
			constructor() {
				throw new Error("no threads");
			}
		};
		syncBuiltinESMExports();
	`;

	await run(T, noThreads);

	expect((await hub()).name).toBe("web-data-hub");
	expect(log()).toContain("no time limit can be set: no threads");
});

test("a check that fails now and then is told at most once an hour", async () => {
	const { run, hub, home, env, notices } = keeperRig();
	await run(T);
	await hub();
	freeze(home);
	env.HUB_CHECK_MS = "100";
	const fail = (minute: number) => expect(run(T + minute * MINUTE, noNetstat)).rejects.toThrow("exit code 1:");
	// A check that works, by a port listing that can be had again, ends the failure.
	const works = (minute: number) => run(T + minute * MINUTE);

	await fail(1);
	await fail(2);
	await works(10);
	await fail(11);
	await fail(12);
	expect(notices().filter((notice) => notice.includes("keeps failing"))).toHaveLength(1);
	await fail(63);

	expect(notices().filter((notice) => notice.includes("keeps failing"))).toHaveLength(2);
});

test("a check that fails also tells of a state that cannot be written", async () => {
	const { run, hub, home, env, notices } = keeperRig();
	await run(T);
	await hub();
	freeze(home);
	env.HUB_CHECK_MS = "100";
	mkdirSync(`${stateOf(home)}.tmp`);

	await expect(run(T + MINUTE, noNetstat)).rejects.toThrow("exit code 1:");
	await expect(run(T + 2 * MINUTE, noNetstat)).rejects.toThrow("exit code 1:");

	expect(notices()).toEqual([expect.stringContaining("cannot write its state")]);
});

test("a Hub started while the port cannot be read counts no end, and the next waits 30 seconds", async () => {
	const rig = keeperRig();
	const { run, port, home, log } = rig;
	const other = Bun.serve({ hostname: "127.0.0.1", port, fetch: () => new Response("other") });
	onTestFinished(() => other.stop(true));
	const fail = (at: number) => expect(run(at, noNetstat)).rejects.toThrow("exit code 1:");

	await fail(T);
	await hubEnded(rig);
	await fail(T + 10_000); // as the keeper that stands in, seconds later
	expect(log().match(/started the Hub/g)).toHaveLength(1);
	await fail(T + MINUTE);
	await hubEnded(rig);
	await fail(T + MINUTE + 10_000);

	expect(log().match(/started the Hub/g)).toHaveLength(2);
	expect(kept(home).crashes ?? []).toEqual([]);
});

test("a Hub started while the port could not be read counts its end once it has answered", async () => {
	const { run, hub, gone, port, home } = keeperRig();
	await expect(run(T, noNetstat)).rejects.toThrow("exit code 1:");
	await hub();
	await run(T + MINUTE);

	process.kill(holderOf(port)!);
	await gone();
	await run(T + 2 * MINUTE);

	expect(kept(home).crashes).toHaveLength(1);
});

test("notifications that are slow to show are not cut off by the limit for the look at the Hub", async () => {
	const { env, run, hub, notices } = keeperRig();
	await run(T);
	await hub();
	env.HUB_CHECK_LIMIT_MS = "1500";
	const faults = `
		import fs from "node:fs";
		import { syncBuiltinESMExports } from "node:module";
		const faults = [{ service: "a", file: "one" }, { service: "b", file: "two" }];
		globalThis.fetch = async () => Response.json({ name: "web-data-hub", version: "stand-in", faults });
		const append = fs.appendFileSync;
		fs.appendFileSync = (path, ...rest) => {
			if (String(path).endsWith("notices")) for (const end = Date.now() + 1000; Date.now() < end;);
			return append(path, ...rest);
		};
		syncBuiltinESMExports();
	`;

	await run(T + MINUTE, faults);
	await run(T + 2 * MINUTE, faults);

	expect(notices()).toHaveLength(2);
});

test("the limits are 75 s for the look at the Hub and 195 s for the whole check", async () => {
	const { run, home } = keeperRig();
	const limits = join(home, "limits");
	const noted = `
		import fs from "node:fs";
		import { syncBuiltinESMExports } from "node:module";
		import threads from "node:worker_threads";
		threads.Worker = class {
			constructor(code) {
				fs.appendFileSync(${JSON.stringify(limits)}, code + "\\n");
			}
			unref() {}
			terminate() {}
		};
		syncBuiltinESMExports();
	`;

	await run(T, noted);

	expect(readFileSync(limits, "utf8").match(/\d+(?=\))/g)).toEqual(["75000", "195000"]);
});

test("a keeper that stands in seconds later does not make two of a passing hold on the state", async () => {
	const { run, hub, home, notices } = keeperRig();
	await run(T);
	await hub();
	mkdirSync(`${stateOf(home)}.tmp`);

	await run(T + MINUTE);
	await run(T + MINUTE + 10_000);
	expect(notices()).toEqual([]);
	await run(T + 2 * MINUTE);

	expect(notices()).toEqual([expect.stringContaining("cannot write its state")]);
});

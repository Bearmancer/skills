// The keeper's command with a stand-in Hub, or the real one, in a throwaway home folder.
import { expect, onTestFinished, test } from "bun:test";
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createServer } from "node:net";
import { join } from "node:path";
import { isRunning } from "../windows";
import { HUB, sandbox, SHIPPED, throwawayHome } from "./harness";
import { KEEPER, keeperRig, stopStarted, unusedPort } from "./keeper-harness";
import { standIn } from "./stand-in";

const MINUTE = 60_000;
/** Some time of day, from which a test counts the minutes of the keeper's clock. */
const T = Date.parse("2026-12-01T12:00:00Z");
const freeze = (home: string) => writeFileSync(join(home, "stand-hub"), "freeze");
const listening = (port: number) =>
	Bun.connect({ hostname: "127.0.0.1", port, socket: { data() {} } }).then(
		(socket) => (socket.end(), true),
		() => false,
	);

test("a missing Hub is started, and stays after the keeper has ended", async () => {
	const { run, hub, log, notices } = keeperRig();

	await run();

	const { name, pid } = await hub();
	expect(name).toBe("web-data-hub");
	expect(log()).toContain(`started the Hub, process ${pid}`);
	expect(notices()).toEqual([]);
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

test("a Hub that misses two checks in a row is replaced", async () => {
	const { run, hub, home, log, notices } = keeperRig();
	await run(T);
	const { pid } = await hub();
	freeze(home);

	await run(T + MINUTE);
	expect(isRunning(pid)).toBe(true);
	await run(T + 2 * MINUTE);

	expect(isRunning(pid)).toBe(false);
	expect(log()).toContain(`replaced the Hub, process ${pid}`);
	expect(log().match(/started/g)).toHaveLength(2);
	expect(notices()).toEqual([]);
});

test("after sleep, one miss before it and one after it replace nothing", async () => {
	const { run, hub, home } = keeperRig();
	await run(T);
	const { pid } = await hub();
	freeze(home);

	await run(T + MINUTE);
	await run(T + 4 * MINUTE);

	expect(isRunning(pid)).toBe(true);
});

test("a miss, then an answer, then a miss replace nothing", async () => {
	const { run, hub, home } = keeperRig();
	await run(T);
	const { pid } = await hub();

	freeze(home);
	await run(T + MINUTE);
	writeFileSync(join(home, "stand-hub"), "");
	await run(T + 1.5 * MINUTE);
	freeze(home);
	await run(T + 2 * MINUTE);

	expect(isRunning(pid)).toBe(true);
});

/** A keeper that starts the real Hub, whose one service stands at `url`, never at the real one. */
function withRealHub(url = "http://127.0.0.1:9") {
	const rig = keeperRig({ HUB_SCRIPT: HUB });
	const tavily = JSON.parse(readFileSync(SHIPPED, "utf8")).tavily;
	const balance = tavily.balance.map((b: object) => ({ ...b, url: `${url}/usage/tavily` }));
	rig.env.HUB_SETTINGS = join(rig.home, "services.json");
	writeFileSync(rig.env.HUB_SETTINGS, JSON.stringify({ tavily: { ...tavily, url: `${url}/mcp/tavily`, balance } }));
	return { ...rig, keysFile: join(rig.home, ".secrets", "tavily.env") };
}

test("a Hub busy with a slow call is not replaced, and the call is answered", async () => {
	const stand = standIn();
	onTestFinished(() => stand.stop());
	const { run, hub, port, keysFile, log } = withRealHub(stand.url);
	stand.accounts.set("tvly-made-up-slow", { name: "slow", slow: 1500 });
	writeFileSync(keysFile, "L1=tvly-made-up-slow\n");
	await run(T);
	await hub();

	let answered = false;
	const call = fetch(`http://127.0.0.1:${port}/tavily`, {
		method: "POST",
		body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: "tavily_search" } }),
	}).then(async (r) => {
		const body = await r.text();
		answered = true;
		return body;
	});
	while (!stand.calls().length) await Bun.sleep(20);
	await run(T + MINUTE);
	await run(T + 2 * MINUTE);

	expect(answered).toBe(false);
	expect(await call).toContain("answer from slow");
	expect(log().match(/started/g)).toHaveLength(1);
});

for (
	const [what, answer] of [
		["answers", () => new Response("not found", { status: 404 })],
		["never answers", () => new Promise<Response>(() => {})],
	] as const
) {
	test(`another program on the port that ${what} is left alone and named in one notification`, async () => {
		const { run, port, log, notices } = keeperRig();
		const other = Bun.serve({ hostname: "127.0.0.1", port, fetch: answer });
		onTestFinished(() => other.stop(true));

		await run(T);
		await run(T + MINUTE);

		expect(notices()).toEqual([
			`Port ${port} is held by another program: bun (process ${process.pid}). `
			+ "The Hub cannot start until that program lets it go.",
		]);
		expect(log()).toContain(`held by another program: bun (process ${process.pid})`);
		expect(log()).not.toContain("started");
	});
}

test("a frozen Hub that the keeper did not start is never stopped", async () => {
	const { run, home, env, port, notices } = keeperRig();
	freeze(home);
	const other = Bun.spawn([process.execPath, join(import.meta.dir, "stand-hub.ts")], { env, stdout: "ignore" });
	onTestFinished(async () => {
		other.kill();
		await other.exited;
	});
	while (!(await listening(port))) await Bun.sleep(20);

	await run(T);
	await run(T + MINUTE);

	expect(isRunning(other.pid)).toBe(true);
	expect(notices()).toEqual([expect.stringContaining(`bun (process ${other.pid})`)]);
});

test("when the port has been free in between, the next program on it is named again", async () => {
	const { run, port, hub, gone, notices } = keeperRig();
	const take = () => Bun.serve({ hostname: "127.0.0.1", port, fetch: () => new Response("other") });
	let other = take();
	onTestFinished(() => other.stop(true));
	await run(T);
	other.stop(true);
	await run(T + MINUTE);
	process.kill((await hub()).pid);
	await gone();

	other = take();
	await run(T + 2 * MINUTE);

	expect(notices()).toHaveLength(2);
});

/** A keeper with a running Hub, and a way to have that Hub crash and the keeper see it at a time of its clock. */
async function crashing() {
	const rig = keeperRig();
	await rig.run(T);
	const crash = async (at: number) => {
		process.kill((await rig.hub()).pid);
		await rig.gone();
		await rig.run(at);
	};
	return { ...rig, crash };
}

test("three crashes within ten minutes show one notification, and at most one an hour", async () => {
	const { crash, notices, log } = await crashing();

	await crash(T + MINUTE);
	await crash(T + 5 * MINUTE);
	expect(notices()).toEqual([]);
	await crash(T + 10 * MINUTE);
	await crash(T + 11 * MINUTE);

	const notice = expect.stringContaining("The Hub keeps crashing");
	expect(notices()).toEqual([notice]);
	expect(log().match(/, ended/g)).toHaveLength(4);

	await crash(T + 69 * MINUTE);
	await crash(T + 69.5 * MINUTE);
	await crash(T + 70 * MINUTE);
	expect(notices()).toEqual([notice, notice]);
});

test("three crashes spread over more than ten minutes show no notification", async () => {
	const { crash, notices } = await crashing();

	await crash(T + MINUTE);
	await crash(T + 6 * MINUTE);
	await crash(T + 12 * MINUTE);

	expect(notices()).toEqual([]);
});

test("a replaced Hub counts as a crash", async () => {
	const { crash, run, hub, home, notices } = await crashing();
	await crash(T + MINUTE);
	await crash(T + 2 * MINUTE);
	await hub();

	freeze(home);
	await run(T + 3 * MINUTE);
	await run(T + 4 * MINUTE);

	expect(notices()).toEqual([expect.stringContaining("The Hub keeps crashing")]);
});

test("a keys file fault seen at two checks in a row shows one notification, which names the file", async () => {
	const { run, hub, keysFile, notices, log } = withRealHub();
	await run(T);
	await hub();

	await run(T + MINUTE);
	expect(notices()).toEqual([]);
	await run(T + 2 * MINUTE);
	await run(T + 3 * MINUTE);

	expect(notices()).toEqual([`[Hub] tavily is stopped: cannot read ${keysFile}.`]);
	expect(log()).not.toContain("made-up");

	writeFileSync(keysFile, "L1=tvly-made-up-sound\n");
	await run(T + 4 * MINUTE);
	writeFileSync(keysFile, "L1 tvly-made-up-broken\n");
	await run(T + 5 * MINUTE);
	await run(T + 6 * MINUTE);

	expect(notices()).toHaveLength(2);
	expect(notices().join("") + log()).not.toContain("made-up");
});

test("a keys file that is half saved at one check shows no notification", async () => {
	const { run, hub, keysFile, notices } = withRealHub();
	writeFileSync(keysFile, "L1=tvly-made-up-sound\n");
	await run(T);
	await hub();

	for (const [minute, content] of [[1, "L1="], [2, "L1=tvly-made-up-sound\n"], [3, "L1="]] as const) {
		writeFileSync(keysFile, content);
		await run(T + minute * MINUTE);
	}

	expect(notices()).toEqual([]);
});

test("a fault already told is not told again after the Hub has crashed and come back", async () => {
	const { run, hub, gone, notices, log } = withRealHub();
	await run(T);
	await hub();
	await run(T + MINUTE);
	await run(T + 2 * MINUTE);

	process.kill(Number(log().match(/process (\d+)/)![1]));
	await gone();
	await run(T + 3 * MINUTE);
	await hub();
	await run(T + 4 * MINUTE);
	await run(T + 5 * MINUTE);

	expect(notices()).toHaveLength(1);
});

// The task's action, without the task: what wscript.exe runs has no window of its own.
test("the launcher runs the keeper, waits for it and passes its exit code on", async () => {
	const { env, hub, log, home } = keeperRig();
	const launch = () => {
		const script = join(import.meta.dir, "..", "launch.js");
		const wscript = `${env.SystemRoot}\\System32\\wscript.exe`;
		return Bun.spawn([wscript, "//B", "//Nologo", "//E:JScript", script, process.execPath], { env }).exited;
	};

	expect(await launch()).toBe(0);
	const { pid } = await hub();
	expect(log()).toContain(`started the Hub, process ${pid}`);

	rmSync(join(home, ".rigor", "hub", "keeper.json"));
	mkdirSync(join(home, ".rigor", "hub", "keeper.json.tmp")); // so that the keeper cannot save, and fails
	process.kill(pid);
	expect(await launch()).not.toBe(0);
	expect(log()).toContain("keeper: failed");
});

for (const name of ["HUB_SCRIPT", "HUB_NOTIFY_FILE", "HUB_NOW", "HUB_CHECK_MS", "HUB_SHELL_AT"]) {
	test(`the keeper refuses ${name} without a throwaway home`, async () => {
		// Should the guard be lost, this keeper would start a Hub in the throwaway home.
		const home: string = throwawayHome(async () => stopStarted(home));
		const env = sandbox(home, { HUB_PORT: String(unusedPort()), [name]: "1" });

		const proc = Bun.spawn([process.execPath, KEEPER], { env, stdout: "ignore", stderr: "pipe" });

		expect(await new Response(proc.stderr).text()).toContain(`${name} is for tests and needs HUB_HOME`);
		expect(await proc.exited).not.toBe(0);
	});
}

/** A file of the keeper's own, changed to what a step cut short, or a damaged disk, would leave. */
const stateOf = (home: string) => join(home, ".rigor", "hub", "keeper.json");

test("a keeper stopped before it had noted the Hub's start time still replaces that Hub later", async () => {
	const { run, hub, home } = keeperRig();
	await run(T);
	const { pid } = await hub();
	const state = JSON.parse(readFileSync(stateOf(home), "utf8"));
	delete state.hub.started;
	writeFileSync(stateOf(home), JSON.stringify(state));

	await run(T + MINUTE);
	freeze(home);
	await run(T + 2 * MINUTE);
	await run(T + 3 * MINUTE);

	expect(isRunning(pid)).toBe(false);
});

for (const content of ["null", "[]", "{ half"]) {
	test(`a state file that holds ${content} is started over`, async () => {
		const { run, hub, home } = keeperRig();
		mkdirSync(join(home, ".rigor", "hub"), { recursive: true });
		writeFileSync(stateOf(home), content);

		await run(T);

		expect((await hub()).name).toBe("web-data-hub");
	});
}

test("another program on every address, beside the Hub, does not keep a frozen Hub from being replaced", async () => {
	const { run, hub, home, port, notices } = keeperRig();
	await run(T);
	const { pid } = await hub();
	const other = createServer();
	await new Promise<void>((done) => other.listen({ host: "0.0.0.0", port }, done));
	onTestFinished(() => void other.close());
	freeze(home);

	await run(T + MINUTE);
	await run(T + 2 * MINUTE);

	expect(isRunning(pid)).toBe(false);
	expect(notices()).toEqual([]);
});

test("a listener that 127.0.0.1 does not reach leaves the port free for the Hub", async () => {
	const { run, hub, port, notices } = keeperRig();
	const other = createServer();
	await new Promise<void>((done) => other.listen({ host: "::", port, ipv6Only: true }, done));
	onTestFinished(() => void other.close());

	await run(T);

	expect((await hub()).name).toBe("web-data-hub");
	expect(notices()).toEqual([]);
});

test("a Hub that ended with a logoff or a restart of the PC is not a crash", async () => {
	const { env, run, hub, gone, log, notices } = keeperRig();
	await run(T);

	for (const minute of [1, 2, 3]) {
		process.kill((await hub()).pid);
		await gone();
		env.HUB_SHELL_AT = String(T + (minute - 0.5) * MINUTE); // a new shell: the owner has logged on again
		await run(T + minute * MINUTE);
	}

	expect(log().match(/ended with an earlier logon/g)).toHaveLength(3);
	expect(log()).not.toMatch(/, ended\n/);
	expect(notices()).toEqual([]);
});

test("a Hub that ends while the owner stays logged on is told from one that ended with a logoff", async () => {
	const { env, run, hub, gone, log } = keeperRig();
	delete env.HUB_SHELL_AT; // ask Windows when the shell of this session started
	await run();
	const { pid } = await hub();
	process.kill(pid);
	await gone();

	await run();

	expect(log()).toContain(`the Hub, process ${pid}, ended\n`);
});

test("after the clock is set back, a miss from the time before does not count", async () => {
	const { run, hub, home } = keeperRig();
	await run(T);
	const { pid } = await hub();
	freeze(home);

	await run(T + 60 * MINUTE);
	await run(T + MINUTE);

	expect(isRunning(pid)).toBe(true);
});

test("the end of the keeper's Hub is logged also when another Hub already answers", async () => {
	const { run, hub, gone, env, port, log } = keeperRig();
	await run(T);
	const { pid } = await hub();
	process.kill(pid);
	await gone();
	const other = Bun.spawn([process.execPath, join(import.meta.dir, "stand-hub.ts")], { env, stdout: "ignore" });
	onTestFinished(async () => {
		other.kill();
		await other.exited;
	});
	while (!(await listening(port))) await Bun.sleep(20);

	await run(T + MINUTE);

	expect(log()).toContain(`the Hub, process ${pid}, ended`);
});

test("a fault whose notification could not be shown is told at the next check", async () => {
	const { env, run, hub, home, notices, log } = withRealHub();
	await run(T);
	await hub();
	await run(T + MINUTE);
	const file = env.HUB_NOTIFY_FILE!;
	mkdirSync(env.HUB_NOTIFY_FILE = join(home, "cannot-be-written"));

	await expect(run(T + 2 * MINUTE)).rejects.toThrow();
	expect(log()).toContain("keeper: failed");
	env.HUB_NOTIFY_FILE = file;
	await run(T + 3 * MINUTE);

	expect(notices()).toHaveLength(1);
});

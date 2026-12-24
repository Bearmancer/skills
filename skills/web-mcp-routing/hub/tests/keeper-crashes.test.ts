// What the keeper counts as a crash, and when it tells the owner of crashes.
import { expect, onTestFinished, test } from "bun:test";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { freeze, keeperRig, listening, MINUTE, stateOf, T } from "./keeper-harness";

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

test("a Hub that ended with a logoff or a restart of the PC is not a crash", async () => {
	const { env, run, hub, gone, log, notices } = keeperRig();
	await run(T);

	for (const minute of [1, 2, 3]) {
		process.kill((await hub()).pid);
		await gone();
		env.HUB_LOGON_AT = String(T + (minute - 0.5) * MINUTE); // the owner has logged on again
		await run(T + minute * MINUTE);
	}

	expect(log().match(/ended with an earlier logon/g)).toHaveLength(3);
	expect(log()).not.toMatch(/, ended\n/);
	expect(notices()).toEqual([]);
});

// Session 0, which services and some shells run in, has no logon whose time could be read.
const noLogon = Bun.spawnSync([
	`${process.env.SystemRoot}\\System32\\WindowsPowerShell\\v1.0\\powershell.exe`,
	"-NoProfile",
	"-NonInteractive",
	"-Command",
	"[Diagnostics.Process]::GetCurrentProcess().SessionId",
]).stdout.toString().trim() === "0";

test.skipIf(noLogon)("the logon time that Windows gives lies between long ago and now", async () => {
	const { env, run, hub, gone, log, home } = keeperRig();
	delete env.HUB_LOGON_AT; // ask Windows
	await run();
	const { pid } = await hub();
	process.kill(pid);
	await gone();

	await run();

	expect(log()).toContain(`the Hub, process ${pid}, ended\n`);
	// The same end, of a Hub on record from the first moment of 1970: only a real time can lie after it.
	const next = (await hub()).pid;
	writeFileSync(stateOf(home), JSON.stringify({ hub: { pid: next, at: 1 } }));
	process.kill(next);
	await gone();
	await run();
	expect(log()).toContain(`the Hub, process ${next}, ended with an earlier logon`);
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

test("a logon time that cannot be read still has the Hub started again, and its end counts as a crash", async () => {
	const { env, run, hub, gone, log, home } = keeperRig();
	delete env.HUB_LOGON_AT; // ask Windows
	// The reading compiles a few lines, which needs a folder for temporary files: a file is none.
	writeFileSync(join(home, "not-a-folder"), "");
	env.TEMP = env.TMP = join(home, "not-a-folder");
	await run();
	const { pid } = await hub();
	process.kill(pid);
	await gone();

	await run();

	expect((await hub()).pid).not.toBe(pid);
	expect(log()).toContain("keeper: the logon time could not be read");
	expect(log()).toContain(`the Hub, process ${pid}, ended\n`);
});

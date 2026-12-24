// What the keeper counts as a crash, and when it tells the owner of crashes.
import { expect, onTestFinished, test } from "bun:test";
import { join } from "node:path";
import { freeze, keeperRig, listening, MINUTE, T } from "./keeper-harness";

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

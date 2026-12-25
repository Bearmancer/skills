// What the keeper counts as a crash, and when it tells the owner of crashes.
import { expect, test } from "bun:test";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { powershell } from "../windows";
import { freeze, keeperRig, listening, MINUTE, standHub, stateOf, T } from "./keeper-harness";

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

const notice = (home: string, times: number) =>
	`The Hub keeps crashing: ${times} times within ten minutes. See ${join(home, ".rigor", "hub", "hub.log")}.`;

/** Sets down in the keeper's state what earlier checks would have noted, in place of running them. */
function noted(home: string, earlier: { crashes: number[]; crashNoticeAt?: number }) {
	const state = JSON.parse(readFileSync(stateOf(home), "utf8"));
	writeFileSync(stateOf(home), JSON.stringify({ ...state, ...earlier }));
}

test("three crashes within ten minutes show one notification", async () => {
	const { crash, notices, log, home } = await crashing();

	await crash(T + MINUTE);
	await crash(T + 5 * MINUTE);
	expect(notices()).toEqual([]);
	await crash(T + 10.9 * MINUTE); // nine minutes and fifty-four seconds after the first

	expect(notices()).toEqual([notice(home, 3)]);
	await crash(T + 11.9 * MINUTE); // a minute later, again with three crashes within ten minutes

	expect(notices()).toEqual([notice(home, 3)]);
	expect(log().match(/, ended/g)).toHaveLength(4);
});

test("after a notification that the Hub keeps crashing, the next one waits an hour", async () => {
	const { crash, notices, log, home } = await crashing();
	noted(home, { crashNoticeAt: T + 10.9 * MINUTE, crashes: [60, 61, 62].map((minute) => T + minute * MINUTE) });

	await crash(T + 70.5 * MINUTE); // three within ten minutes, and less than an hour after the notification
	expect(notices()).toEqual([]);
	await crash(T + 70.95 * MINUTE); // an hour after the notification, and within ten minutes of the crash at 61

	expect(notices()).toEqual([notice(home, 4)]);
	expect(log().match(/, ended/g)).toHaveLength(2);
});

test("three crashes that are ten minutes apart from first to last show no notification", async () => {
	const { crash, notices } = await crashing();

	await crash(T + MINUTE);
	await crash(T + 6 * MINUTE);
	await crash(T + 11 * MINUTE);

	expect(notices()).toEqual([]);
});

test("a replaced Hub counts as a crash", async () => {
	const { env, run, hub, home, notices } = await crashing();
	await hub();
	noted(home, { crashes: [T + MINUTE, T + 2 * MINUTE] });

	freeze(home);
	env.HUB_CHECK_MS = "100"; // a frozen Hub answers no check, however long one waits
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
const noLogon = Bun.spawnSync([...powershell, "-Command", "[Diagnostics.Process]::GetCurrentProcess().SessionId"])
	.stdout.toString().trim() === "0";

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
	standHub(env);
	while (!(await listening(port))) await Bun.sleep(20);

	await run(T + MINUTE);

	expect(log()).toContain(`the Hub, process ${pid}, ended`);
});

test("a logon time that cannot be read still has the Hub started again, and its end counts as a crash", async () => {
	const { env, run, hub, gone, log } = keeperRig();
	delete env.HUB_LOGON_AT; // ask Windows
	await run();
	const { pid } = await hub();
	process.kill(pid);
	await gone();

	await run(
		undefined,
		`const ffi = require("bun:ffi");
		const { dlopen } = ffi;
		ffi.dlopen = (library, calls) => {
			if (library.endsWith("wtsapi32.dll")) throw new Error("the library cannot be opened");
			return dlopen(library, calls);
		};`,
	);

	expect((await hub()).pid).not.toBe(pid);
	expect(log()).toContain("keeper: the logon time could not be read: the library cannot be opened");
	expect(log()).toContain(`the Hub, process ${pid}, ended\n`);
});

test("a logon time after now, from a clock since set back, does not hide a crash", async () => {
	const { env, run, hub, gone, log } = keeperRig();
	await run(T);
	process.kill((await hub()).pid);
	await gone();
	env.HUB_LOGON_AT = String(T + 60 * MINUTE);

	await run(T + MINUTE);

	expect(log()).toMatch(/, ended\n/);
	expect(log()).not.toContain("earlier logon");
});

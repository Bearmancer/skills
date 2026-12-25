// What the keeper does with a bad update: a Hub that keeps crashing is undone, and a broken keeper is not followed.
import { expect, test } from "bun:test";
import { readFileSync, writeFileSync } from "node:fs";
import { isRunning } from "../windows";
import { stateOf, updateRig } from "./keeper-harness";

type Rig = ReturnType<typeof updateRig>;

/** A Hub that answers on trial, on a spare port, and ends as soon as it is started for real. */
const crashing = (text: string) => `if (!process.env.HUB_TRIAL) process.exit(1);\n${text}`;

/** Waits until the Hub that the keeper started last has ended. */
async function ended({ log }: Rig) {
	const pid = Number([...log().matchAll(/started the Hub, process (\d+)/g)].at(-1)![1]);
	while (isRunning(pid)) await Bun.sleep(20);
}

test("an update that crashes three times is undone, the owner is told, and it is not tried again", async () => {
	const rig = updateRig();
	const { install, tick, change, hub, log, logFile, notices } = rig;
	const { version: old } = await install();

	const bad = change("hub.ts", crashing);
	await tick(1);
	for (const minute of [2, 3, 4]) {
		await tick(minute);
		await ended(rig);
	}
	await tick(5);
	await tick(6);

	expect((await hub()).version).toBe(old);
	expect(log().match(/trying version/g)).toHaveLength(1);
	expect(notices()).toEqual([
		`The Hub's update ${bad} crashed three times within ten minutes and was undone. `
		+ `The last good version is back. See ${logFile}.`,
	]);
});

test("a bad update on top of one that has not had its ten minutes goes back to the last good one", async () => {
	const rig = updateRig();
	const { install, tick, change, hub, home } = rig;
	const { version: old } = await install();
	change("says.ts");
	await tick(1);
	await tick(2);
	await hub();

	change("hub.ts", crashing);
	await tick(3);
	await tick(4);
	await ended(rig);
	// As after two of its three crashes.
	const state = JSON.parse(readFileSync(stateOf(home), "utf8"));
	state.fresh.ends = 2;
	writeFileSync(stateOf(home), JSON.stringify(state));
	await tick(5);

	expect((await hub()).version).toBe(old);
});

test("crashes after the first ten minutes do not undo an update", async () => {
	const { install, tick, change, hub, crash, notices } = updateRig();
	await install();
	const next = change("says.ts");
	await tick(1);
	await tick(2);
	await hub();

	for (const minute of [13, 14, 15]) {
		await crash();
		await tick(minute);
		await hub();
	}

	expect((await hub()).version).toBe(next);
	expect(notices()).toEqual([expect.stringContaining("keeps crashing")]);
});

test("a broken new keeper leaves the old one in charge", async () => {
	const { install, tick, change, hub, crash, inCharge, logFile, notices } = updateRig();
	const { version: old } = await install();
	const next = change("keeper.ts", () => "this is no keeper (\n");
	await tick(1);
	await tick(2);
	await hub();

	await tick(12);
	await crash();
	await tick(13);
	await hub();
	await tick(14); // it is not tried again

	expect((await hub()).version).toBe(next); // the old keeper keeps the new Hub
	expect(inCharge()).toEqual([old]);
	expect(notices()).toEqual([
		`The keeper in the Hub's update ${next} failed. The old keeper stays in charge. See ${logFile}.`,
	]);
});

test("a keeper in charge that fails leaves the check to the one before it", async () => {
	const { install, tick, change, hub, crash, inCharge } = updateRig();
	const { version: old } = await install();
	// It makes the one check that proves it, and fails at every one after.
	const next = change("keeper.ts", (text) => `if (!process.env.HUB_PROVING) process.exit(1);\n${text}`);
	await tick(1);
	await tick(2);
	await hub();
	await tick(12);
	expect(inCharge()).toEqual([next, old]);
	await crash();

	await tick(13);

	expect((await hub()).version).toBe(next);
});

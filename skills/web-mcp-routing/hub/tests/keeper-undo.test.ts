// What the keeper does with a bad update: a Hub that keeps crashing is undone, and a broken keeper is not followed.
import { expect, test } from "bun:test";
import { cpSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { crashing, hubEnded, kept, MINUTE, setState, T, updateRig } from "./keeper-harness";

test("an update that crashes three times is undone, the owner is told, and it is not tried again", async () => {
	const rig = updateRig();
	const { install, tick, change, hub, log, logFile, notices } = rig;
	const { version: old } = await install();

	const bad = change("hub.ts", crashing);
	await tick(1);
	for (const minute of [2, 3, 4]) {
		await tick(minute);
		await hubEnded(rig);
	}
	await tick(5);
	await tick(6);

	expect((await hub()).version).toBe(old);
	expect(log().match(/trying version/g)).toHaveLength(1);
	expect(notices()).toEqual([
		`The Hub's update ${bad} crashed three times before it had run for ten minutes and was undone. `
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
	await hubEnded(rig);
	setState(home, (state) => (state.fresh.ends = 2)); // as after two of its three crashes
	await tick(5);

	expect((await hub()).version).toBe(old);
});

test("a bad update is undone however late it is checked again, as after the PC has slept", async () => {
	const rig = updateRig();
	const { install, tick, change, hub } = rig;
	const { version: old } = await install();
	change("hub.ts", crashing);
	await tick(1);
	await tick(2);

	for (const minute of [600, 601, 602]) {
		await hubEnded(rig);
		await tick(minute);
	}

	expect((await hub()).version).toBe(old);
});

test("a restart of the PC is no crash of an update, and leaves it on trial", async () => {
	const rig = updateRig();
	const { install, tick, change, hub, home, env, log } = rig;
	const { version: old } = await install();
	change("hub.ts", crashing);
	await tick(1);
	await tick(2);
	await hubEnded(rig);

	env.HUB_LOGON_AT = String(T + 5 * MINUTE);
	await tick(6);
	expect(log()).toContain("ended with an earlier logon");
	expect(kept(home).fresh.ends).toBe(0);
	setState(home, (state) => (state.fresh.ends = 2));
	await hubEnded(rig);
	await tick(7);

	expect((await hub()).version).toBe(old);
});

test("crashes after ten answered checks do not undo an update", async () => {
	const { install, tick, change, hub, crash, home, notices } = updateRig();
	await install();
	const next = change("says.ts");
	await tick(1);
	await tick(2);
	await hub();
	setState(home, (state) => (state.fresh.checks = 9));
	await tick(3);

	for (const minute of [4, 5, 6]) {
		await crash();
		await tick(minute);
		await hub();
	}

	expect((await hub()).version).toBe(next);
	expect(notices()).toEqual([expect.stringContaining("keeps crashing")]);
});

test("a broken new keeper leaves the old one in charge", async () => {
	const { install, tick, change, hub, crash, inCharge, home, log, logFile, notices } = updateRig();
	const { version: old } = await install();
	const next = change("keeper.ts", () => "this is no keeper (\n");
	await tick(1);
	await tick(2);
	await hub();

	setState(home, (state) => (state.fresh.checks = 9));
	await tick(12);
	await crash();
	await tick(13);
	await hub();
	await tick(14); // the second try
	await tick(15); // it is not tried again

	expect((await hub()).version).toBe(next); // the old keeper keeps the new Hub
	expect(inCharge()).toEqual([old]);
	expect(log().match(/failed, and the old one stays in charge/g)).toHaveLength(2);
	expect(notices()).toEqual([
		`The keeper in the Hub's update ${next} failed. The old keeper stays in charge. See ${logFile}.`,
	]);
});

test("a keeper in charge that fails leaves the check to the one before it, and the owner is told once", async () => {
	const { install, tick, change, hub, crash, inCharge, home, log, logFile, notices } = updateRig();
	const { version: old } = await install();
	// It makes the one check that proves it, and fails at every one after.
	const next = change("keeper.ts", (text) => `if (!process.env.HUB_PROVING) process.exit(1);\n${text}`);
	await tick(1);
	await tick(2);
	await hub();
	setState(home, (state) => (state.fresh.checks = 9));
	await tick(12);
	expect(inCharge()).toEqual([next, old]);
	expect(notices()).toEqual([]);
	await crash();

	await tick(13);
	expect(notices()).toEqual([]);
	await tick(14);

	expect((await hub()).version).toBe(next);
	expect(notices()).toEqual([
		`The keeper in the Hub's update ${next} no longer works. The one before it checks in its place. See ${logFile}.`,
	]);
	expect(log().match(/does the check in place of/g)).toHaveLength(1);
});

test("an empty keeper is not put in charge", async () => {
	const { install, tick, change, hub, inCharge, home, log } = updateRig();
	const { version: old } = await install();
	change("keeper.ts", () => "");
	await tick(1);
	await tick(2);
	await hub();
	setState(home, (state) => (state.fresh.checks = 9));

	await tick(12);

	expect(inCharge()).toEqual([old]);
	expect(log()).toContain("failed, and the old one stays in charge");
});

test("a new keeper that fails to prove itself once is tried again", async () => {
	const { install, tick, change, hub, inCharge, home, notices } = updateRig();
	const { version: old } = await install();
	const next = change("keeper.ts", (text) =>
		`const fs = require("node:fs");
		const mark = process.env.HUB_HOME + "/tried";
		if (process.env.HUB_PROVING && !fs.existsSync(mark)) {
			fs.writeFileSync(mark, "");
			process.exit(1);
		}
		${text}`);
	await tick(1);
	await tick(2);
	await hub();
	setState(home, (state) => (state.fresh.checks = 9));
	await tick(12);
	expect(inCharge()).toEqual([old]);

	await tick(13);

	expect(inCharge()).toEqual([next, old]);
	expect(notices()).toEqual([]);
});

test("what a new keeper that fails has written to the state is put right", async () => {
	const { install, tick, change, hub, home } = updateRig();
	await install();
	const next = change(
		"keeper.ts",
		() =>
			`require("node:fs").writeFileSync(process.env.HUB_HOME + "/.rigor/hub/keeper.json", "{}");
		process.exit(1);`,
	);
	await tick(1);
	await tick(2);
	await hub();
	setState(home, (state) => (state.fresh.checks = 9));

	await tick(12);

	expect(kept(home).runs).toBe(next);
});

test("after a fallback has handed over, it is the keeper before the new one", async () => {
	const { install, breakKeeperInCharge, change, stage, tick, hub, inCharge, home } = updateRig();
	const { version: old } = await install();
	breakKeeperInCharge(old);
	const next = change("says.ts");
	stage();
	await tick(1);
	await hub();
	setState(home, (state) => (state.fresh.checks = 9));

	await tick(2);

	expect(inCharge()).toEqual([next, old]);
});

test("a fallback that takes charge itself names no broken keeper before it", async () => {
	const { install, breakKeeperInCharge, tick, inCharge } = updateRig();
	const { version: old } = await install();
	breakKeeperInCharge(old);

	await tick(1);

	expect(inCharge()).toEqual([old]);
});

test("a new keeper whose check ends with only a notification not shown is proven", async () => {
	const { install, tick, change, hub, inCharge, home } = updateRig();
	const { version: old } = await install();
	const next = change("keeper.ts", (text) => `if (process.env.HUB_PROVING) process.exit(11);\n${text}`);
	await tick(1);
	await tick(2);
	await hub();
	setState(home, (state) => (state.fresh.checks = 9));

	await tick(12);

	expect(inCharge()).toEqual([next, old]);
});

test("one passing failure of the keeper in charge is not told, and two in a row are", async () => {
	const { install, tick, home, notices, change } = updateRig();
	// The keeper in charge fails while there is a file `fail`, and the one before it, from the folder of another name,
	// does not.
	change("keeper.ts", (text) =>
		`if (!import.meta.dir.endsWith("ffffffffffff") && import.meta.dir.includes("copies")
	&& require("node:fs").existsSync(process.env.HUB_HOME + "/fail")) process.exit(1);
${text}`);
	const { version: old } = await install();
	const folder = join(home, ".rigor", "hub");
	cpSync(join(folder, "copies", old), join(folder, "copies", "ffffffffffff"), { recursive: true });
	writeFileSync(join(folder, "keeper.txt"), `${old}\nffffffffffff\n`);
	const fail = join(home, "fail");

	writeFileSync(fail, "");
	await tick(1);
	expect(notices()).toEqual([]);
	rmSync(fail);
	await tick(2);
	writeFileSync(fail, "");
	await tick(3);
	expect(notices()).toEqual([]);
	await tick(4);

	expect(notices()).toEqual([expect.stringContaining("no longer works")]);
});

test("a keeper.txt that cannot be written at the hand-over costs nothing but the hand-over", async () => {
	const { install, tick, change, hub, home, log, notices, inCharge } = updateRig();
	const { version: old } = await install();
	change("says.ts");
	await tick(1);
	await tick(2);
	await hub();
	setState(home, (state) => (state.fresh.checks = 9));
	const block = join(home, ".rigor", "hub", "keeper.txt.tmp");
	mkdirSync(block);

	await tick(3);
	await tick(4);
	await tick(5);

	expect(inCharge()[0]).toBe(old);
	expect(log()).not.toContain("is now in charge");
	expect(log().match(/keeper\.txt cannot be written/g)).toHaveLength(1);
	expect(notices()).toEqual([]);
	rmSync(block, { recursive: true });
	await tick(6);
	expect(inCharge()[0]).not.toBe(old);
	expect(log()).toContain("is now in charge");
});

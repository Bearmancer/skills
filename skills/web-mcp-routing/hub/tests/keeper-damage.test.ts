// A copy that the keeper runs from and that no longer holds what it is named after, as after a damaged disk.
import { expect, test } from "bun:test";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { versionOf } from "../version";
import { kept, setState, updateRig } from "./keeper-harness";

const copyOf = (home: string, version: string) => join(home, ".rigor", "hub", "copies", version);
const empty = (home: string, version: string, name: string) => writeFileSync(join(copyOf(home, version), name), "");

/** A keeper whose Hub has just been swapped to a new version, which has not proven itself. */
async function swapped() {
	const rig = updateRig();
	const { version: old } = await rig.install();
	rig.change("says.ts");
	const next = rig.stage();
	await rig.tick(1);
	await rig.hub();
	return { ...rig, old, next };
}

test("a damaged file in the running copy is copied anew from the installed files", async () => {
	const { install, tick, crash, hub, home } = updateRig();
	const { version } = await install();
	empty(home, version, "forward.ts");
	await crash();

	await tick(1);

	expect((await hub()).version).toBe(version);
	expect(versionOf(copyOf(home, version))).toBe(version);
});

test("with the keeper itself damaged, the installed keeper checks and copies anew", async () => {
	const { install, tick, crash, hub, home, log } = updateRig();
	const { version } = await install();
	empty(home, version, "settings.ts");
	await crash();

	await tick(1);

	expect((await hub()).version).toBe(version);
	expect(log()).toContain("every saved copy of the keeper failed");
	expect(versionOf(copyOf(home, version))).toBe(version);
});

test("a copy damaged right after a swap is copied anew, and its end does not count against the version", async () => {
	const { next, tick, crash, hub, home, notices } = await swapped();
	setState(home, (state) => (state.fresh.ends = 2)); // one more would undo the update
	empty(home, next, "forward.ts");
	await crash();

	await tick(2);

	expect((await hub()).version).toBe(next);
	expect(kept(home).fresh.ends).toBe(2);
	expect(kept(home).rejected).toBeUndefined();
	expect(notices()).toEqual([]);
});

test("a damaged copy that the installed files have moved past gives way to the one before it", async () => {
	const { old, next, change, tick, crash, hub, home, log } = await swapped();
	change("says.ts", (text) => `${text}\n// later\n`);
	empty(home, next, "forward.ts");
	await crash();

	await tick(2);

	expect((await hub()).version).toBe(old);
	expect(log()).toContain(`the copy of version ${next} is damaged: version ${old} runs instead`);
	expect(kept(home).fresh).toBeUndefined();
	expect(kept(home).rejected).toBeUndefined();
});

test("an undone update goes back to a last good copy that is whole", async () => {
	const { old, change, tick, crash, hub, home } = await swapped();
	change("says.ts", (text) => text.replace(/\n\/\/ changed\n$/, "")); // the installed files are the old version again
	setState(home, (state) => (state.fresh.ends = 2));
	empty(home, old, "forward.ts");
	await crash();

	await tick(2);

	expect((await hub()).version).toBe(old);
	expect(versionOf(copyOf(home, old))).toBe(old);
});

test("a copy damaged while it waits for its swap is copied anew before it runs", async () => {
	const { install, change, stage, tick, hub, home, notices } = updateRig();
	await install();
	change("says.ts");
	const next = stage();
	empty(home, next, "forward.ts");

	await tick(1);

	expect((await hub()).version).toBe(next);
	expect(versionOf(copyOf(home, next))).toBe(next);
	expect(notices()).toEqual([]);
});

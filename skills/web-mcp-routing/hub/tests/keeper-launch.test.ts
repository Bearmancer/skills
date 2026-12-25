// The launcher, which the scheduled task runs: which keeper it runs, and what it takes for a success.
import { expect, test } from "bun:test";
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { versionOf } from "../version";
import { updateRig } from "./keeper-harness";

for (
	const [what, pointer] of [
		["is missing", undefined],
		["is empty", ""],
		["names no copy", "000000000000\n111111111111\n"],
	] as const
) {
	test(`the launcher runs the installed keeper when keeper.txt ${what}`, async () => {
		const { launcher, installed, home, tick, hub, inCharge } = updateRig();
		launcher();
		if (pointer !== undefined) writeFileSync(join(home, ".rigor", "hub", "keeper.txt"), pointer);

		await tick(0);

		expect((await hub()).version).toBe(versionOf(installed));
		expect(inCharge()).toEqual([versionOf(installed)]);
	});
}

test("an empty keeper in charge leaves the check to the one before it", async () => {
	const { install, home, tick, hub, crash } = updateRig();
	const { version: old } = await install();
	const folder = join(home, ".rigor", "hub");
	mkdirSync(join(folder, "copies", "eeeeeeeeeeee"));
	writeFileSync(join(folder, "copies", "eeeeeeeeeeee", "keeper.ts"), "");
	writeFileSync(join(folder, "keeper.txt"), `eeeeeeeeeeee\n${old}\n`);
	await crash();

	await tick(1);

	expect((await hub()).version).toBe(old);
});

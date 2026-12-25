// A copy that the keeper runs from and that no longer holds what it is named after, as after a damaged disk.
import { expect, test } from "bun:test";
import { appendFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { versionOf } from "../version";
import { hubEnded, kept, setState, updateRig } from "./keeper-harness";

const copyOf = (home: string, version: string) => join(home, ".rigor", "hub", "copies", version);
const empty = (home: string, version: string, name: string) => writeFileSync(join(copyOf(home, version), name), "");
const unchanged = (text: string) => text.replace(/\n\/\/ changed\n$/, "");

/** Code for a keeper's preload that stands in for one call of node:fs, which `body` makes; `real` is the call itself. */
const patched = (name: string, body: string) => `
	import fs from "node:fs";
	import { syncBuiltinESMExports } from "node:module";
	const real = fs.${name};
	fs.${name} = ${body};
	syncBuiltinESMExports();
`;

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
	change("says.ts", unchanged); // the installed files are the old version again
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

/** As while a virus scanner holds a file of a copy, for as long as one check lasts. */
const held = patched(
	"readFileSync",
	`(path, ...rest) => {
		if (/copies.*forward\\.ts$/.test(String(path))) throw Object.assign(new Error("held"), { code: "EBUSY" });
		return real(path, ...rest);
	}`,
);

test("a copy that cannot be read for a moment is not taken for damaged", async () => {
	const { install, change, checkBy, home } = updateRig();
	const { version: old } = await install();
	const bad = change("says.ts");
	setState(home, (state) => (state.rejected = [bad]));

	await checkBy(1, held);

	expect(kept(home).runs).toBe(old);
});

test("a Hub is started from a copy that cannot be read just now, not from another version", async () => {
	const { install, change, checkBy, crash, hub, home } = updateRig();
	const { version: old } = await install();
	change("says.ts");
	await crash();

	await checkBy(1, held);

	expect((await hub()).version).toBe(old);
	expect(kept(home).runs).toBe(old);
});

test("a damaged copy is run rather than a version that was rejected", async () => {
	const { install, change, tick, crash, hub, home } = updateRig();
	const { version: old } = await install();
	const bad = change("says.ts");
	setState(home, (state) => (state.rejected = [bad]));
	empty(home, old, "task.ps1"); // the Hub does not need it
	await crash();

	await tick(1);

	await hub();
	expect(kept(home).runs).toBe(old);
});

test("a damaged running copy does not spare an update its trial and swap", async () => {
	const { install, change, tick, hub, home, log } = updateRig();
	const { version: old } = await install();
	const next = change("says.ts");
	empty(home, old, "forward.ts"); // the Hub that runs has loaded it long ago

	await tick(1);
	await tick(2);

	expect((await hub()).version).toBe(next);
	expect(log()).toContain(`trying version ${next}`);
	expect(kept(home).fresh.good).toBe(old);
});

test("old files put back while the new version's copy is damaged are swapped in", async () => {
	const { old, next, change, tick, hub, home } = await swapped();
	change("says.ts", unchanged);
	empty(home, next, "forward.ts");

	await tick(2);
	await tick(3);

	expect((await hub()).version).toBe(old);
});

test("a copy that cannot be copied anew gives way to the last good one", async () => {
	const { old, next, checkBy, crash, hub, log } = await swapped().then((rig) => {
		empty(rig.home, rig.next, "forward.ts");
		return rig;
	});
	await crash();
	const full = patched(
		"copyFileSync",
		`(from, to, ...rest) => {
			if (String(to).includes("${next}")) throw Object.assign(new Error("disk full"), { code: "ENOSPC" });
			return real(from, to, ...rest);
		}`,
	);

	await checkBy(2, full);
	await checkBy(3, full);

	expect((await hub()).version).toBe(old);
	expect(log().match(new RegExp(`the copy of version ${next} cannot be made: disk full`, "g"))).toHaveLength(1);
});

test("an update that writes into its own folder and crashes is undone", async () => {
	const rig = updateRig();
	const { install, tick, change, hub, notices } = rig;
	const { version: old } = await install();
	const bad = change(
		"hub.ts",
		(text) =>
			`if (!process.env.HUB_TRIAL) {
	require("node:fs").writeFileSync(import.meta.dir + "/left.txt", "x");
	process.exit(1);
}
${text}`,
	);

	await tick(1);
	for (const minute of [2, 3, 4, 5]) {
		await tick(minute);
		await hubEnded(rig);
	}
	await tick(6);

	expect((await hub()).version).toBe(old);
	expect(notices()).toContainEqual(expect.stringContaining(`update ${bad} crashed three times`));
});

test("a version run without a trial, as the only one left, is proven and named like any update", async () => {
	const { old, next, change, tick, crash, hub, home, notices, logFile, inCharge } = await swapped();
	const later = change("says.ts", (text) => `${text}\n// later\n`);
	setState(home, (state) => (state.fresh.ends = 2));
	empty(home, old, "forward.ts");
	await crash();

	await tick(2);

	expect((await hub()).version).toBe(later);
	expect(notices()).toEqual([
		`The Hub's update ${next} crashed three times before it had run for ten minutes and was undone. `
		+ `The copy of the last good version is damaged: version ${later} runs. See ${logFile}.`,
	]);
	await tick(3);
	expect(kept(home).fresh.good).toBe(old);
	expect(inCharge()[0]).toBe(old);
});

test("the keeper of a damaged copy does not take over", async () => {
	const { old, next, change, tick, home, inCharge } = await swapped();
	change("says.ts", (text) => `${text}\n// later\n`);
	setState(home, (state) => (state.fresh.checks = 9));
	empty(home, next, "forward.ts");

	await tick(2);

	expect(inCharge()[0]).toBe(old);
});

/** A file that stays unreadable, as on a bad sector: one that ends in this line, until it is written anew. */
const badSector = patched(
	"readFileSync",
	`(path, ...rest) => {
		const data = real(path, ...rest);
		if (String(data).endsWith("// bad sector")) throw Object.assign(new Error("bad sector"), { code: "EIO" });
		return data;
	}`,
);
const spoil = (home: string, version: string) =>
	appendFileSync(join(copyOf(home, version), "forward.ts"), "// bad sector");

test("a file that stays unreadable is copied anew from the installed files", async () => {
	const { install, checkBy, crash, hub, home } = updateRig();
	const { version } = await install();
	spoil(home, version);
	await crash();

	await checkBy(1, badSector);
	await hub();
	await checkBy(2, badSector);

	expect(versionOf(copyOf(home, version))).toBe(version);
});

test("a proven copy that stays unreadable gives way to the whole one before it, and the owner is told", async () => {
	const { old, next, change, checkBy, crash, hub, home, notices, logFile } = await swapped();
	const bad = change("says.ts", (text) => `${text}\n// later\n`);
	setState(home, (state) => {
		delete state.fresh;
		state.rejected = [bad];
	});
	writeFileSync(join(home, ".rigor", "hub", "keeper.txt"), `${next}\n${old}\n`);
	spoil(home, next);
	await crash();

	await checkBy(2, badSector);
	await hub();
	await crash();
	await checkBy(3, badSector);

	expect((await hub()).version).toBe(old);
	expect(kept(home).runs).toBe(old);
	expect(notices()).toEqual([
		`The copy of the Hub's version ${next} is damaged: version ${old} runs instead. See ${logFile}.`,
	]);
});

test("right after a swap, ends while the copy cannot be read do not count against the version", async () => {
	const { next, checkBy, crash, hub, home } = await swapped();
	setState(home, (state) => (state.fresh.ends = 2)); // one more would undo the update
	spoil(home, next);
	await crash();

	await checkBy(2, badSector);
	await hub();
	await crash();
	await checkBy(3, badSector);

	expect((await hub()).version).toBe(next);
	expect(kept(home).fresh.ends).toBe(2);
	expect(kept(home).rejected).toBeUndefined();
});

test("a copy that was copied anew is given its time anew when it next cannot be read", async () => {
	const { install, change, checkBy, crash, hub, home } = updateRig();
	const { version: old } = await install();
	spoil(home, old);
	await checkBy(1, badSector);
	await checkBy(2, badSector);
	change("says.ts");
	await crash();

	await checkBy(3, held);

	expect((await hub()).version).toBe(old);
	expect(kept(home).runs).toBe(old);
});

test("a copy that reads again is given its time anew when it next cannot be read", async () => {
	const { install, change, checkBy, crash, hub, home } = updateRig();
	const { version: old } = await install();
	await checkBy(1, held);
	await checkBy(2, "");
	change("says.ts");
	await crash();

	await checkBy(3, held);

	expect((await hub()).version).toBe(old);
	expect(kept(home).runs).toBe(old);
});

test("a damaged copy whose folder is held is written into", async () => {
	const { install, checkBy, crash, hub, home } = updateRig();
	const { version } = await install();
	empty(home, version, "forward.ts");
	await crash();
	// Removing it takes its files, and then fails for the folder.
	const heldFolder = patched(
		"rmSync",
		`(path, options) => {
			if (!String(path).endsWith("${version}")) return real(path, options);
			for (const name of fs.readdirSync(path)) real(path + "/" + name);
			throw Object.assign(new Error("held"), { code: "EBUSY" });
		}`,
	);

	await checkBy(1, heldFolder);

	expect((await hub()).version).toBe(version);
	expect(versionOf(copyOf(home, version))).toBe(version);
});

test("an update whose copy cannot be made costs no check, is logged once and then told once", async () => {
	const { install, change, checkBy, log, logFile, notices } = updateRig();
	await install();
	const next = change("says.ts");
	const full = patched(
		"copyFileSync",
		`(from, to, ...rest) => {
			if (String(to).includes("${next}")) throw Object.assign(new Error("disk full"), { code: "ENOSPC" });
			return real(from, to, ...rest);
		}`,
	);

	await checkBy(1, full); // the new files are seen
	await checkBy(2, full);
	expect(notices()).toEqual([]); // a disk may be full for a moment
	await checkBy(3, full);
	await checkBy(4, full);

	expect(log().match(/cannot be made: disk full/g)).toHaveLength(1);
	expect(notices()).toEqual([
		`The Hub's update ${next} cannot be copied, and is tried again at each check. See ${logFile}.`,
	]);
});

test("that a rejected version leaves only a damaged copy to run is logged once", async () => {
	const { install, change, checkBy, crash, home, log } = updateRig();
	const { version: old } = await install();
	const bad = change("says.ts");
	setState(home, (state) => (state.rejected = [bad]));
	empty(home, old, "task.ps1"); // the Hub does not need it
	await crash();

	await checkBy(1, "");
	await crash();
	await checkBy(2, "");

	expect(log().match(/runs from a damaged copy/g)).toHaveLength(1);
});

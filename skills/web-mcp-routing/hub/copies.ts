// The copies of the installed files that the Hub and its keeper run from: one folder a version, under `copies` in the
// Hub's own folder. keeper.txt there names the copy whose keeper is in charge, and on its second line the one before it,
// which launch.js runs when the first fails.
import {
	copyFileSync,
	existsSync,
	mkdirSync,
	readdirSync,
	readFileSync,
	renameSync,
	rmSync,
	writeFileSync,
} from "node:fs";
import { join } from "node:path";
import { folder } from "./log";
import { filesOf, versionOf } from "./version";

/** How a keeper ends when it has done its check to the end: DONE, or UNTOLD when a notification could not be shown.
 *  Any other code, such as the 0 of an empty file, is a keeper that failed. launch.js has the same two numbers. */
export const DONE = 10;
export const UNTOLD = 11;

const copies = join(folder, "copies");
export const hubOf = (version: string) => join(copies, version, "hub.ts");
export const keeperOf = (version: string) => join(copies, version, "keeper.ts");

/** The version of the installed files; nothing while there is no Hub to read there, as in the middle of an install. */
export function versionAt(installed: string): string | undefined {
	try {
		return existsSync(join(installed, "hub.ts")) ? versionOf(installed) : undefined;
	} catch {
		return undefined;
	}
}

/** Whether the files of the copy still hash to its name: not when one is missing. Nothing when they cannot be read just
 *  now, as while a virus scanner holds one, which says nothing of the copy. */
export function isWhole(version: string): boolean | undefined {
	try {
		return versionOf(join(copies, version)) === version;
	} catch (error) {
		return (error as { code?: string }).code === "ENOENT" ? false : undefined;
	}
}

/** Copy the installed files as this version. False when they changed on the way, so that they are no copy of it. */
export function copyIn(installed: string, version: string): boolean {
	const copy = join(copies, version);
	if (isWhole(version)) return true;
	// Under another name until it is whole, so that a copy cut short is never run.
	const partly = `${copy}.tmp`;
	rmSync(partly, { recursive: true, force: true });
	mkdirSync(partly, { recursive: true });
	for (const name of filesOf(installed)) copyFileSync(join(installed, name), join(partly, name));
	if (versionOf(partly) !== version) return false;
	try {
		rmSync(copy, { recursive: true, force: true });
		renameSync(partly, copy);
		return true;
	} catch {
		// The folder is held, and the try to remove it may have emptied it: its files are written into it.
		mkdirSync(copy, { recursive: true });
		for (const name of filesOf(partly)) copyFileSync(join(partly, name), join(copy, name));
		return isWhole(version) === true;
	}
}

/** Remove every copy but these. One that is still held is tried again at the next check. */
export function prune(keep: (string | undefined)[]) {
	for (const name of readdirSync(copies)) {
		if (keep.includes(name)) continue;
		try {
			rmSync(join(copies, name), { recursive: true, force: true });
		} catch {
			// held by a process that has not yet gone
		}
	}
}

const pointer = join(folder, "keeper.txt");

/** The version whose keeper is in charge, and then the one before it, as far as there are any. */
export function inCharge(): string[] {
	try {
		return readFileSync(pointer, "utf8").split("\n").filter(Boolean);
	} catch {
		return [];
	}
}

export function putInCharge(version: string, before = "") {
	writeFileSync(`${pointer}.tmp`, `${version}\n${before}\n`);
	renameSync(`${pointer}.tmp`, pointer);
}

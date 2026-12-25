// The Hub's own folder, and the one log in it, which the Hub and the keeper both write. At a mebibyte the log becomes
// the one old copy, in place of the copy before. Should both reach that at the same moment, the old copy may be lost:
// only old lines are at stake.
import { appendFileSync, mkdirSync, renameSync, statSync } from "node:fs";
import { join } from "node:path";
import { config } from "./settings";

export const folder = join(config.home, ".rigor", "hub");
mkdirSync(folder, { recursive: true });
export const logFile = join(folder, "hub.log");

const FULL = 1024 * 1024;

export function log(line: string) {
	if (config.trial) return;
	try {
		if (statSync(logFile).size >= FULL) renameSync(logFile, `${logFile}.old`);
	} catch {
		// no log yet, or one that cannot be moved just now: the line is written all the same
	}
	try {
		appendFileSync(logFile, `${new Date().toISOString()} ${line}\n`);
	} catch {
		console.error(line); // an unwritable log must not cost the app its answer
	}
}

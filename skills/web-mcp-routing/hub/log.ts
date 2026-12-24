// The Hub's own folder, and the one log in it, which the Hub and the keeper both write.
import { appendFileSync, mkdirSync, renameSync, statSync } from "node:fs";
import { join } from "node:path";
import { config } from "./settings";

export const folder = join(config.home, ".rigor", "hub");
mkdirSync(folder, { recursive: true });
export const logFile = join(folder, "hub.log");

// Past a megabyte the log is set aside as the Hub or the keeper starts; one old log is kept.
try {
	if (statSync(logFile).size > 2 ** 20) renameSync(logFile, `${logFile}.old`);
} catch {
	// No log yet, or one that cannot be moved just now: the next start tries again.
}

export function log(line: string) {
	try {
		appendFileSync(logFile, `${new Date().toISOString()} ${line}\n`);
	} catch {
		console.error(line); // an unwritable log must not cost the app its answer
	}
}

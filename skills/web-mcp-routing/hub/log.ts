// The Hub's own folder, and the one log in it, which the Hub and the keeper both write.
import { appendFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { config } from "./settings";

export const folder = join(config.home, ".rigor", "hub");
mkdirSync(folder, { recursive: true });
export const logFile = join(folder, "hub.log");

export function log(line: string) {
	try {
		appendFileSync(logFile, `${new Date().toISOString()} ${line}\n`);
	} catch {
		console.error(line); // an unwritable log must not cost the app its answer
	}
}

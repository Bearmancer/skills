// One notification to the owner. A test has them written to a file instead, one JSON string a line.
import { appendFileSync } from "node:fs";
import { join } from "node:path";
import { log } from "./log";
import { config } from "./settings";
import { COMMAND_MS, powershell } from "./windows";

/** Throws when the notification could not be shown, so that the keeper does not take the owner to have been told. */
export async function notify(text: string) {
	if (config.notifyFile) return appendFileSync(config.notifyFile, `${JSON.stringify(text)}\n`);
	const script = join(import.meta.dir, "toast.ps1");
	const toast = Bun.spawn([...powershell, "-ExecutionPolicy", "Bypass", "-File", script], {
		env: { ...process.env, HUB_TOAST: text },
		stdin: "ignore",
		stdout: "ignore",
		stderr: "pipe",
		windowsHide: true,
		timeout: COMMAND_MS,
	});
	if (await toast.exited) {
		const why = await new Response(toast.stderr).text();
		log(`keeper: the notification "${text}" was not shown: ${why}`);
		throw new Error(why);
	}
}

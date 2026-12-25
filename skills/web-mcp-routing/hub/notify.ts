// One notification to the owner. A test has them written to a file instead, one JSON string a line.
import { appendFileSync } from "node:fs";
import { log } from "./log";
import { config } from "./settings";
import { COMMAND_MS, powershell } from "./windows";

/** Throws when the notification could not be shown, so that the keeper does not take the owner to have been told. */
export async function notify(text: string) {
	if (config.notifyFile) return appendFileSync(config.notifyFile, `${JSON.stringify(text)}\n`);
	const toast = Bun.spawn([...powershell, "-ExecutionPolicy", "Bypass", "-File", config.toastScript], {
		env: { ...process.env, HUB_TOAST: text },
		stdin: "ignore",
		stdout: "pipe",
		stderr: "pipe",
		windowsHide: true,
		timeout: COMMAND_MS,
	});
	const code = await toast.exited;
	if (code) {
		// One that is ended for taking too long says nothing.
		const why = await new Response(toast.stderr).text() || `exit code ${code}`;
		throw new Error(`the notification "${text}" was not shown: ${why}`);
	}
	// With notifications switched off nothing fails, so the script prints the setting. Each notification is sent once,
	// so this line comes once for it.
	// https://learn.microsoft.com/uwp/api/windows.ui.notifications.toastnotifier.setting
	const setting = (await new Response(toast.stdout).text()).trim();
	if (setting && setting !== "Enabled") {
		log(`keeper: Windows is set not to show this notification (${setting}): ${text}`);
	}
}

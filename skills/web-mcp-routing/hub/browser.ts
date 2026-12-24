// A browser session without a number of its own stays with the key it was opened on. Where each app's browser tools
// last ran is remembered, so that the first one to run on another key can say that the session is gone.
import type { Key } from "./keys";
import { records } from "./records";
import { says } from "./says";
import type { Service } from "./settings";

const browsers = records<{ key: string; label: string }>("browsers.json", "browsers");

/** Note that a tool has run on a key, and return the line to say when it was a browser tool that last ran on another.
 *  `app` is the app's session, or nothing under a protocol without sessions. */
export function browserEnded(service: Service, app: string, tool: string, key: Key): string | undefined {
	if (!service.browser || !new RegExp(service.browser.tools).test(tool)) return undefined;
	const id = `${service.name} ${app}`;
	const before = browsers.get(id);
	browsers.set(id, { key: key.id, label: key.label });
	return before && before.key !== key.id ? says.browserEnded(service.name, before.label) : undefined;
}

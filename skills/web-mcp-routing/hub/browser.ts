// A browser session without a number of its own stays with the key it was opened on. Where each app's browser tools
// last ran is remembered, so that the first one to run on another key can say that the session is gone.
import { type Key, labelOf, type Owner, ownerOf } from "./keys";
import { records } from "./records";
import { says } from "./says";
import type { Service } from "./settings";
import { state } from "./state";

const browsers = records<Owner>("browsers.json", "browsers");

/** Note that a tool has run on a key, and return the line to say when it was a browser tool that last ran on another.
 *  `app` is the app's session, or nothing under the protocol revision without sessions. There all apps share one record
 *  for each service, since nothing tells them apart: after a switch only the first app to use a browser gets the line.
 *  The record stays, and nothing is said, when the last one names another key and this reply comes after the calls have
 *  left its own, as that of a long call may, or is a failure, whose line waits for a call that works. */
export function browserEnded(
	service: Service,
	app: string,
	tool: string,
	keys: Key[],
	key: Key,
	failed = false,
): string | undefined {
	if (!service.browser || !new RegExp(service.browser.tools).test(tool)) return undefined;
	const id = `${service.name} ${app}`;
	const before = browsers.get(id);
	const moved = before && before.key !== key.id;
	if (moved && (failed || state.inUse[service.name] !== key.id)) return undefined;
	browsers.set([id], ownerOf(key));
	return moved ? says.browserEnded(service.name, labelOf(keys, before)) : undefined;
}

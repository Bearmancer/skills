// The marks: which key is exhausted, invalid or nearly empty, until when, and what a balance changes about that. They
// are kept by the key's fingerprint.
import type { Key } from "./keys";
import { log } from "./log";
import { config, type Service } from "./settings";
import { type Mark, save, state } from "./state";
import type { Found, Kind, Standing } from "./verdict";

export const markOf = (key: Key): Mark | undefined => state.marks[key.id];

/** How long a new mark lasts: the default length when invalid; else the service's own length, or until its reset date
 *  when that is near enough to be one. A date already past says nothing, so the balance is read again after the grace. */
function lasting(service: Service, kind: Kind, reset?: number): number {
	if (kind === "invalid") return config.markMs;
	if (service.markMs !== undefined) return service.markMs;
	const ahead = reset === undefined ? undefined : reset - Date.now();
	if (ahead !== undefined && ahead <= 0) return config.graceMs;
	return ahead !== undefined && ahead <= 32 * 864e5 ? ahead : config.markMs;
}

export function mark(service: Service, key: Key, { kind, left, reset }: Found) {
	const old = markOf(key);
	// The same verdict again does not push a running mark back.
	const running = old?.kind === kind && old.until > Date.now();
	const until = running ? old.until : Date.now() + lasting(service, kind, reset);
	const untold = kind === "invalid" && (running ? old.untold : true);
	state.marks[key.id] = { kind, until, left, untold };
	// A new mark says more about the key than a doubt did.
	if (!running) delete state.doubted?.[key.id];
	save();
	if (!running) log(`${service.name} key ${key.label} marked ${kind} until ${new Date(until).toISOString()}`);
}

export function unmark({ name }: Service, key: Key) {
	if (!markOf(key)) return;
	delete state.marks[key.id];
	save();
	log(`${name} key ${key.label} unmarked`);
}

/** Make the key's mark say what its balance says. False when the balance proves nothing. */
export function correct(service: Service, key: Key, found: Standing): boolean {
	// A service that hides the figure still knows the key.
	if (found.kind === "hidden" && markOf(key)?.kind === "invalid") {
		unmark(service, key);
		return true;
	}
	if (found.kind === "unknown" || found.kind === "hidden") return false;
	// A balance that never judges credit says of a key only whether it is invalid.
	if (service.byRefusal && found.kind !== "invalid") {
		if (markOf(key)?.kind === "invalid") unmark(service, key);
	} else if (found.kind === "good") unmark(service, key);
	else mark(service, key, { ...found, kind: found.kind });
	return true;
}

/** The labels of invalid keys that no tool reply has named yet; taking them counts as naming them. */
export function takeUntold(keys: Key[]): string[] {
	const untold = keys.filter((key) => markOf(key)?.untold);
	for (const key of untold) markOf(key)!.untold = false;
	if (untold.length) save();
	return untold.map((key) => key.label);
}

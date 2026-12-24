// The keys and their marks. Keys are read from the owner's keys file for a service; the key in use and the marks are
// kept in the Hub's own folder, by fingerprint, so that they survive a restart. Nothing here writes a key anywhere.
import { appendFileSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { readBalance } from "./balance";
import { config, type Service } from "./settings";
import { type Kind, standing } from "./verdict";

export type Key = { label: string; key: string; fp: string };
/** `left`: what a nearly empty key has. `untold`: an invalid key that no tool reply has named yet. */
export type Mark = { kind: Kind; until: number; left?: number; untold?: boolean };

const folder = join(config.home, ".rigor", "hub");
mkdirSync(folder, { recursive: true });
const stateFile = join(folder, "state.json");

type State = { inUse: Record<string, string>; marks: Record<string, Mark> };
const state: State = load();
function load(): State {
	try {
		return JSON.parse(readFileSync(stateFile, "utf8"));
	} catch {
		return { inUse: {}, marks: {} }; // a key that was marked fails once and is marked again
	}
}
function save() {
	writeFileSync(`${stateFile}.tmp`, JSON.stringify(state));
	renameSync(`${stateFile}.tmp`, stateFile);
}

export function log(line: string) {
	appendFileSync(join(folder, "hub.log"), `${new Date().toISOString()} ${line}\n`);
}

const fingerprint = (key: string) => new Bun.CryptoHasher("sha256").update(key).digest("hex").slice(0, 12);

export class KeysFault extends Error {
	constructor(readonly file: string) {
		super(`cannot read ${file}`);
	}
}

/** The `LABEL=key` lines of a keys file; none when it is missing, unreadable or not UTF-8. */
function parse(path: string): Key[] {
	let text: string;
	try {
		text = new TextDecoder("utf-8", { fatal: true }).decode(readFileSync(path));
	} catch {
		return [];
	}
	return text.split(/\r?\n/).flatMap((line) => {
		const [, label, key] = line.match(/^\s*([^#=\s][^=]*)=\s*(\S.*?)\s*$/) ?? [];
		return label && key ? [{ label: label.trim(), key, fp: fingerprint(key) }] : [];
	});
}

/** A service's keys, read afresh each time so that an edit counts at once. */
export async function readKeys(name: string): Promise<Key[]> {
	const path = join(config.home, ".secrets", `${name}.env`);
	let keys = parse(path);
	const current = state.inUse[name];
	// Without the key in use, the file may be half saved: look once more before leaving that key.
	if (current && !keys.some((key) => key.fp === current)) {
		await Bun.sleep(1000);
		keys = parse(path);
	}
	if (!keys.length) throw new KeysFault(path);
	return keys;
}

export const markOf = (name: string, key: Key): Mark | undefined => state.marks[`${name}/${key.fp}`];

export function mark(name: string, key: Key, kind: Kind, left?: number) {
	const old = markOf(name, key);
	// The same verdict again does not push a running mark back.
	const running = old?.kind === kind && old.until > Date.now();
	const until = running ? old.until : Date.now() + config.week;
	const untold = kind === "invalid" && (running ? old.untold : true);
	state.marks[`${name}/${key.fp}`] = { kind, until, left, untold };
	save();
	if (!running) log(`${name} key ${key.label} marked ${kind} until ${new Date(until).toISOString()}`);
}

/** The labels of invalid keys that no tool reply has named yet; taking them counts as naming them. */
export function takeUntold(name: string, keys: Key[]): string[] {
	const untold = keys.filter((key) => markOf(name, key)?.untold);
	for (const key of untold) markOf(name, key)!.untold = false;
	if (untold.length) save();
	return untold.map((key) => key.label);
}

/** The keys a call may use, best first: those without a mark from the key in use onwards, then the nearly empty, the
 *  fullest first. */
export function usable(name: string, keys: Key[]): Key[] {
	const from = Math.max(0, keys.findIndex((key) => key.fp === state.inUse[name]));
	const unmarked = [...keys.slice(from), ...keys.slice(0, from)].filter((key) => !markOf(name, key));
	const low = keys.filter((key) => markOf(name, key)?.kind === "low");
	return [...unmarked, ...low.sort((a, b) => markOf(name, b)!.left! - markOf(name, a)!.left!)];
}

/** A mark whose time is up is checked against the balance: cleared, set again, or kept for another hour. */
async function endDue(name: string, service: Service, key: Key) {
	const due = () => {
		const found = markOf(name, key);
		return found && found.until <= Date.now() ? found : undefined;
	};
	if (!due()) return;
	const found = standing(await readBalance(name, service, key));
	const old = due();
	if (!old) return; // another call has settled it
	if (found.kind === "good") {
		delete state.marks[`${name}/${key.fp}`];
		log(`${name} key ${key.label} unmarked`);
	} else if (found.kind === "unknown") old.until = Date.now() + config.hour;
	else return mark(name, key, found.kind, found.left);
	save();
}

/** The best key this call has not tried. It becomes the key in use, which changes only by being left. */
export async function pick(name: string, service: Service, keys: Key[], tried: Set<string>): Promise<Key | undefined> {
	await Promise.all(keys.map((key) => endDue(name, service, key)));
	const key = usable(name, keys).find((key) => !tried.has(key.fp));
	if (key && state.inUse[name] !== key.fp) {
		state.inUse[name] = key.fp;
		save();
		log(`${name} now on key ${key.label}`);
	}
	return key;
}

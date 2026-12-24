// The keys and their marks. Keys are read from the owner's keys file for a service; the key in use and the marks are
// kept in the Hub's own folder, by fingerprint, so that they survive a restart. Nothing here writes a key anywhere.
import { appendFileSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { readBalance } from "./balance";
import { config, type Service } from "./settings";
import { type Kind, standing } from "./verdict";

/** `id` names the key of this service, by its fingerprint, wherever it must be told apart without quoting it. */
export type Key = { label: string; key: string; id: string };
/** `left`: what a nearly empty key has. `untold`: an invalid key that no tool reply has named yet. */
export type Mark = { kind: Kind; until: number; left?: number; untold?: boolean };

const folder = join(config.home, ".rigor", "hub");
mkdirSync(folder, { recursive: true });
const stateFile = join(folder, "state.json");

export function log(line: string) {
	try {
		appendFileSync(join(folder, "hub.log"), `${new Date().toISOString()} ${line}\n`);
	} catch {
		console.error(line); // an unwritable log must not cost the app its answer
	}
}

type State = { inUse: Record<string, string>; marks: Record<string, Mark> };
const state: State = load();
function load(): State {
	try {
		const saved = JSON.parse(readFileSync(stateFile, "utf8"));
		if (saved?.inUse && saved.marks) return saved;
		throw new Error("not a state");
	} catch (error) {
		// Starting over costs little: a key that was marked fails once and is marked again.
		if ((error as { code?: string }).code !== "ENOENT") log("state file could not be read, started over");
		return { inUse: {}, marks: {} };
	}
}
function save() {
	try {
		writeFileSync(`${stateFile}.tmp`, JSON.stringify(state));
		renameSync(`${stateFile}.tmp`, stateFile);
	} catch (error) {
		log(`cannot write its state: ${(error as Error).message}`);
	}
}

const fingerprintOf = (key: string) => new Bun.CryptoHasher("sha256").update(key).digest("hex").slice(0, 12);

export class KeysFault extends Error {
	constructor(readonly file: string) {
		super(`cannot read ${file}`);
	}
}

/** The `LABEL=key` lines of a keys file; none when it is missing, unreadable or not UTF-8. */
function parse(path: string, service: string): Key[] {
	let text: string;
	try {
		text = new TextDecoder("utf-8", { fatal: true }).decode(readFileSync(path));
	} catch {
		return [];
	}
	return text.split(/\r?\n/).flatMap((line) => {
		// A value that begins with "=" is the tail of a bare key that ends in "==", not a key.
		const [, label, key] = line.match(/^\s*([^#=\s][^=]*)=\s*([^=\s].*?)\s*$/) ?? [];
		return label && key ? [{ label: label.trim(), key, id: `${service}/${fingerprintOf(key)}` }] : [];
	});
}

const keysPath = (service: string) => join(config.home, ".secrets", `${service}.env`);

/** The services whose keys file gives no key just now. */
export const keysFaults = (services: string[]) =>
	services.flatMap((service) => {
		const file = keysPath(service);
		return parse(file, service).length ? [] : [{ service, file }];
	});

/** A service's keys, read afresh each time so that an edit counts at once. */
export async function readKeys({ name }: Service): Promise<Key[]> {
	const path = keysPath(name);
	let keys = parse(path, name);
	const current = state.inUse[name];
	const gone = () => current !== undefined && !keys.some((key) => key.id === current);
	// Without the key in use, the file may be half saved: look once more before leaving that key.
	if (gone()) {
		await Bun.sleep(1000);
		keys = parse(path, name);
		if (keys.length && gone() && state.inUse[name] === current) {
			delete state.inUse[name];
			save();
		}
	}
	if (!keys.length) throw new KeysFault(path);
	return keys;
}

export const markOf = (key: Key): Mark | undefined => state.marks[key.id];

export function mark({ name }: Service, key: Key, kind: Kind, left?: number) {
	const old = markOf(key);
	// The same verdict again does not push a running mark back.
	const running = old?.kind === kind && old.until > Date.now();
	const until = running ? old.until : Date.now() + config.markMs;
	const untold = kind === "invalid" && (running ? old.untold : true);
	state.marks[key.id] = { kind, until, left, untold };
	save();
	if (!running) log(`${name} key ${key.label} marked ${kind} until ${new Date(until).toISOString()}`);
}

/** The labels of invalid keys that no tool reply has named yet; taking them counts as naming them. */
export function takeUntold(keys: Key[]): string[] {
	const untold = keys.filter((key) => markOf(key)?.untold);
	for (const key of untold) markOf(key)!.untold = false;
	if (untold.length) save();
	return untold.map((key) => key.label);
}

/** The keys a call may use, best first: those without a mark from the key in use onwards, then the nearly empty, the
 *  fullest first. */
export function usable({ name }: Service, keys: Key[]): Key[] {
	const from = Math.max(0, keys.findIndex((key) => key.id === state.inUse[name]));
	const unmarked = [...keys.slice(from), ...keys.slice(0, from)].filter((key) => !markOf(key));
	const low = keys.filter((key) => markOf(key)?.kind === "nearly empty");
	return [...unmarked, ...low.sort((a, b) => markOf(b)!.left! - markOf(a)!.left!)];
}

/** A mark whose time is up is checked against the balance: cleared, set again, or kept a while longer. */
async function endDue(service: Service, key: Key) {
	const due = () => {
		const mark = markOf(key);
		return mark && mark.until <= Date.now() ? mark : undefined;
	};
	if (!due()) return;
	const balance = standing(await readBalance(service, key));
	const ended = due();
	if (!ended) return; // another call has settled it
	if (balance.kind === "good") {
		delete state.marks[key.id];
		log(`${service.name} key ${key.label} unmarked`);
	} else if (balance.kind === "unknown" || balance.kind === "hidden") ended.until = Date.now() + config.graceMs;
	else return mark(service, key, balance.kind, balance.left);
	save();
}

/** Make this the key in use. */
export function use({ name }: Service, key: Key) {
	if (state.inUse[name] === key.id) return;
	state.inUse[name] = key.id;
	save();
	log(`${name} now on key ${key.label}`);
}

/** The best key not yet tried. It becomes the key in use, which changes only by being left, unless `move` is off. */
export async function pick(service: Service, keys: Key[], tried: Set<string>, move = true): Promise<Key | undefined> {
	await Promise.all(keys.map((key) => endDue(service, key)));
	const key = usable(service, keys).find((key) => !tried.has(key.id));
	if (key && move) use(service, key);
	return key;
}

/** Leave a key in doubt: the next calls use the next one without a mark, and calls that failed together move once.
 *  Returns the label of the key they use, when it is another. */
export function leave(service: Service, keys: Key[], key: Key): string | undefined {
	const at = keys.findIndex((other) => other.id === key.id);
	const next = [...keys.slice(at + 1), ...keys.slice(0, at)].find((other) => !markOf(other));
	if (next && state.inUse[service.name] === key.id) use(service, next);
	return keys.find((other) => other.id === state.inUse[service.name] && other.id !== key.id)?.label;
}

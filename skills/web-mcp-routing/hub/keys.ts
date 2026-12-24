// The keys and their marks. Keys are read from the owner's keys file for a service; the key in use and the marks are
// kept in the Hub's own folder, by fingerprint, so that they survive a restart. Nothing here writes a key anywhere.
import { appendFileSync, mkdirSync, readFileSync, renameSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { accepted, readBalance } from "./balance";
import { config, type Service } from "./settings";
import { type Found, type Kind, type Standing, standing } from "./verdict";

/** `id` names the key of this service, by its fingerprint, wherever it must be told apart without quoting it. */
export type Key = { label: string; key: string; fingerprint: string; id: string };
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

/** `doubted`: a service's key that was left in doubt with only nearly empty keys to go to. `lists`: the last tool list
 *  of each service, by the page asked for. */
type State = {
	inUse: Record<string, string>;
	marks: Record<string, Mark>;
	doubted?: Record<string, string>;
	lists?: Record<string, Record<string, object>>;
};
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

/** What a header value may hold (RFC 9110, section 5.5). The runtime's refusal of anything else quotes the value. */
const CARRIED = /^[\t\x20-\x7e\x80-\xff]+$/;

/** The key in a line's value: what stands between its quotes, or all of it, either way without a comment after it.
 *  Quotes and spaces are the file's, not the key's: sent along, they would hide the key from the scrubbing. Nothing
 *  when a header cannot carry it, a quote is left over at either end, or the line holds only a comment. */
function keyIn(value: string): string | undefined {
	const [, , quoted] = value.match(/^(["'])(.*?)\1(?:\s+#.*)?$/) ?? [];
	const key = (quoted ?? value.replace(/\s+#.*$/, "")).trim();
	return CARRIED.test(key) && !/^["'#]|["']$/.test(key) ? key : undefined;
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
		const [, label, written] = line.match(/^\s*([^#=\s][^=]*)=\s*([^=\s].*?)\s*$/) ?? [];
		const key = written && keyIn(written);
		if (!label || !key) return [];
		const fingerprint = fingerprintOf(key);
		return [{ label: label.trim(), key, fingerprint, id: `${service}/${fingerprint}` }];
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

/** A keys file written within the last second may be half saved: wait the second out and read it again. Nothing when
 *  the file has been quiet, or no longer reads. */
export async function readAgain(service: Service): Promise<Key[] | undefined> {
	const written = statSync(keysPath(service.name), { throwIfNoEntry: false })?.mtimeMs ?? 0;
	const age = Math.max(0, Date.now() - written);
	if (age >= 1000) return undefined;
	await Bun.sleep(1000 - age);
	return readKeys(service).catch(() => undefined);
}

export const markOf = (key: Key): Mark | undefined => state.marks[key.id];

/** How long a new mark lasts: the default length when invalid; else the service's own length, or until its reset date
 *  when that is near enough to be one. */
function lasting(service: Service, kind: Kind, reset?: number): number {
	if (kind === "invalid") return config.markMs;
	const ahead = (reset ?? 0) - Date.now();
	return service.markMs ?? (ahead > 0 && ahead <= 32 * 864e5 ? ahead : config.markMs);
}

export function mark(service: Service, key: Key, { kind, left, reset }: Found) {
	const old = markOf(key);
	// The same verdict again does not push a running mark back.
	const running = old?.kind === kind && old.until > Date.now();
	const until = running ? old.until : Date.now() + lasting(service, kind, reset);
	const untold = kind === "invalid" && (running ? old.untold : true);
	state.marks[key.id] = { kind, until, left, untold };
	// A new mark says more about the key than the doubt did.
	if (!running && state.doubted?.[service.name] === key.id) delete state.doubted[service.name];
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

/** The keys a call may use, best first: those without a mark from the key in use onwards, then the nearly empty, the
 *  fullest first. */
export function usable({ name }: Service, keys: Key[]): Key[] {
	const last = (key: Key) => Number(key.id === state.doubted?.[name]);
	const from = Math.max(0, keys.findIndex((key) => key.id === state.inUse[name]));
	const unmarked = [...keys.slice(from), ...keys.slice(0, from)].filter((key) => !markOf(key));
	const low = keys.filter((key) => markOf(key)?.kind === "nearly empty");
	// A key left in doubt for the nearly empty ones stands behind them all: the sort keeps the order of the rest.
	return [...unmarked, ...low.sort((a, b) => markOf(b)!.left! - markOf(a)!.left!)].sort((a, b) => last(a) - last(b));
}

/** A mark whose time is up is checked against the balance: cleared, set again, or kept a while longer. A service that
 *  marks by refusal alone ends it by the clock, and the next call decides. */
async function endDue(service: Service, key: Key) {
	const due = () => {
		const held = markOf(key);
		return held && held.until <= Date.now() ? held : undefined;
	};
	if (!due()) return;
	if (service.byRefusal) return unmark(service, key);
	const found = standing(await readBalance(service, key));
	const ended = due();
	if (!ended || correct(service, key, found)) return; // another call may have settled it
	ended.until = Date.now() + config.graceMs;
	save();
}

/** The last such check of each service: calls that arrive while it runs wait for it. */
const revivals = new Map<string, { at: number; done: Promise<unknown> }>();

/** Every key of a service invalid at once, where it has two or more, is taken for a fault at the service: check again,
 *  now and then. Without a balance to read, the call itself is the check. */
async function revive(service: Service, keys: Key[]) {
	if (keys.length < 2) return;
	let last = revivals.get(service.name);
	const due = !last || Date.now() - last.at >= config.recheckMs;
	if (due && keys.every((key) => markOf(key)?.kind === "invalid")) {
		const done = Promise.all(keys.map(async (key) => {
			if (!service.balance.length || accepted(await readBalance(service, key, true))) unmark(service, key);
		}));
		revivals.set(service.name, last = { at: Date.now(), done });
	}
	await last?.done;
}

/** When each key's balance was last read after a call. */
const watched = new Map<string, number>();

/** For a service that runs into debt instead of refusing: read the balance beside the work, not after a failure. */
export async function watch(service: Service, key: Key) {
	if (service.watchMs === undefined || Date.now() - (watched.get(key.id) ?? -Infinity) < service.watchMs) return;
	watched.set(key.id, Date.now());
	const found = standing(await readBalance(service, key, true));
	if (found.kind === "hidden") leave(service, await readKeys(service), key);
	else correct(service, key, found);
}

/** Before a key is chosen: end the marks that are due and, for a request that has sent no key yet, check a service whose
 *  keys are all invalid. */
async function refresh(service: Service, keys: Key[], tried: Set<string>) {
	await Promise.all(keys.map((key) => endDue(service, key)));
	if (!tried.size) await revive(service, keys);
}

/** Make this the key in use. */
export function use({ name }: Service, key: Key) {
	// With a key that is not short in use again, the doubt that sent the work to the short ones is over.
	if (!markOf(key) && state.doubted?.[name]) {
		delete state.doubted[name];
		save();
	}
	if (state.inUse[name] === key.id) return;
	state.inUse[name] = key.id;
	save();
	log(`${name} now on key ${key.label}`);
}

/** The best key not yet tried. It becomes the key in use, which changes only by being left, unless `move` is off. */
export async function pick(service: Service, keys: Key[], tried: Set<string>, move = true): Promise<Key | undefined> {
	await refresh(service, keys, tried);
	const key = usable(service, keys).find((key) => !tried.has(key.id));
	if (key && move) use(service, key);
	return key;
}

/** A key to list tools with: one whose balance read has just been accepted, since some services answer an invalid key
 *  with a short list. Without a balance to read, any key not marked invalid. Listing moves no work. */
export async function pickForListing(service: Service, keys: Key[], tried: Set<string>): Promise<Key | undefined> {
	await refresh(service, keys, tried);
	const spent = keys.filter((key) => markOf(key)?.kind === "exhausted");
	const [first, ...rest] = [...usable(service, keys), ...spent].filter((key) => !tried.has(key.id));
	if (!service.balance.length) return first;
	const proven = async (key: Key) => {
		const reads = await readBalance(service, key);
		if (standing(reads).kind === "invalid") mark(service, key, { kind: "invalid" });
		return accepted(reads) ? key : undefined;
	};
	// One read usually does. Without it the others are read together, so that a slow balance host cannot hold a listing.
	return (first && await proven(first)) ?? (await Promise.all(rest.map(proven))).find((key) => key);
}

export const savedList = ({ name }: Service, page: string): object | undefined => state.lists?.[name]?.[page];

export function saveList({ name }: Service, page: string, list: object) {
	if (JSON.stringify(state.lists?.[name]?.[page]) === JSON.stringify(list)) return;
	((state.lists ??= {})[name] ??= {})[page] = list;
	save();
}

/** Leave a key in doubt: the next calls use the next one without a mark, and calls that failed together move once.
 *  Returns the label of the key they use, when it is another. */
export function leave(service: Service, keys: Key[], key: Key): string | undefined {
	const at = keys.findIndex((other) => other.id === key.id);
	const unmarked = [...keys.slice(at + 1), ...keys.slice(0, at)].find((other) => !markOf(other));
	// With no unmarked key left, the fullest nearly empty one.
	const next = unmarked ?? usable(service, keys).find((other) => other.id !== key.id);
	// With no key in use, the one that was has left the file while this call ran.
	if (next && (state.inUse[service.name] ?? key.id) === key.id) {
		if (!unmarked) (state.doubted ??= {})[service.name] = key.id;
		use(service, next);
	}
	return keys.find((other) => other.id === state.inUse[service.name] && other.id !== key.id)?.label;
}

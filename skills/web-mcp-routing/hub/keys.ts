// The owner's keys files. A file is read afresh for each call, and nothing here writes a key anywhere.
import { readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { log } from "./log";
import { config, type Service } from "./settings";
import { save, state } from "./state";

/** `id` names the key of this service, by its fingerprint, wherever it must be told apart without quoting it. */
export type Key = { label: string; key: string; fingerprint: string; id: string };

/** What is remembered of a key that something belongs to: its name and its label, never the key. */
export type Owner = { key: string; label: string };
export const ownerOf = ({ id, label }: Key): Owner => ({ key: id, label });

const fingerprintOf = (key: string) => new Bun.CryptoHasher("sha256").update(key).digest("hex").slice(0, 12);

export class KeysFault extends Error {
	constructor(readonly file: string) {
		super(`cannot read ${file}`);
	}
}

/** What a header value may hold (RFC 9110, section 5.5). The runtime's refusal of anything else quotes the value. */
const CARRIED = /^[\t\x20-\x7e\x80-\xff]+$/;

/** No service's key is shorter. A shorter value, such as a half-saved one, would be scrubbed out of every reply. */
const SHORTEST = 8;

/** The key in a line's value: what stands between its quotes, or all of it, either way without a comment after it.
 *  Quotes and spaces are the file's, not the key's: sent along, they would hide the key from the scrubbing. Nothing
 *  when it is too short, a header cannot carry it, a quote is left in it, or the line holds only a comment. */
function keyIn(value: string): string | undefined {
	const [, , quoted] = value.match(/^(["'])(.*?)\1(?:\s+#.*)?$/) ?? [];
	const key = (quoted ?? value.replace(/\s+#.*$/, "")).trim();
	return key.length >= SHORTEST && CARRIED.test(key) && !/^#|["']/.test(key) ? key : undefined;
}

/** An e-mail address short enough to be a label: each side of the "@" is, so that a key joined to an address does not
 *  pass for a part of it. */
const MAIL = /^[\w.+-]{1,31}@(?=.{1,31}$)[\w-]+(\.[\w-]+)+$/;

/** What stands where a label does may be a key: the start of one before a comment that holds "=", or a whole one written
 *  `key=name`, alone or among other words. A label is printed, so one that could hold either is named by its line
 *  instead, and the line is used all the same. */
const hides = (label: string) =>
	label.split(/\s+/).some((word) => word.includes("#") || (word.length >= 20 && !MAIL.test(word)));

/** The fingerprint in a key's name. */
export const fingerprintIn = (id: string) => id.slice(id.indexOf("/") + 1);

/** The label of a key something belongs to: as the keys file has it now, else as it was saved, by the same rule. A
 *  saved one gives way to the fingerprint when it could be a key, or names a line, where another key may stand now. */
export const labelOf = (keys: Key[], { key, label }: Owner) =>
	keys.find((found) => found.id === key)?.label
		?? (hides(label) || /^line \d+$/.test(label) ? fingerprintIn(key) : label);

/** The lines of each keys file that were skipped, as they were last logged. */
const skipped = new Map<string, string>();

/** Log the numbers of the lines that give no key, never their text: once for each change. */
function note(path: string, service: string, lines: number[]) {
	const found = lines.map((line) => `line ${line}`).join(", ");
	if (found === (skipped.get(path) ?? "")) return;
	skipped.set(path, found);
	if (found) log(`${service} keys file: skipped as unusable: ${found}`);
}

/** The `LABEL=key` lines of a keys file; none when it is missing, unreadable or not UTF-8. */
function parse(path: string, service: string): Key[] {
	let text: string;
	try {
		text = new TextDecoder("utf-8", { fatal: true }).decode(readFileSync(path));
	} catch {
		return [];
	}
	const unusable: number[] = [];
	const keys = text.split(/\r?\n/).flatMap((line, at) => {
		if (/^\s*(#|$)/.test(line)) return [];
		// A value that begins with "=" is the tail of a bare key that ends in "==", not a key.
		const [, label, written] = line.match(/^\s*([^#=\s][^=]*)=\s*([^=\s].*?)\s*$/) ?? [];
		const key = written && keyIn(written);
		if (!label || !key) {
			unusable.push(at + 1);
			return [];
		}
		const fingerprint = fingerprintOf(key);
		const name = hides(label.trim()) ? `line ${at + 1}` : label.trim();
		return [{ label: name, key, fingerprint, id: `${service}/${fingerprint}` }];
	});
	note(path, service, unusable);
	// The same key under a second label is the same key, under the label it has first.
	return keys.filter((key, at) => keys.findIndex((other) => other.id === key.id) === at);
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

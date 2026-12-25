// What the Hub keeps in its own folder, so that it survives a restart. A file is written whole beside the old one and
// renamed into place. None holds a key.
import { readFileSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { parsed } from "./json";
import { folder, log } from "./log";
import { config } from "./settings";
import type { Kind } from "./verdict";

/** How often a file that another program holds is read, a tenth of a second apart, before the Hub gives up. */
const READS = 50;
/** How long a change may wait to be written when its file is written `soon`. */
const SOON_MS = 100;

/** One file of the Hub's: what it holds, read once, and the calls that write it after a change. */
export function stored<T>(file: string, what: string, empty: () => T, sound: (saved: any) => boolean) {
	const path = join(folder, file);
	/** The file's text; none when there is no file. A file that is there is never taken for none. */
	function text(): string | undefined {
		for (let read = 1;; read++) {
			try {
				return readFileSync(path, "utf8");
			} catch (error) {
				const { code } = error as { code?: string };
				if (code === "ENOENT") return undefined;
				if (read < READS) {
					Bun.sleepSync(100);
					continue;
				}
				log(`${what} file is held by another program: ${code}`);
				throw error;
			}
		}
	}
	function load(): T {
		const written = text();
		if (written === undefined) return empty();
		const saved = parsed(written);
		if (sound(saved)) return saved;
		log(`${what} file could not be read, set aside and started over`);
		try {
			if (!config.trial) renameSync(path, `${path}.corrupt`);
		} catch (error) {
			log(`cannot set its ${what} file aside: ${(error as Error).message}`);
		}
		return empty();
	}
	const data = load();
	/** A write that failed is tried again each second: a file held for a moment must not lose what changed. */
	let again: ReturnType<typeof setTimeout> | undefined;
	/** Set while a change waits to be written. */
	let due: ReturnType<typeof setTimeout> | undefined;
	function save() {
		if (config.trial) return; // a version on trial writes nothing
		clearTimeout(due);
		due = undefined;
		try {
			writeFileSync(`${path}.tmp`, JSON.stringify(data));
			renameSync(`${path}.tmp`, path);
			clearTimeout(again);
			again = undefined;
		} catch (error) {
			if (!again) log(`cannot write its ${what}: ${(error as Error).message}`);
			clearTimeout(again);
			again = setTimeout(save, 1000).unref();
		}
	}
	/** For what changes over and over: one write, a moment later, takes all that has changed by then. */
	function soon() {
		if (!config.trial) due ??= setTimeout(save, SOON_MS);
	}
	/** Write now what `soon` still holds back, or what a failed write has left to be tried again. */
	function flush() {
		if (due || again) save();
	}
	return { data, save, soon, flush };
}

/** `left`: what a nearly empty key has. `untold`: an invalid key that no tool reply has named yet. */
export type Mark = { kind: Kind; until: number; left?: number; untold?: boolean };
/** `doubted`: the keys left in doubt, each until a time. Starting over costs little: a key that was marked fails once and
 *  is marked again. */
type State = { inUse: Record<string, string>; marks: Record<string, Mark>; doubted?: Record<string, number> };

export const { data: state, save } = stored<State>(
	"state.json",
	"state",
	() => ({ inUse: {}, marks: {} }),
	(saved) => !!(saved?.inUse && saved.marks),
);

// A mark long past its time, and a doubt that is over, belong to keys that are gone or idle: they go as the Hub starts.
const over = (marks: [string, number][], before: number) =>
	marks.filter(([, until]) => until < before).map(([id]) => id);
const oldMarks = over(Object.entries(state.marks).map(([id, mark]) => [id, mark.until]), Date.now() - config.markMs);
const oldDoubts = over(Object.entries(state.doubted ?? {}), Date.now());
for (const id of oldMarks) delete state.marks[id];
for (const id of oldDoubts) delete state.doubted![id];
if (oldMarks.length || oldDoubts.length) save();

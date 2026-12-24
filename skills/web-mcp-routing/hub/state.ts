// What the Hub keeps in its own folder, so that it survives a restart. A file is written whole beside the old one and
// renamed into place. None holds a key.
import { readFileSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { folder, log } from "./log";
import type { Kind } from "./verdict";

/** One file of the Hub's: what it holds, read once, and the call that writes it after a change. */
export function stored<T>(file: string, what: string, empty: () => T, sound: (saved: any) => boolean) {
	const path = join(folder, file);
	function load(): T {
		try {
			const saved = JSON.parse(readFileSync(path, "utf8"));
			if (sound(saved)) return saved;
			throw new Error("not what it holds");
		} catch (error) {
			if ((error as { code?: string }).code !== "ENOENT") log(`${what} file could not be read, started over`);
			return empty();
		}
	}
	const data = load();
	function save() {
		try {
			writeFileSync(`${path}.tmp`, JSON.stringify(data));
			renameSync(`${path}.tmp`, path);
		} catch (error) {
			log(`cannot write its ${what}: ${(error as Error).message}`);
		}
	}
	return { data, save };
}

/** `left`: what a nearly empty key has. `untold`: an invalid key that no tool reply has named yet. */
export type Mark = { kind: Kind; until: number; left?: number; untold?: boolean };
/** `doubted`: a service's key that was left in doubt with only nearly empty keys to go to. Starting over costs little:
 *  a key that was marked fails once and is marked again. */
type State = { inUse: Record<string, string>; marks: Record<string, Mark>; doubted?: Record<string, string> };

export const { data: state, save } = stored<State>(
	"state.json",
	"state",
	() => ({ inUse: {}, marks: {} }),
	(saved) => !!(saved?.inUse && saved.marks),
);

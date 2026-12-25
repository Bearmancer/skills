// What the Hub remembers of what an app may come back for: each record is kept in a file of the Hub's and dropped a
// week after it was last used.
import { config } from "./settings";
import { stored } from "./state";

const isObject = (value: unknown): value is object => typeof value === "object" && value !== null;

/** `later`: for records that change over and over. They are written a moment after a change, or at `flush`. */
export function records<T extends object>(file: string, what: string, later = false) {
	const { data, save, soon, flush } = stored<Record<string, T & { used: number }>>(
		file,
		what,
		() => ({}),
		(saved) => isObject(saved) && Object.values(saved).every(isObject),
	);
	/** A record in use is written again only when this much of its week has gone, an hour, so it may end that much
	 *  short of a week after its last use. */
	const step = config.keepMs / 168;
	const old = ({ used }: { used: number }) => Date.now() - used >= config.keepMs;
	const has = (id: string) => Object.hasOwn(data, id);
	const write = later ? soon : save;
	/** When what had aged out was last dropped. Looking at every record takes long, so it is done at most once a step. A
	 *  record past its week is never used, dropped or not. */
	let swept = -Infinity;

	return {
		get(id: string): T | undefined {
			const record = has(id) ? data[id]! : undefined;
			if (!record || old(record)) return undefined;
			if (Date.now() - record.used >= step) {
				record.used = Date.now();
				write();
			}
			return record;
		},
		/** Keep one record under each of these names, in place of the record `replaces` names, and write once. */
		set(ids: string[], record: T, replaces?: string) {
			if (Date.now() - swept >= step) {
				swept = Date.now();
				for (const [other, found] of Object.entries(data)) if (old(found)) delete data[other];
			}
			if (replaces !== undefined) delete data[replaces];
			for (const id of ids) data[id] = { ...record, used: Date.now() };
			write();
		},
		delete(id: string) {
			if (!has(id)) return;
			delete data[id];
			write();
		},
		flush,
	};
}

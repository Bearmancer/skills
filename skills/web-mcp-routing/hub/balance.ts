// Balance reads: what a service says is left on a key. Calls that fail together share one read, and it is then held.
import type { Key } from "./keys";
import type { BalanceRead, Service } from "./settings";

export type Read =
	/** `rejected`: 401. `hidden`: 403. `down`: no readable answer. */
	| { state: "rejected" | "hidden" | "down" }
	| { state: "shown"; left: number; minimum: number };

const HOLD_MS = 10_000;
const held = new Map<string, { at?: number; reads: Promise<Read[]> }>();

/** Every balance read of the service for one key: the held answer, or a new one. */
export function readBalance(name: string, service: Service, key: Key): Promise<Read[]> {
	const id = `${name}/${key.fp}`;
	const old = held.get(id);
	if (old && (old.at === undefined || Date.now() - old.at < (service.hold_ms ?? HOLD_MS))) return old.reads;
	const entry: { at?: number; reads: Promise<Read[]> } = {
		reads: Promise.all(service.balance.map((read) => readOne(read, key))),
	};
	held.set(id, entry);
	void entry.reads.then(() => (entry.at = Date.now()));
	return entry.reads;
}

/** The value at a dotted path, or undefined. */
export const at = (data: unknown, path: string): unknown =>
	path.split(".").reduce<any>((value, part) => value?.[part], data);

const amount = (value: unknown) => (typeof value === "number" ? value : Number.NaN);

async function readOne(read: BalanceRead, key: Key): Promise<Read> {
	try {
		const r = await fetch(read.url, {
			headers: { [read.header]: read.prefix + key.key },
			redirect: "manual",
			signal: AbortSignal.timeout(10_000),
		});
		if (r.status === 401) return { state: "rejected" };
		if (r.status === 403) return { state: "hidden" };
		if (!r.ok) return { state: "down" };
		const data = await r.json();
		const meters = read.meters.filter((meter) => !(meter.optional && at(data, meter.limit) == null));
		// A missing or null amount is unreadable, never 0.
		const left = Math.min(...meters.map((meter) => amount(at(data, meter.limit)) - amount(at(data, meter.used))));
		return Number.isFinite(left) ? { state: "shown", left, minimum: read.minimum } : { state: "down" };
	} catch {
		return { state: "down" };
	}
}

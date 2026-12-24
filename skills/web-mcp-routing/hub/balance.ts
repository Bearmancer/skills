// Balance reads: what a service says is left on a key. Calls that fail together share one read, and it is then held.
import { valueAt } from "./json";
import type { Key } from "./keys";
import { type BalanceRead, credential, type Service } from "./settings";

export type Balance =
	/** `rejected`: 401. `hidden`: 403. `down`: no readable answer. */
	| { state: "rejected" | "hidden" | "down" }
	| { state: "shown"; left: number; minimum: number };

const HOLD_MS = 10_000;
const held = new Map<string, { at?: number; reads: Promise<Balance[]> }>();

/** Every balance read of the service for one key: the held answer, or a new one. */
export function readBalance(service: Service, key: Key): Promise<Balance[]> {
	const old = held.get(key.id);
	if (old && (old.at === undefined || Date.now() - old.at < (service.holdMs ?? HOLD_MS))) return old.reads;
	const entry: { at?: number; reads: Promise<Balance[]> } = {
		reads: Promise.all(service.balance.map((read) => readOne(read, key))),
	};
	held.set(key.id, entry);
	void entry.reads.then(() => (entry.at = Date.now()));
	return entry.reads;
}

const amount = (value: unknown) => (typeof value === "number" ? value : Number.NaN);

async function readOne(read: BalanceRead, key: Key): Promise<Balance> {
	try {
		const r = await fetch(read.url, {
			headers: [credential(read, key.key)],
			redirect: "manual",
			signal: AbortSignal.timeout(10_000),
		});
		if (r.status === 401) return { state: "rejected" };
		if (r.status === 403) return { state: "hidden" };
		if (!r.ok) return { state: "down" };
		const data = await r.json();
		const meters = read.meters.filter((meter) => !(meter.optional && valueAt(data, meter.limit) == null));
		// A missing or null amount is unreadable, never 0.
		const spent = (meter: { used?: string }) => (meter.used ? amount(valueAt(data, meter.used)) : 0);
		const left = Math.min(...meters.map((meter) => amount(valueAt(data, meter.limit)) - spent(meter)));
		return Number.isFinite(left) ? { state: "shown", left, minimum: read.minimum } : { state: "down" };
	} catch {
		return { state: "down" };
	}
}

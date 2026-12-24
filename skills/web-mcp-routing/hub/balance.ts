// Balance reads: what a service says is left on a key. Calls that fail together share one read, and it is then held.
import { valueAt } from "./json";
import type { Key } from "./keys";
import { type BalanceRead, credential, type Service } from "./settings";

export type Balance =
	/** `rejected`: 401. `hidden`: 403. `down`: no readable answer. */
	| { state: "rejected" | "hidden" | "down" }
	| { state: "shown"; left: number; minimum: number; reset?: number };

const HOLD_MS = 10_000;
const held = new Map<string, { at?: number; reads: Promise<Balance[]> }>();

/** Whether the service knows the key: some read answered it, if only to withhold the figure. */
export const accepted = (reads: Balance[]) => reads.some((read) => read.state === "shown" || read.state === "hidden");

/** Every balance read of the service for one key: the held answer, or a new one. `fresh` passes over an answer that is
 *  held only to be shared, never one held because the service limits its reads. */
export function readBalance(service: Service, key: Key, fresh = false): Promise<Balance[]> {
	const old = held.get(key.id);
	const holdMs = service.holdMs ?? (fresh ? 0 : HOLD_MS);
	if (old && (old.at === undefined || Date.now() - old.at < holdMs)) return old.reads;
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
		// Rounded: 5 dollars less 4.95 must be the 0.05 it is, not a hair under it.
		const left = Number(
			Math.min(...meters.map((meter) => amount(valueAt(data, meter.limit)) - spent(meter))).toFixed(9),
		);
		if (!Number.isFinite(left)) return { state: "down" };
		const reset = read.reset ? Date.parse(String(valueAt(data, read.reset))) : Number.NaN;
		return { state: "shown", left, minimum: read.minimum, reset: Number.isNaN(reset) ? undefined : reset };
	} catch {
		return { state: "down" };
	}
}

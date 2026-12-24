// Balance reads: what a service says is left on a key. Calls that fail together share one read, and it is then held.
import { valueAt } from "./json";
import type { Key } from "./keys";
import { log } from "./log";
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
		reads: Promise.all(service.balance.map((read) => readOne(service.name, read, key))),
	};
	held.set(key.id, entry);
	void entry.reads.then(() => (entry.at = Date.now()));
	return entry.reads;
}

const amount = (value: unknown) => (typeof value === "number" ? value : Number.NaN);

/** What kept each read of a key from answering, as it was last logged. */
const troubles = new Map<string, string>();

/** Log what keeps a read from answering, and that it answers again: once for each change. */
function note(service: string, key: Key, url: string, why?: string) {
	const read = `${key.id} ${url}`;
	if (troubles.get(read) === why) return;
	if (why === undefined) troubles.delete(read);
	else troubles.set(read, why);
	log(`${service} key ${key.label}: ${why === undefined ? "balance read again" : `balance not read: ${why}`}`);
}

async function readOne(service: string, read: BalanceRead, key: Key): Promise<Balance> {
	const failed = (state: "rejected" | "hidden" | "down", why: string): Balance => {
		note(service, key, read.url, why);
		return { state };
	};
	try {
		const r = await fetch(read.url, {
			headers: [credential(read, key.key)],
			redirect: "manual",
			signal: AbortSignal.timeout(10_000),
		});
		if (r.status === 401) return failed("rejected", "HTTP 401");
		if (r.status === 403) return failed("hidden", "HTTP 403");
		if (!r.ok) return failed("down", `HTTP ${r.status}`);
		const data = await r.json();
		const meters = read.meters.filter((meter) => !(meter.optional && valueAt(data, meter.limit) == null));
		// A missing or null amount is unreadable, never 0.
		const spent = (meter: { used?: string }) => (meter.used ? amount(valueAt(data, meter.used)) : 0);
		// Rounded: 5 dollars less 4.95 must be the 0.05 it is, not a hair under it.
		const left = Number(
			Math.min(...meters.map((meter) => amount(valueAt(data, meter.limit)) - spent(meter))).toFixed(9),
		);
		if (!Number.isFinite(left)) return failed("down", "unreadable amount");
		note(service, key, read.url);
		const reset = read.reset ? Date.parse(String(valueAt(data, read.reset))) : Number.NaN;
		return { state: "shown", left, minimum: read.minimum, reset: Number.isNaN(reset) ? undefined : reset };
	} catch (error) {
		return failed("down", (error as { code?: string }).code ?? (error as Error).name);
	}
}

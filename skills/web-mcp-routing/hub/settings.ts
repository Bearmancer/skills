// The one home of what differs between services (services.json) and of what the Hub takes from its environment.
import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

/** Credit left is `limit` minus `used`, each a dotted path into the reply. A missing `optional` limit means none. */
export type Meter = { limit: string; used: string; optional?: boolean };
/** One balance read: a GET with the key in a header. Below `minimum` a key is nearly empty. */
export type BalanceRead = {
	url: string;
	header: string;
	prefix: string;
	meters: Meter[];
	minimum: number;
	source: string;
};
/** The wording of a refusal, and where it stands in a reply that is marked as a success. */
export type Refusal = { pattern: string; at: string };
export type Service = {
	url: string;
	header: string;
	prefix: string;
	balance: BalanceRead[];
	/** How long a balance read is held. */
	hold_ms?: number;
	refusals: Refusal[];
};

const set = process.env;
if (set.HUB_SETTINGS && !set.HUB_HOME) {
	throw new Error("HUB_SETTINGS is for tests and needs HUB_HOME: refusing to use the real home folder");
}

export const config = {
	home: set.HUB_HOME ?? homedir(),
	port: Number(set.HUB_PORT ?? 8787),
	/** How long a mark lasts. */
	week: Number(set.HUB_WEEK_MS ?? 7 * 864e5),
	/** How much longer a mark stays when the balance read at its end gives no answer. */
	hour: Number(set.HUB_HOUR_MS ?? 36e5),
};

export const services: Record<string, Service> = JSON.parse(
	readFileSync(set.HUB_SETTINGS ?? join(import.meta.dir, "services.json"), "utf8"),
);

// The one home of what differs between services (services.json) and of what the Hub takes from its environment.
import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

/** How a key goes to a service: in this header, after this prefix. */
export type Auth = { header: string; prefix: string };
export const credential = (auth: Auth, key: string): [string, string] => [auth.header, auth.prefix + key];

/** Credit left is `limit` minus `used`, each a dotted path into the reply. A missing `optional` limit means none. */
export type Meter = { limit: string; used: string; optional?: boolean };
/** One balance read: a GET with the key. Below `minimum` a key is nearly empty. */
export type BalanceRead = Auth & { url: string; meters: Meter[]; minimum: number };
/** The wording of a refusal, and where it stands in a reply that is marked as a success. */
export type Refusal = { pattern: string; at: string };
export type Service = Auth & {
	/** The service's address on the Hub: its name in the settings file. */
	name: string;
	url: string;
	balance: BalanceRead[];
	/** How long a balance read is held. */
	holdMs?: number;
	refusals: Refusal[];
};

const env = process.env;
const forTests = ["HUB_SETTINGS", "HUB_SCRIPT", "HUB_NOTIFY_FILE", "HUB_NOW", "HUB_CHECK_MS"].find((name) => env[name]);
if (forTests && !env.HUB_HOME) {
	throw new Error(`${forTests} is for tests and needs HUB_HOME: refusing to use the real home folder`);
}

export const config = {
	home: env.HUB_HOME ?? homedir(),
	port: Number(env.HUB_PORT ?? 8787),
	/** How long a mark lasts when the service names no date: a week. */
	markMs: Number(env.HUB_MARK_MS ?? 7 * 864e5),
	/** How much longer a mark stays when the balance read at its end gives no answer: an hour. */
	graceMs: Number(env.HUB_GRACE_MS ?? 36e5),
	/** How long the keeper waits for the check address: ten seconds. */
	checkMs: Number(env.HUB_CHECK_MS ?? 10_000),
	/** The program the keeper starts as the Hub. */
	script: env.HUB_SCRIPT ?? join(import.meta.dir, "hub.ts"),
	/** Where a test has the notifications written, in place of showing them. */
	notifyFile: env.HUB_NOTIFY_FILE,
	/** The keeper's clock. A test sets it. */
	now: () => Number(env.HUB_NOW ?? Date.now()),
};

const settings: Record<string, Omit<Service, "name">> = JSON.parse(
	readFileSync(env.HUB_SETTINGS ?? join(import.meta.dir, "services.json"), "utf8"),
);
export const services: Record<string, Service> = Object.fromEntries(
	Object.entries(settings).map(([name, service]) => [name, { ...service, name }]),
);

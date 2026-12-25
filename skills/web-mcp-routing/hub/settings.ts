// The one home of what differs between services (services.json) and of what the Hub takes from its environment.
import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

/** How a key goes to a service: in this header, after this prefix. */
export type Auth = { header: string; prefix: string };
export const credential = (auth: Auth, key: string): [string, string] => [auth.header, auth.prefix + key];

/** Credit left is `limit` minus `used`, each a dotted path into the reply; without `used`, `limit` is what is left. A
 *  missing `optional` limit means none. */
export type Meter = { limit: string; used?: string; optional?: boolean };
/** One balance read: a GET with the key. Below `minimum` a key is nearly empty. `reset` is where the reply says when the
 *  balance renews. */
export type BalanceRead = Auth & { url: string; meters: Meter[]; minimum: number; reset?: string };
/** What a known wording says: the key is invalid or exhausted, a usage or spending limit is reached, or the account is
 *  asleep for a while. Where the balance judges credit, "exhausted" says no more than that the call was refused. */
export type Means = "invalid" | "exhausted" | "limit" | "asleep";
/** The wording of a refusal, and where it stands in a reply that is marked as a success. */
export type Refusal = { pattern: string; at: string; means: Means };
/** Where a job number stands in the reply to a tool, or to a path on the plain route, that `of` matches: dotted paths
 *  into a JSON body of the reply, where `*` stands for every field. With `like`, only a number it matches counts. */
export type Jobs = { of: string; at: string[]; like?: string };
export type Service = Auth & {
	/** The service's address on the Hub: its name in the settings file. */
	name: string;
	url: string;
	/** Where the plain route goes, with the same key header; only a service with such a route has it. */
	api?: string;
	balance: BalanceRead[];
	/** How long a balance read is held. */
	holdMs?: number;
	refusals: Refusal[];
	/** The key is marked only by the service's own refusal; its balance proves an invalid key and nothing else. */
	byRefusal?: boolean;
	/** How long an exhausted mark lasts, whatever the balance says of a reset. */
	markMs?: number;
	/** For a service that runs into debt instead of refusing: its balance is read after a call, this far apart. */
	watchMs?: number;
	jobs?: Jobs[];
	/** Where a text of a reply holds its JSON, when the service sets other words around it: the pattern's one group. */
	wrapped?: { pattern: string };
	/** The tools that act in a browser session which has no number of its own. */
	browser?: { tools: string };
	/** For a service that shows no balance: the request on its plain route that "check now" makes with each key. */
	probe?: { path: string; body: object };
};

const env = process.env;
if (env.HUB_SETTINGS && !env.HUB_HOME) {
	throw new Error("HUB_SETTINGS is for tests and needs HUB_HOME: refusing to use the real home folder");
}

export const config = {
	home: env.HUB_HOME ?? homedir(),
	port: Number(env.HUB_PORT ?? 8787),
	/** How long a session, a job or a stream is remembered after its last use: a week. */
	keepMs: Number(env.HUB_KEEP_MS ?? 7 * 864e5),
	/** How long a mark lasts when the service names no date: a week. */
	markMs: Number(env.HUB_MARK_MS ?? 7 * 864e5),
	/** How much longer a mark stays when the balance read at its end gives no answer: an hour. */
	graceMs: Number(env.HUB_GRACE_MS ?? 36e5),
	/** How far apart the Hub checks a service whose keys are all invalid: a minute. */
	recheckMs: Number(env.HUB_RECHECK_MS ?? 60_000),
};

const settings: Record<string, Omit<Service, "name">> = JSON.parse(
	readFileSync(env.HUB_SETTINGS ?? join(import.meta.dir, "services.json"), "utf8"),
);
export const services: Record<string, Service> = Object.fromEntries(
	Object.entries(settings).map(([name, service]) => [name, { ...service, name }]),
);

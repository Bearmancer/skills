// The one home of what differs between services (services.json) and of what the Hub and its keeper take from their
// environment.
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
const forTests = [
	"HUB_SETTINGS",
	"HUB_SCRIPT",
	"HUB_NOTIFY_FILE",
	"HUB_TOAST_SCRIPT",
	"HUB_NOW",
	"HUB_CHECK_MS",
	"HUB_LOGON_AT",
	"HUB_ANSWER_MS",
	"HUB_LIMIT_MS",
	"HUB_CHECK_LIMIT_MS",
	"HUB_KEEP_MS",
	"HUB_MARK_MS",
	"HUB_GRACE_MS",
	"HUB_RECHECK_MS",
	"HUB_FORGET_MS",
]
	// Set to nothing counts too: it is read below as a value.
	.find((name) => env[name] !== undefined);
if (forTests && !env.HUB_HOME) {
	throw new Error(`${forTests} is for tests and needs HUB_HOME: refusing to use the real home folder`);
}

export const config = {
	home: env.HUB_HOME ?? homedir(),
	port: Number(env.HUB_PORT ?? 8787),
	/** For the keeper: how long it waits for the check address, ten seconds. For tests: a program it starts as the Hub in
	 *  place of the one in its copy. */
	checkMs: Number(env.HUB_CHECK_MS ?? 10_000),
	script: env.HUB_SCRIPT,
	/** How long a new version has to answer on a spare port: 15 seconds. */
	answerMs: Number(env.HUB_ANSWER_MS ?? 15_000),
	/** How long the keeper gives the part of its check that looks after the Hub before it ends itself: 75 s, so that one
	 *  that hangs there and the next one's check end within two starts of the task, and two misses still count as in a
	 *  row. That part takes at most 70 s by the limits on its steps: the check address (10 s), netstat (30 s), and one
	 *  notification (30 s). Those of the keys files, which may be several, come after it. */
	checkLimitMs: Number(env.HUB_CHECK_LIMIT_MS ?? 75_000),
	/** And its whole check: 195 s, so that one that hangs after its look ends well before the task's fourth start, which
	 *  then counts a second miss. After the part above come at most one such notification (30 s) and either a trial (15 s)
	 *  and a swap (netstat 30 s, the check address 10 s, the stop 5 s) or the proof of a new keeper (60 s), so 160 s at
	 *  most. The task ends after five minutes, which leaves the next keeper 105 s. Accepted: two copies that both hang
	 *  after their look at the Hub take 390 s, past the task's end, and a keeper that hangs before its timers start is
	 *  ended only by the task. */
	limitMs: Number(env.HUB_LIMIT_MS ?? 195_000),
	/** Set by the keeper on the Hub it starts only to try a version, and on the keeper it runs only to prove it. */
	trial: !!env.HUB_TRIAL,
	proving: !!env.HUB_PROVING,
	/** For tests: where notifications are written instead of shown. */
	notifyFile: env.HUB_NOTIFY_FILE,
	/** What shows a notification; a test has a stand-in, which shows none. */
	toastScript: env.HUB_TOAST_SCRIPT ?? join(import.meta.dir, "toast.ps1"),
	/** The keeper's clock: the time now, unless a test sets it. */
	now: Number(env.HUB_NOW ?? Date.now()),
	/** For tests: when the owner logged on. */
	logonAt: env.HUB_LOGON_AT === undefined ? undefined : Number(env.HUB_LOGON_AT),
	/** How long a session, a job or a stream is remembered after its last use: a week. */
	keepMs: Number(env.HUB_KEEP_MS ?? 7 * 864e5),
	/** How long the event numbers of an answered stream stay known: a minute. */
	forgetMs: Number(env.HUB_FORGET_MS ?? 60_000),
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

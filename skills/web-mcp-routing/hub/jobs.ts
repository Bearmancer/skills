// A job is work a service carries on with after it has replied, such as a crawl, and a session with a number of its own
// is one too. Which key started each is remembered, and a request that names one goes with that key.
import { parsed } from "./json";
import { type Key, type Owner, ownerOf } from "./keys";
import { records } from "./records";
import type { Service } from "./settings";

const jobs = records<Owner>("jobs.json", "jobs");
const idOf = ({ name }: Service, job: string) => `${name} ${job}`;

const decoded = (part: string) => {
	try {
		return decodeURIComponent(part);
	} catch {
		return part;
	}
};

/** The parts of an address: each segment of its path, and each value of its query. */
function parts(address: string): string[] {
	if (!URL.canParse(address, "http://hub.invalid")) return [];
	const { pathname, searchParams } = new URL(address, "http://hub.invalid");
	return [...pathname.split("/").map(decoded), ...searchParams.values()];
}

/** Every whole value in a request, and every part of a value that is an address. It is walked without recursion: an
 *  app may nest its arguments deeper than the stack goes. */
function* named(request: unknown): Generator<string> {
	const open = [request];
	while (open.length) {
		const value = open.pop();
		if (typeof value === "string") {
			yield value;
			if (!/\s/.test(value) && (value.startsWith("/") || value.includes("://"))) yield* parts(value);
		} else if (typeof value === "object" && value !== null) {
			const inner = Object.values(value);
			for (let at = inner.length - 1; at >= 0; at--) open.push(inner[at]);
		}
	}
}

/** The key of the job a request is for. */
export function jobIn(service: Service, request: unknown): Owner | undefined {
	for (const value of named(request)) {
		const job = jobs.get(idOf(service, value));
		if (job) return { key: job.key, label: job.label };
	}
	return undefined;
}

/** The job numbers at a path of field names, in no order. A list is passed through, and `*` stands for every field. It
 *  is walked without recursion: a reply may nest deeper than the stack goes. */
function* numbers(body: unknown, path: string[]): Generator<string> {
	/** Each value still to be looked at, with how many fields of the path led to it. */
	const open: [unknown, number][] = [[body, 0]];
	while (open.length) {
		const [value, depth] = open.pop()!;
		const field = path[depth];
		if (Array.isArray(value)) {
			for (const each of value) open.push([each, depth]);
		} else if (field === undefined) {
			if (typeof value === "string" && value) yield value;
		} else if (typeof value === "object" && value !== null) {
			const found = field === "*" ? Object.values(value) : [(value as Record<string, unknown>)[field]];
			for (const next of found) open.push([next, depth + 1]);
		}
	}
}

/** The JSON a text of a reply holds. */
function bodyOf({ wrapped }: Service, text: string | undefined): unknown {
	const inside = wrapped && text?.match(new RegExp(wrapped.pattern))?.[1];
	return parsed(inside ?? text);
}

/** Keep the job numbers that a reply gives, as the key's. `what` was asked: a tool, or a path on the plain route. The
 *  reply holds them in its texts, or in the data a tool gave beside them. */
export function keepJobs(service: Service, what: string, key: Key, texts: (string | undefined)[], beside?: unknown) {
	const asked = (service.jobs ?? []).filter(({ of }) => new RegExp(of).test(what));
	if (!asked.length) return;
	const bodies = [beside, ...texts.map((text) => bodyOf(service, text))];
	const found = new Set<string>();
	for (const { at, like } of asked) {
		for (const path of at) {
			for (const body of bodies) {
				for (const job of numbers(body, path.split("."))) {
					if (like && !new RegExp(like).test(job)) continue;
					// A reply may give a number many times over: it is written when the record changes.
					const id = idOf(service, job);
					if (jobs.get(id)?.key !== key.id) found.add(id);
				}
			}
		}
	}
	if (found.size) jobs.set([...found], ownerOf(key));
}

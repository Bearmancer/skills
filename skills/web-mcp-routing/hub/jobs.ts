// A job is work a service carries on with after it has replied, such as a crawl, and a session with a number of its own
// is one too. Which key started each is remembered, and a request that names one goes with that key.
import type { Key } from "./keys";
import { records } from "./records";
import type { Service } from "./settings";

export type Owner = { key: string; label: string };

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

/** Every whole value in a request, and every part of a value that is an address. */
function* named(value: unknown): Generator<string> {
	if (typeof value === "string") {
		yield value;
		if (!/\s/.test(value) && (value.startsWith("/") || value.includes("://"))) yield* parts(value);
	} else if (typeof value === "object" && value !== null) {
		for (const inner of Object.values(value)) yield* named(inner);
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

/** The job numbers at a path of field names. A list is passed through, and `*` stands for every field. */
function* numbers(body: unknown, path: string[]): Generator<string> {
	if (Array.isArray(body)) {
		for (const each of body) yield* numbers(each, path);
		return;
	}
	const [field, ...rest] = path;
	if (field === undefined) {
		if (typeof body === "string" && body) yield body;
	} else if (typeof body === "object" && body !== null) {
		const found = field === "*" ? Object.values(body) : [(body as Record<string, unknown>)[field]];
		for (const next of found) yield* numbers(next, rest);
	}
}

/** Keep the job numbers that a reply gives, as the key's. `what` was asked: a tool, or a path on the plain route. */
export function keepJobs(service: Service, what: string, bodies: unknown[], key: Key) {
	const paths = (service.jobs ?? []).filter(({ of }) => new RegExp(of).test(what)).flatMap(({ at }) => at);
	for (const path of paths) {
		for (const body of bodies) {
			for (const job of numbers(body, path.split("."))) {
				// A reply may give a number many times over: it is written when the record changes.
				const id = idOf(service, job);
				if (jobs.get(id)?.key !== key.id) jobs.set(id, { key: key.id, label: key.label });
			}
		}
	}
}

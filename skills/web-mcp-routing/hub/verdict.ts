// What a failed reply means: the key is invalid, asleep, exhausted, nearly empty, in doubt or not to blame, and the
// first of these that fits wins. One function decides, on every path. Nothing outside this file judges a failure.
import type { Balance } from "./balance";
import { parsed, valueAt } from "./json";
import type { Means, Service } from "./settings";

export type Kind = "invalid" | "exhausted" | "nearly empty";
/** A key that is short of credit, as opposed to one the service rejects. */
export type Shortage = Exclude<Kind, "invalid">;
/** Why a key can be proven neither short nor sound. */
export type Doubt = "limit" | "hidden";

export type Reply = {
	/** The HTTP status, when it is not a success. */
	status?: number;
	/** The reply is marked as an error: an HTTP status, a protocol error or a tool error. */
	error: boolean;
	/** A failure of it counts even unrefused: it answers a tool call, a listing or a connection. */
	judged: boolean;
	/** The text of each of its blocks, or nothing for a block that is not text. */
	blocks: (string | undefined)[];
	/** The data a tool gave beside its blocks. */
	structured?: unknown;
	/** The request never reached the service: no session could be opened to send it in. */
	unsent?: boolean;
};
/** A verdict that marks a key: what a nearly empty one still has, and when the service says the balance renews. */
export type Found = { kind: Kind; left?: number; reset?: number };
/** `refused`: the service turned the request away before doing any work, so it may be sent again. */
export type Verdict =
	& { refused: boolean }
	& (Found | { kind: "asleep" } | { kind: "not the key" } | { kind: "in doubt"; doubt: Doubt });

const REFUSED = [401, 402, 403, 429];

/** Whether an HTTP error turns a request away, by its status or by a known wording. */
export const turnsAway = (service: Service, status: number, text: string) =>
	REFUSED.includes(status) || worded(service, { status, error: true, judged: false, blocks: [text] }).size > 0;

const filled = (value: unknown): value is object =>
	typeof value === "object" && value !== null && Object.keys(value).length > 0;

const listed = (value: unknown) => Array.isArray(value) && value.length > 0;

/** The fields under which an error reply may still hold a result. */
const RESULT_FIELDS = ["data", "result", "results"];

/** Whether the reply holds a result, beside whatever in it was refused. An HTTP error holds none. A success of more
 *  than one block holds one, while in an error further blocks explain it. In an error only a list, a block that is not
 *  text or a named result field is one: an object of details beside the error explains it too. */
function holdsResult(service: Service, reply: Reply): boolean {
	if (reply.status) return false;
	if (!reply.error && reply.blocks.length > 1) return true;
	const own = ["error", ...service.refusals.map((refusal) => refusal.at.split(".")[0]!)];
	const counts = (field: string, value: unknown) =>
		reply.error ? listed(value) || (RESULT_FIELDS.includes(field) && filled(value)) : filled(value);
	const carries = (body: unknown) =>
		filled(body)
		&& (Array.isArray(body)
			|| Object.entries(body).some(([field, value]) => !own.includes(field) && counts(field, value)));
	// A block that is not text is an image or a file.
	return carries(reply.structured) || reply.blocks.some((block) => block === undefined || carries(parsed(block)));
}

/** What the known wordings in a reply say. They count anywhere in an error. In a success they count only when its text is
 *  an error object, at the place the settings name. */
function worded(service: Service, reply: Reply): Set<Means> {
	const says = (pattern: string, text: unknown) => typeof text === "string" && new RegExp(pattern, "i").test(text);
	const text = reply.blocks.join("\n");
	const body: unknown = reply.error ? undefined : parsed(text);
	const error = typeof body === "object" && body !== null && "error" in body;
	const found = service.refusals.filter(({ pattern, at }) =>
		reply.error ? says(pattern, text) : error && says(pattern, valueAt(body, at))
	);
	return new Set(found.map((refusal) => refusal.means));
}

/** `good`: credit shows. `hidden`: none shows and part of the answer is withheld. `unknown`: nothing is proven. */
export type Standing = { kind: Kind | "good" | "hidden" | "unknown"; left?: number; reset?: number };

const shownOf = (reads: Balance[]) => reads.filter((read) => read.state === "shown");

/** What the balance reads say about a key. */
export function standing(reads: Balance[]): Standing {
	if (reads.length && reads.every((read) => read.state === "rejected")) return { kind: "invalid" };
	const shown = shownOf(reads);
	const credit = shown.some((read) => read.left > 0);
	const debt = shown.some((read) => read.left < 0);
	const unseen = reads.some((read) => read.state === "hidden" || read.state === "down");
	const resets = shown.flatMap((read) => read.reset ?? []);
	const reset = resets.length ? Math.min(...resets) : undefined;
	if (shown.length && !credit && (debt || !unseen)) return { kind: "exhausted", reset };
	if (shown.length && shown.length === reads.length && shown.every((read) => read.left < read.minimum)) {
		return { kind: "nearly empty", left: Math.max(...shown.map((read) => read.left)), reset };
	}
	if (!credit && reads.some((read) => read.state === "hidden")) return { kind: "hidden" };
	return { kind: shown.some((read) => read.left > 0 && read.left >= read.minimum) ? "good" : "unknown" };
}

/** Nothing for a reply the key cannot be blamed for: one that holds a result, or a failure that is neither judged nor a
 *  refusal. */
export async function decide(
	service: Service,
	reply: Reply,
	balance: () => Promise<Balance[]>,
): Promise<Verdict | undefined> {
	if (holdsResult(service, reply)) return undefined;
	const said = worded(service, reply);
	const turned = REFUSED.includes(reply.status ?? 0) || said.size > 0;
	if (!turned && !(reply.error && reply.judged)) return undefined;
	// What never reached the service did no work, whatever kept it out.
	const refused = turned || !!reply.unsent;
	const reads = await balance();
	const found = standing(reads);
	if (said.has("invalid") || found.kind === "invalid") return { kind: "invalid", refused };
	if (said.has("asleep")) return { kind: "asleep", refused };
	if (service.byRefusal) {
		return { kind: reply.status === 402 || said.has("exhausted") ? "exhausted" : "not the key", refused };
	}
	if (found.kind === "exhausted" || found.kind === "nearly empty") {
		return { kind: found.kind, left: found.left, reset: found.reset, refused };
	}
	if (said.has("limit") && shownOf(reads).some((read) => read.left > 0)) {
		return { kind: "in doubt", doubt: "limit", refused };
	}
	if (found.kind === "hidden") return { kind: "in doubt", doubt: "hidden", refused };
	return { kind: "not the key", refused };
}

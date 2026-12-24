// What a failed reply means. One function decides, on every path, and the first row that fits wins.
// Nothing outside this file judges a failure.
import { at, type Read } from "./balance";
import type { Service } from "./settings";

export type Kind = "invalid" | "exhausted" | "low";

export type Reply = {
	/** The HTTP status, when it is not a success. */
	status?: number;
	/** The reply is marked as an error: an HTTP status, a protocol error or a tool error. */
	error: boolean;
	/** It answers a tool call. */
	tool: boolean;
	/** All of an error's text; of a success, its first text block. */
	text: string;
};
export type Verdict = {
	kind: Kind | "not the key";
	/** The service turned the request away before doing any work, so it may be sent again. */
	refused: boolean;
	/** What a nearly empty key still has. */
	left?: number;
};

const REFUSED = [401, 402, 403, 429];

/** A known wording, anywhere in an error. In a success it counts only when the first text block is an error object. */
function known(service: Service, reply: Reply): boolean {
	const says = (pattern: string, text: unknown) => typeof text === "string" && new RegExp(pattern, "i").test(text);
	if (reply.error) return service.refusals.some((refusal) => says(refusal.pattern, reply.text));
	let body: unknown;
	try {
		body = JSON.parse(reply.text);
	} catch {
		return false;
	}
	if (typeof body !== "object" || body === null || !("error" in body)) return false;
	return service.refusals.some((refusal) => says(refusal.pattern, at(body, refusal.at)));
}

/** `good`: credit shows. `unknown`: nothing is proven either way. */
export type Standing = { kind: Kind | "good" | "unknown"; left?: number };

/** What the balance reads say about a key: rows 1, 4 and 5 of the verdict table, in that order. */
export function standing(reads: Read[]): Standing {
	if (reads.length && reads.every((read) => read.state === "rejected")) return { kind: "invalid" };
	const shown = reads.filter((read) => read.state === "shown");
	if (!shown.length) return { kind: "unknown" };
	const all = shown.length === reads.length;
	const credit = shown.some((read) => read.left > 0);
	const debt = shown.some((read) => read.left < 0);
	if (!credit && (all || debt)) return { kind: "exhausted" };
	if (all && shown.every((read) => read.left < read.minimum)) {
		return { kind: "low", left: Math.max(...shown.map((read) => read.left)) };
	}
	return { kind: shown.some((read) => read.left > 0 && read.left >= read.minimum) ? "good" : "unknown" };
}

/** Nothing for a reply the key cannot be blamed for: a result, or a failure that is neither a tool's nor a refusal. */
export async function decide(
	service: Service,
	reply: Reply,
	balance: () => Promise<Read[]>,
): Promise<Verdict | undefined> {
	const refused = REFUSED.includes(reply.status ?? 0) || known(service, reply);
	if (!refused && !(reply.error && reply.tool)) return undefined;
	const found = standing(await balance());
	const kind = found.kind === "good" || found.kind === "unknown" ? "not the key" : found.kind;
	return { kind, left: found.left, refused };
}

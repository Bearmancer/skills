// What a failed reply means: the key is invalid, exhausted, nearly empty or not to blame, and the first of these that
// fits wins. One function decides, on every path. Nothing outside this file judges a failure.
import type { Balance } from "./balance";
import { parsed, valueAt } from "./json";
import type { Service } from "./settings";

export type Kind = "invalid" | "exhausted" | "nearly empty";
/** A key that is short of credit, as opposed to one the service rejects. */
export type Shortage = Exclude<Kind, "invalid">;

export type Reply = {
	/** The HTTP status, when it is not a success. */
	status?: number;
	/** The reply is marked as an error: an HTTP status, a protocol error or a tool error. */
	error: boolean;
	/** A failure of it counts even unrefused: it answers a tool call, a listing or a connection. */
	judged: boolean;
	/** All of an error's text; of a success, its text block when it holds nothing else. */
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

/** A known wording, anywhere in an error. In a success it counts only when the text is an error object that holds no
 *  result. */
function known(service: Service, reply: Reply): boolean {
	const says = (pattern: string, text: unknown) => typeof text === "string" && new RegExp(pattern, "i").test(text);
	if (reply.error) return service.refusals.some((refusal) => says(refusal.pattern, reply.text));
	const body: unknown = parsed(reply.text);
	if (typeof body !== "object" || body === null || !("error" in body)) return false;
	const filled = (value: unknown) => typeof value === "object" && value !== null && Object.keys(value).length > 0;
	return service.refusals.some(({ pattern, at }) => {
		const own = ["error", at.split(".")[0]];
		const result = Object.entries(body).some(([field, value]) => !own.includes(field) && filled(value));
		return !result && says(pattern, valueAt(body, at));
	});
}

/** `good`: credit shows. `unknown`: nothing is proven either way. */
export type Standing = { kind: Kind | "good" | "unknown"; left?: number };

/** What the balance reads say about a key. */
export function standing(reads: Balance[]): Standing {
	if (reads.length && reads.every((read) => read.state === "rejected")) return { kind: "invalid" };
	const shown = reads.filter((read) => read.state === "shown");
	if (!shown.length) return { kind: "unknown" };
	const all = shown.length === reads.length;
	const credit = shown.some((read) => read.left > 0);
	const debt = shown.some((read) => read.left < 0);
	if (!credit && (all || debt)) return { kind: "exhausted" };
	if (all && shown.every((read) => read.left < read.minimum)) {
		return { kind: "nearly empty", left: Math.max(...shown.map((read) => read.left)) };
	}
	return { kind: shown.some((read) => read.left > 0 && read.left >= read.minimum) ? "good" : "unknown" };
}

/** Nothing for a reply the key cannot be blamed for: a result, or a failure that is neither judged nor a refusal. */
export async function decide(
	service: Service,
	reply: Reply,
	balance: () => Promise<Balance[]>,
): Promise<Verdict | undefined> {
	const refused = REFUSED.includes(reply.status ?? 0) || known(service, reply);
	if (!refused && !(reply.error && reply.judged)) return undefined;
	const found = standing(await balance());
	const kind = found.kind === "good" || found.kind === "unknown" ? "not the key" : found.kind;
	return { kind, left: found.left, refused };
}

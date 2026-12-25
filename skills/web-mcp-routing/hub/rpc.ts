// The JSON-RPC shapes of a reply: which message answers, what it says, and where the Hub's lines go in it.
import { parsed } from "./json";
import { log } from "./log";
import { dataOf, eventOf } from "./stream";

const block = (text: string) => ({ type: "text", text });
/** A result's content; none when the service sent something else in its place. */
const blocks = (answer: any): unknown[] => (Array.isArray(answer.result?.content) ? answer.result.content : []);

/** Whether this message answers the request with this number. */
export const answersId = (message: any, id: unknown) => !!(message?.result || message?.error) && message.id === id;

/** The message as the answer to the request with this number. An error that names no request, as a service may give when
 *  it turns one away early, answers it all the same, under that number. */
export function answerIn(message: any, id: unknown): any {
	if (answersId(message, id)) return message;
	return message?.error && (message.id ?? null) === null ? { ...message, id } : undefined;
}

/** `error` has had its keys taken out: cut first, a part of one could stay. */
export const heldBack = (service: string, error: string) =>
	log(`${service}: held back an error that names no request: ${error.slice(0, 500)}`);

/** The events of a stream that answers the request with this number. An error that names no request is held back, and
 *  `onHeld` hears of it: when the stream is over, the first such error stands as the answer, unless a message with the
 *  number has come, or the stream was cut and `resumable` says that the app can fetch the rest of it. */
export async function* withAnswer(
	source: AsyncIterable<string>,
	id: unknown,
	onHeld: (error: string) => void,
	resumable = () => false,
): AsyncGenerator<string> {
	let answered = false;
	let held: object | undefined;
	try {
		for await (const event of source) {
			const message = parsed(dataOf(event));
			answered ||= answersId(message, id);
			const found = answered ? undefined : answerIn(message, id);
			if (found) {
				held ??= found;
				onHeld(JSON.stringify(found.error));
			} else yield event;
		}
	} catch (error) {
		if (answered || !held || resumable()) throw error;
	}
	if (!answered && held) yield eventOf(JSON.stringify(held));
}

/** What an error says that does not answer its request; nothing when the message is no error. */
export function saidIn(message: any): string | undefined {
	if (!message?.error) return undefined;
	mend(message);
	return message.error.message;
}

/** Some servers send an error short of what the protocol asks, or its message alone, and an app would wait on or fail
 *  to read it. It is made whole in the service's own words. True when the answer was mended. */
export function mend(answer: any): boolean {
	const { error } = answer;
	if (!error) return false;
	const fields = typeof error === "object" && !Array.isArray(error) ? error : undefined;
	const coded = Number.isInteger(fields?.code);
	if (coded && typeof fields.message === "string" && answer.jsonrpc === "2.0") return false;
	const said = fields?.message ?? error;
	answer.jsonrpc = "2.0";
	answer.error = {
		...fields,
		code: coded ? fields.code : -32000,
		message: typeof said === "string" ? said : JSON.stringify(said),
	};
	return true;
}

/** Whether an answer is marked as an error, its blocks (the text of each, or nothing for one that is not text) and the
 *  data beside them. */
export function outcome(answer: any): { error: boolean; blocks: (string | undefined)[]; structured?: unknown } {
	if (answer.error) return { error: true, blocks: [String(answer.error.message)] };
	const texts = blocks(answer).map((part: any) => (typeof part?.text === "string" ? part.text : undefined));
	return { error: answer.result.isError === true, blocks: texts, structured: answer.result.structuredContent };
}

/** The answer with the Hub's lines after the service's own text. `failed`: the request did not work. */
export function withLines(answer: any, lines: string, failed: boolean) {
	if (answer.error) answer.error.message = [answer.error.message, lines].filter(Boolean).join("\n");
	else {
		// Something else in a result's place: the lines still need one to stand in.
		const { result } = answer;
		if (typeof result !== "object" || Array.isArray(result)) answer.result = { content: [block(String(result))] };
		if (lines) answer.result.content = [...blocks(answer), block(lines)];
		// A call refused and not answered did not work, however the service marked its reply.
		if (failed) answer.result.isError = true;
	}
	return answer;
}

/** An answer of the Hub's own: a tool error to a tool call, else a protocol error. */
export function failureOf(id: unknown, tool: boolean, text: string | undefined, lines: string[]) {
	const parts = [text, lines.join("\n")].filter((part): part is string => !!part);
	return tool
		? { jsonrpc: "2.0", id, result: { isError: true, content: parts.map(block) } }
		: { jsonrpc: "2.0", id, error: { code: -32000, message: parts.join("\n") } };
}

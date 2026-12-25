// The JSON-RPC shapes of a reply: which message answers, what it says, and where the Hub's lines go in it.
import { parsed } from "./json";
import { dataOf, eventOf } from "./stream";

const block = (text: string) => ({ type: "text", text });
/** A result's content; none when the service sent something else in its place. */
const blocks = (answer: any): unknown[] => (Array.isArray(answer.result?.content) ? answer.result.content : []);

/** Whether this message answers the request with this number. */
export const answersId = (message: any, id: unknown) => !!(message?.result || message?.error) && message.id === id;

/** The message as the answer to the request with this number. An error that does not carry the number, as a service
 *  may give when it turns a request away early, answers it all the same, under that number. */
export function answerIn(message: any, id: unknown): any {
	if (answersId(message, id)) return message;
	return message?.error ? { ...message, id } : undefined;
}

/** The events of a stream that answers the request with this number. An error that does not carry it is held back: when
 *  the stream is over, however it ends, it stands as the answer, unless a message with the number has come. */
export async function* withAnswer(source: AsyncIterable<string>, id: unknown): AsyncGenerator<string> {
	let answered = false;
	let held: object | undefined;
	try {
		for await (const event of source) {
			const message = parsed(dataOf(event));
			answered ||= answersId(message, id);
			const found = answered ? undefined : answerIn(message, id);
			if (found) held = found;
			else yield event;
		}
	} catch (error) {
		if (answered || !held) throw error;
	}
	if (!answered && held) yield eventOf(JSON.stringify(held));
}

/** Some servers send an error's message alone, where the protocol has an object. True when the answer was mended. */
export function mend(answer: any): boolean {
	if (!answer.error || typeof answer.error === "object") return false;
	answer.error = { code: -32000, message: String(answer.error) };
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

// The JSON-RPC shapes of a reply: what it says, and where the Hub's lines go in it.
const block = (text: string) => ({ type: "text", text });

/** Whether an answer is marked as an error, and the text that says why. */
export function outcome(answer: any): { error: boolean; text: string } {
	const error = !!answer.error || answer.result.isError === true;
	const content: { text?: string }[] = answer.result?.content ?? [];
	if (answer.error) return { error, text: String(answer.error.message) };
	if (error) return { error, text: content.map((part) => part.text ?? "").join("\n") };
	// A success with anything beside one block holds a result.
	return { error, text: content.length === 1 ? (content[0]!.text ?? "") : "" };
}

/** The answer with the Hub's lines after the service's own text. `failed`: the request did not work. */
export function withLines(answer: any, lines: string, failed: boolean) {
	if (answer.error) answer.error.message = [answer.error.message, lines].filter(Boolean).join("\n");
	else {
		if (lines) (answer.result.content ??= []).push(block(lines));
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

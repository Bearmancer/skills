// Server-sent events: the shape a streamed reply takes.

/** A body as the chunks it arrives in. */
export const chunksOf = (body: ReadableStream<Uint8Array>) => body as any as AsyncIterable<Uint8Array>;

/** The events of a stream, each with the blank line that ends it, as soon as it is whole. */
export async function* events(body: ReadableStream<Uint8Array>): AsyncGenerator<string> {
	const decoder = new TextDecoder();
	let rest = "";
	for await (const chunk of chunksOf(body)) {
		const gap = /\r?\n\r?\n/g;
		// Only the new text is searched, and the few characters before it: the blank line may straddle two chunks.
		gap.lastIndex = Math.max(0, rest.length - 3);
		rest += decoder.decode(chunk, { stream: true });
		let start = 0;
		while (gap.exec(rest)) {
			yield rest.slice(start, gap.lastIndex);
			start = gap.lastIndex;
		}
		rest = rest.slice(start);
	}
	rest += decoder.decode();
	if (rest) yield rest;
}

/** The data of one event: a message may be spread over several `data:` lines. */
export const dataOf = (event: string) =>
	event
		.split(/\r?\n/)
		.filter((line) => line.startsWith("data:"))
		.map((line) => line.slice(5).replace(/^ /, ""))
		.join("\n");

/** The event with other data: its other lines stay. */
export function withData(event: string, data: string): string {
	const kept = event.split(/\r?\n/).filter((line) => line && !line.startsWith("data:"));
	return [...kept, ...data.split("\n").map((line) => `data: ${line}`), "", ""].join("\n");
}

export const eventOf = (data: string) => withData("event: message", data);

export const isStream = (reply: Response) => !!reply.headers.get("content-type")?.includes("event-stream");

/** A body that sends each chunk as it comes, and stops the source when the app goes away. */
export function streamOf(chunks: AsyncGenerator<string | Uint8Array>): ReadableStream<Uint8Array> {
	const encoder = new TextEncoder();
	return new ReadableStream({
		async pull(out) {
			const { done, value } = await chunks.next();
			if (done) out.close();
			else out.enqueue(typeof value === "string" ? encoder.encode(value) : value);
		},
		async cancel() {
			await chunks.return(undefined);
		},
	});
}

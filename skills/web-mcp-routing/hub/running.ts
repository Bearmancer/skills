// How many calls are running, which the check address says and the keeper waits for before it swaps the Hub. A call runs
// until its reply has been read to its end, or dropped.
import { isStream } from "./stream";

let running = 0;
export const calls = () => running;

/** Whether this request on a service's address is only an app listening, which may go on for hours: a GET, or since the
 *  protocol of 2026-07-28 a `subscriptions/listen`, named in a header that every request carries.
 *  https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http */
export const listening = (req: Request) =>
	req.method === "GET" || req.headers.get("mcp-method") === "subscriptions/listen";

export async function counted(reply: Promise<Response>): Promise<Response> {
	running++;
	let streams = false;
	try {
		const r = await reply;
		streams = isStream(r) && !!r.body;
		return streams ? new Response(watched(r.body!), r) : r;
	} finally {
		if (!streams) running--;
	}
}

/** The same stream, which counts its call as over when it ends, fails or is dropped. */
function watched(body: ReadableStream<Uint8Array>): ReadableStream<Uint8Array> {
	const reader = body.getReader();
	let ended = false;
	const end = () => {
		if (!ended) running--;
		ended = true;
	};
	return new ReadableStream({
		async pull(out) {
			const { done, value } = await reader.read().catch((error) => {
				end();
				throw error;
			});
			if (!done) return out.enqueue(value);
			end();
			out.close();
		},
		cancel(reason) {
			end();
			return reader.cancel(reason);
		},
	});
}

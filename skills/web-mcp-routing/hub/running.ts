// How many calls are running, which the check address says and the keeper waits for before it swaps the Hub. A call runs
// until its reply has been read to its end, or dropped.
import type { Service } from "./settings";
import { begun } from "./streams";

let running = 0;
export const calls = () => running;

/** Whether this request on a service's address is only an app listening, which may go on for hours: a GET, unless it
 *  fetches the rest of a call's cut stream, or since the protocol of 2026-07-28 a `subscriptions/listen`, named in a
 *  header that every request carries.
 *  https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http */
export const listening = (service: Service, req: Request) =>
	req.method === "GET" && !begun(service, req.headers) || req.headers.get("mcp-method") === "subscriptions/listen";

export async function counted(reply: Promise<Response>): Promise<Response> {
	running++;
	const r = await reply.catch((error) => {
		running--;
		throw error;
	});
	if (r.body) return new Response(watched(r.body), r);
	running--;
	return r;
}

/** The same body, which counts its call as over when it has been read to its end, has failed, or has been dropped. */
function watched(body: ReadableStream<Uint8Array>): ReadableStream<Uint8Array> {
	const reader = body.getReader();
	let ended = false;
	let dropped = false;
	const end = () => {
		if (!ended) running--;
		ended = true;
	};
	return new ReadableStream({
		async pull(out) {
			// A read under way when the app drops the reply ends at once, before what relays it has: not the call's end.
			const { done, value } = await reader.read().catch((error) => {
				if (!dropped) end();
				throw error;
			});
			if (dropped) return;
			if (!done) return out.enqueue(value);
			end();
			out.close();
		},
		async cancel(reason) {
			dropped = true;
			// What relays the reply writes its last records as it ends: only then is the call over.
			try {
				await reader.cancel(reason);
			} finally {
				end();
			}
		},
	});
}

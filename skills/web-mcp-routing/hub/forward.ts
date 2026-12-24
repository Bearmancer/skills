// Carries one request of an app to a service and the service's reply back, and repeats it on the next key when the
// verdict allows.
import { readBalance } from "./balance";
import { type Key, mark, pick, readKeys } from "./keys";
import type { Service } from "./settings";
import { decide, type Reply } from "./verdict";

/** Headers of one hop, of the app's own credentials or of a sign-in: never carried across. */
const DROP = [
	"host",
	"connection",
	"keep-alive",
	"transfer-encoding",
	"content-length",
	"content-encoding",
	"accept-encoding",
	"authorization",
	"proxy-authorization",
	"cookie",
	"set-cookie",
	"origin",
	"www-authenticate",
];
function carried(from: Headers): Headers {
	const headers = new Headers(from);
	for (const name of DROP) headers.delete(name);
	return headers;
}

const parsed = (text: string | undefined): any => {
	try {
		return JSON.parse(text ?? "");
	} catch {
		return undefined;
	}
};

/** The data of one stream event: a message may be spread over several `data:` lines. */
const dataOf = (event: string) =>
	event
		.split(/\r?\n/)
		.filter((line) => line.startsWith("data:"))
		.map((line) => line.slice(5).replace(/^ /, ""))
		.join("\n");

/** Whole events pass on as they arrive; `settle` may replace the message inside one. */
function events(body: ReadableStream<Uint8Array>, settle: (message: string) => Promise<string>) {
	let rest = "";
	const passed = async (event: string) => {
		const was = dataOf(event);
		const now = was ? await settle(was) : was;
		if (now === was) return event;
		return [...event.split(/\r?\n/).filter((line) => line && !line.startsWith("data:")), `data: ${now}`].join("\n");
	};
	const whole = new TransformStream<string, string>({
		async transform(chunk, out) {
			rest += chunk;
			const gap = /\r?\n\r?\n/g;
			let start = 0;
			for (let found = gap.exec(rest); found; found = gap.exec(rest)) {
				out.enqueue((await passed(rest.slice(start, found.index))) + found[0]);
				start = gap.lastIndex;
			}
			rest = rest.slice(start);
		},
		async flush(out) {
			if (rest) out.enqueue(await passed(rest));
		},
	});
	return body.pipeThrough(new TextDecoderStream() as any).pipeThrough(whole).pipeThrough(new TextEncoderStream());
}

/** The message that answers `id`, out of a repeated request's reply, whichever way it came back. */
async function answerIn(r: Response, id: unknown): Promise<string> {
	const text = await r.text();
	const streamed = r.headers.get("content-type")?.includes("event-stream");
	const messages = streamed ? text.split(/\r?\n\r?\n/).map(dataOf) : [text];
	return messages.find((message) => parsed(message)?.id === id) ?? text;
}

export async function forward(name: string, service: Service, req: Request): Promise<Response> {
	const body = req.method === "POST" ? await req.text() : undefined;
	const msg = parsed(body) ?? {};
	const call = msg.method === "tools/call";
	/** The keys this request has used: a repeat tries each at most once. */
	const tried = new Set<string>();

	/** Judge a reply, mark the key, and say whether to send the request again on the next key. */
	async function again(keys: Key[], key: Key, reply: Reply): Promise<boolean> {
		const verdict = await decide(service, reply, () => readBalance(name, service, key));
		if (!verdict || verdict.kind === "not the key") return false;
		mark(name, key, verdict.kind);
		const next = pick(name, keys, tried);
		return !!next && (verdict.refused || !call);
	}

	async function attempt(): Promise<Response> {
		const keys = readKeys(name);
		const key = pick(name, keys, tried)!;
		tried.add(key.fp);
		const headers = carried(req.headers);
		headers.set(service.header, service.prefix + key.key);
		const r = await fetch(service.url, {
			method: req.method,
			headers,
			body,
			signal: req.signal,
			redirect: "manual",
			timeout: false,
		} as RequestInit);
		const out = { status: r.status, headers: carried(r.headers) };
		if (!call) return new Response(r.body, out);

		/** One message of a tool call's reply: the final one is judged, every other passes as it was. */
		async function settle(message: string): Promise<string> {
			const m = parsed(message);
			if (m?.id !== msg.id || !(m.result || m.error)) return message;
			const error = !!m.error || m.result.isError === true;
			const blocks: { type?: string; text?: string }[] = m.result?.content ?? [];
			const text = m.error
				? String(m.error.message)
				: error
					? blocks.map((block) => block.text ?? "").join("\n")
					: (blocks[0]?.text ?? "");
			if (await again(keys, key!, { error, tool: true, text })) return answerIn(await attempt(), msg.id);
			return message;
		}
		if (r.headers.get("content-type")?.includes("event-stream")) return new Response(events(r.body!, settle), out);
		return new Response(await settle(await r.text()), out);
	}

	return attempt();
}

// Carries one request of an app to a service and the service's reply back, and repeats it on the next key when the
// verdict allows.
import { readBalance } from "./balance";
import { type Key, KeysFault, mark, markOf, pick, readKeys, takeUntold, usable } from "./keys";
import { says } from "./says";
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
		const kept = event.split(/\r?\n/).filter((line) => line && !line.startsWith("data:"));
		return [...kept, ...now.split("\n").map((line) => `data: ${line}`)].join("\n");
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

/** What follows from a reply: send the request again, or pass it back with the Hub's lines. */
type Ruling = "again" | { failed: boolean; lines: string[] };

export async function forward(name: string, service: Service, req: Request): Promise<Response> {
	const body = req.method === "POST" ? await req.text() : undefined;
	const msg = parsed(body) ?? {};
	const call = msg.method === "tools/call";
	const id = msg.id ?? null;
	/** The keys this request has used: a repeat tries each at most once. */
	const tried = new Set<string>();
	/** The labels of the keys this request found to be invalid. */
	const invalid = new Set<string>();
	/** The keys this request has sent: nothing that goes back may quote one. */
	const sent: string[] = [];
	const scrub = (text: string) => sent.reduce((clean, key) => clean.replaceAll(key, "[key]"), text);

	const noUsable = (keys: Key[]) =>
		says.noUsableKey(
			name,
			keys.flatMap((key) => {
				const found = markOf(name, key);
				return found ? [{ label: key.label, ...found }] : [];
			}),
		);

	/** The Hub's lines for this reply. A tool reply also names every invalid key, also when the repeat worked. */
	function hubLines(keys: Key[], lines: string[]): string[] {
		if (!call) return lines;
		const named = new Set([...invalid, ...takeUntold(name, keys)]);
		return [...[...named].map((label) => says.invalid(name, label)), ...lines];
	}

	const block = (text: string) => ({ type: "text", text });
	/** The service's text and the Hub's lines, as a tool error or as a protocol error. Never a 401 or 403. */
	function failure(text: string | undefined, lines: string[]): Response {
		const parts = [text, lines.join("\n")].filter((part): part is string => !!part);
		return Response.json(
			call
				? { jsonrpc: "2.0", id, result: { isError: true, content: parts.map(block) } }
				: { jsonrpc: "2.0", id, error: { code: -32000, message: parts.join("\n") } },
		);
	}

	/** Judge a reply and mark the key it blames. */
	async function judge(keys: Key[], key: Key, reply: Reply): Promise<Ruling> {
		const verdict = await decide(service, reply, () => readBalance(name, service, key));
		if (!verdict || verdict.kind === "not the key") return { failed: false, lines: [] };
		const { kind, refused } = verdict;
		mark(name, key, kind, verdict.left);
		if (kind === "invalid") invalid.add(key.label);
		const next = await pick(name, service, keys, tried);
		// Anything but a tool call is judged only when it was refused, so it is repeated.
		if (next && (refused || kind === "invalid")) return "again";
		const nothing = !usable(name, keys).length;
		if (kind !== "invalid" && call && !(refused && nothing)) {
			return { failed: true, lines: [says.mayHaveRun(name, key.label, kind, next?.label)] };
		}
		return { failed: true, lines: nothing ? [noUsable(keys)] : [] };
	}

	/** Send the request on the best key and pass its reply back. */
	async function send(): Promise<Response> {
		const keys = await readKeys(name);
		// Listing and connecting cost nothing, so a marked key that is not invalid still serves them.
		const key = (await pick(name, service, keys, tried))
			?? (call ? undefined : keys.find((key) => !tried.has(key.fp) && markOf(name, key)?.kind !== "invalid"));
		if (!key) return failure(undefined, hubLines(keys, [noUsable(keys)]));
		tried.add(key.fp);
		sent.push(key.key);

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

		if (!r.ok) {
			const text = scrub(await r.text());
			const ruling = await judge(keys, key, { status: r.status, error: true, tool: call, text });
			if (ruling === "again") return attempt();
			const lines = hubLines(keys, ruling.lines);
			if (!lines.length && r.status !== 401 && r.status !== 403) return new Response(text || null, out);
			return failure(text || `${name} answered HTTP ${r.status}`, lines);
		}
		/** One message of the reply, without the key. Of a tool call the final one is judged, and nothing comes back when
		 *  the request is to be sent again instead. */
		async function settle(raw: string): Promise<string | undefined> {
			const message = scrub(raw);
			const m = call ? parsed(message) : undefined;
			if (!m || m.id !== msg.id || !(m.result || m.error)) return message;
			const error = !!m.error || m.result.isError === true;
			const content: { type?: string; text?: string }[] = m.result?.content ?? [];
			const text = m.error
				? String(m.error.message)
				: error
				? content.map((part) => part.text ?? "").join("\n")
				: (content[0]?.text ?? "");
			const ruling = await judge(keys, key!, { error, tool: true, text });
			if (ruling === "again") return undefined;
			const lines = hubLines(keys, ruling.lines).join("\n");
			if (!lines && !ruling.failed) return message;
			if (m.error) m.error.message = [m.error.message, lines].filter(Boolean).join("\n");
			else {
				if (lines) (m.result.content ??= []).push(block(lines));
				// A call refused and not answered did not work, however the service marked its reply.
				if (ruling.failed) m.result.isError = true;
			}
			return JSON.stringify(m);
		}
		if (r.headers.get("content-type")?.includes("event-stream")) {
			return new Response(events(r.body!, async (message) => (await settle(message)) ?? repeated()), out);
		}
		const reply = await settle(await r.text());
		return reply === undefined ? attempt() : new Response(reply || null, out);
	}

	/** The answer to this call out of a repeat of it, whichever way it came back: for a stream already under way. */
	async function repeated(): Promise<string> {
		const r = await attempt();
		const text = await r.text();
		const streamed = r.headers.get("content-type")?.includes("event-stream");
		const messages = streamed ? text.split(/\r?\n\r?\n/).map(dataOf) : [text];
		const answer = messages.find((message) => parsed(message)?.id === msg.id);
		return answer ?? (await failure(`${name} answered HTTP ${r.status}: ${text}`, []).text());
	}

	async function attempt(): Promise<Response> {
		try {
			return await send();
		} catch (error) {
			if (req.signal.aborted) throw error;
			if (error instanceof KeysFault) return failure(undefined, [says.keysFault(name, error.file)]);
			return failure(scrub(`${name}: ${(error as Error).message}`), []);
		}
	}

	return attempt();
}

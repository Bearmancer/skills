// Carries one request of an app to a service and the service's reply back, and repeats it on the next key when the
// verdict allows.
import { readBalance } from "./balance";
import { parsed } from "./json";
import { type Key, KeysFault, mark, markOf, pick, readKeys, takeUntold, usable } from "./keys";
import { failureOf, outcome, withLines } from "./rpc";
import { says } from "./says";
import { credential, type Service } from "./settings";
import { dataOf, eventOf, events, isStream, streamOf, withData } from "./stream";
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

/** What follows from a reply: send the request again, or pass it back with the Hub's lines. */
type Ruling = "again" | { failed: boolean; lines: string[] };
/** One message of a reply as it goes back; nothing when the request is to be sent again instead. */
type Settle = (message: string) => Promise<string | undefined>;

export async function forward(service: Service, req: Request): Promise<Response> {
	const { name } = service;
	const body = req.method === "POST" ? await req.text() : undefined;
	const msg = parsed(body) ?? {};
	const call = msg.method === "tools/call";
	/** A failure of these is judged even when the service did not refuse. */
	const judged = call || msg.method === "tools/list" || msg.method === "initialize";
	const id = msg.id ?? null;
	/** The keys this request has used: a repeat tries each at most once. */
	const tried = new Set<string>();
	/** The labels of the keys this request found to be invalid. */
	const invalid = new Set<string>();
	/** The keys this request has sent: nothing that goes back may quote one. */
	const sent: string[] = [];
	const scrub = (text: string) => sent.reduce((clean, key) => clean.replaceAll(key, "[key]"), text);
	const scrubbed = (headers: Headers) => new Headers([...headers].map(([header, value]) => [header, scrub(value)]));

	/** Whether this message answers the app's request. */
	const answers = (message: any) => !!(message?.result || message?.error) && message.id === msg.id;
	const failure = (text: string | undefined, lines: string[]) => Response.json(failureOf(id, call, text, lines));
	const errorText = (error: unknown) => scrub(`${name}: ${(error as Error).message}`);

	const noUsable = (keys: Key[]) =>
		says.noUsableKey(
			name,
			keys.flatMap((key) => {
				const found = markOf(key);
				return found ? [{ label: key.label, ...found }] : [];
			}),
		);

	/** The Hub's lines for this reply. A tool reply also names every invalid key, also when the repeat worked. */
	function hubLines(keys: Key[], lines: string[]): string[] {
		if (!call) return lines;
		const named = new Set([...invalid, ...takeUntold(keys)]);
		return [...[...named].map((label) => says.invalid(name, label)), ...lines];
	}

	/** The key to send on. All but a tool call cost nothing, so a marked key that is not invalid still serves them. */
	async function choose(keys: Key[]): Promise<Key | undefined> {
		const best = await pick(service, keys, tried);
		if (best || call) return best;
		return keys.find((key) => !tried.has(key.fingerprint) && markOf(key)?.kind !== "invalid");
	}

	/** Judge a reply and mark the key it blames. */
	async function judge(keys: Key[], key: Key, reply: Reply): Promise<Ruling> {
		const verdict = await decide(service, reply, () => readBalance(service, key));
		if (!verdict || verdict.kind === "not the key") return { failed: false, lines: [] };
		const { kind, refused } = verdict;
		mark(service, key, kind, verdict.left);
		if (kind === "invalid") invalid.add(key.label);
		else if (call && !refused) {
			// The call may have done work, so it is not repeated: move for the next one.
			const next = await pick(service, keys, new Set());
			const moved = next && next.id !== key.id ? next.label : undefined;
			return { failed: true, lines: [says.mayHaveRun(name, key.label, kind, moved)] };
		}
		if (await choose(keys)) return "again";
		const nothing = !usable(service, keys).length;
		return { failed: true, lines: nothing || (call && refused) ? [noUsable(keys)] : [] };
	}

	/** Send the request on the best key and pass its reply back. */
	async function send(): Promise<Response> {
		const keys = await readKeys(service);
		const key = await choose(keys);
		if (!key) return failure(undefined, hubLines(keys, [noUsable(keys)]));
		tried.add(key.fingerprint);
		sent.push(key.key);

		const headers = carried(req.headers);
		headers.set(...credential(service, key.key));
		const r = await fetch(service.url, {
			method: req.method,
			headers,
			body,
			signal: req.signal,
			redirect: "manual",
			timeout: false,
		} as RequestInit);
		const out = { status: r.status, headers: scrubbed(carried(r.headers)) };

		if (!r.ok) {
			const text = scrub(await r.text());
			const ruling = await judge(keys, key, { status: r.status, error: true, judged, text });
			if (ruling === "again") return attempt();
			const lines = hubLines(keys, ruling.lines);
			// A 401 or 403 makes an app sign in, and a redirect would take it past the Hub.
			const asItIs = !lines.length && r.status >= 400 && r.status !== 401 && r.status !== 403;
			if (asItIs) return new Response(text || null, out);
			return failure(text || `${name} answered HTTP ${r.status}`, lines);
		}
		async function settle(raw: string): Promise<string | undefined> {
			const message = scrub(raw);
			const answer = judged ? parsed(message) : undefined;
			if (!answers(answer)) return message;
			const ruling = await judge(keys, key!, { ...outcome(answer), judged });
			if (ruling === "again") return undefined;
			const lines = hubLines(keys, ruling.lines).join("\n");
			if (!lines && !ruling.failed) return message;
			return JSON.stringify(withLines(answer, lines, ruling.failed));
		}
		if (isStream(r)) return new Response(streamOf(relayed(r.body!, settle)), out);
		const reply = await settle(await r.text());
		return reply === undefined ? attempt() : new Response(reply || null, out);
	}

	/** A streamed reply, event by event. In place of a message to be sent again comes what the repeat brings. */
	async function* relayed(source: ReadableStream<Uint8Array>, settle: Settle): AsyncGenerator<string | Uint8Array> {
		let answered = false;
		try {
			for await (const event of events(source)) {
				const clean = scrub(event);
				const message = dataOf(clean);
				const settled = message ? await settle(message) : message;
				if (settled === undefined) return yield* repeated();
				answered ||= answers(parsed(settled));
				yield settled === message ? clean : withData(clean, settled);
			}
		} catch (error) {
			if (req.signal.aborted || answered || id === null) throw error;
			yield eventOf(JSON.stringify(failureOf(id, call, errorText(error), [])));
		}
	}

	/** The repeat's reply, put into a stream already under way. */
	async function* repeated(): AsyncGenerator<string | Uint8Array> {
		const r = await attempt();
		if (isStream(r)) return yield* r.body as any as AsyncIterable<Uint8Array>;
		const text = await r.text();
		const other = () => failureOf(id, call, `${name} answered HTTP ${r.status}: ${text}`, []);
		yield eventOf(answers(parsed(text)) ? text : JSON.stringify(other()));
	}

	async function attempt(): Promise<Response> {
		try {
			return await send();
		} catch (error) {
			if (req.signal.aborted) throw error;
			if (error instanceof KeysFault) return failure(undefined, [says.keysFault(name, error.file)]);
			return failure(errorText(error), []);
		}
	}

	return attempt();
}

// Carries one request of an app to a service and the service's reply back, and repeats it on the next key when the
// verdict allows. A request is a message to the hosted MCP server or, on a plain route, a request to the service's API.
import { readBalance } from "./balance";
import { parsed } from "./json";
import {
	type Key,
	KeysFault,
	leave,
	mark,
	markOf,
	pick,
	pickForListing,
	readAgain,
	readKeys,
	savedList,
	saveList,
	takeUntold,
	usable,
	use,
	watch,
} from "./keys";
import { log } from "./log";
import { fields, withHub } from "./plain";
import { failureOf, mend, outcome, withLines } from "./rpc";
import { says } from "./says";
import { credential, type Service } from "./settings";
import { chunksOf, dataOf, eventOf, events, isStream, streamOf, withData } from "./stream";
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

/** What follows from a reply: send the request again, or pass it back with the Hub's lines. `stuck`: no key is usable. */
type Ruling = "again" | { failed: boolean; stuck?: boolean; lines: string[] };
/** What the Hub answers when it has no reply to pass on. `stuck`: no key is usable, or the keys file is at fault. */
type Failure = { text?: string; lines: string[]; stuck?: boolean };
/** One message of a reply as it goes back; nothing when the request is to be sent again instead. */
type Settle = (message: string) => Promise<string | undefined>;
/** The Hub's answer to a request that lost its reply; nothing when the request is to be sent again instead. */
type Lost = (error: unknown) => Promise<Failure | undefined>;

/** A reply on a plain route with the Hub's own status and body. */
function plainReply(status: number, text: string | undefined, lines: string[], from?: Headers): Response {
	const headers = new Headers(from);
	headers.set("content-type", "application/json");
	return new Response(withHub(text, lines), { status, headers });
}

/** `path` is what follows the plain route in the address; none for the hosted MCP server. */
export async function forward(service: Service, req: Request, path?: string): Promise<Response> {
	const { name } = service;
	const plain = path !== undefined;
	const body = req.method === "POST" ? await req.text() : undefined;
	const msg = (plain ? undefined : parsed(body)) ?? {};
	const call = plain || msg.method === "tools/call";
	const listing = msg.method === "tools/list";
	/** A failure of these is judged even when the service did not refuse. */
	const judged = call || listing || msg.method === "initialize";
	const id = msg.id ?? null;
	/** The keys this request has used: a repeat tries each at most once. */
	const tried = new Set<string>();
	/** The labels of the keys this request found to be invalid. */
	const invalid = new Set<string>();
	/** The keys this request has sent, as they are and as JSON writes them: nothing that goes back may quote one. */
	const sent: string[] = [];
	/** Whether the app has had its answer out of a stream. */
	let answered = false;
	/** A key was asleep: the key that answers becomes the key in use, and none before it. */
	let dozing = false;
	const scrub = (text: string) => sent.reduce((clean, key) => clean.replaceAll(key, "[key]"), text);
	const scrubbed = (headers: Headers) => new Headers([...headers].map(([header, value]) => [header, scrub(value)]));

	/** Whether this message answers the app's request. */
	const answers = (message: any) => !!(message?.result || message?.error) && message.id === msg.id;
	const message = ({ text, lines }: Failure) => failureOf(id, call, text, lines);
	/** `status` is what a plain route answers when a key is usable; an app's request always succeeds as HTTP. */
	const failure = (of: Failure, status = 502) =>
		plain ? plainReply(of.stuck ? 503 : status, of.text, of.lines) : Response.json(message(of));
	const errorText = (error: unknown) => scrub(`${name}: ${(error as Error).message}`);
	const faultOf = (error: unknown): Failure =>
		error instanceof KeysFault
			? { lines: [says.keysFault(name, error.file)], stuck: true }
			: { text: errorText(error), lines: [] };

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

	/** The key to send on. Before there is none, a keys file that may be half saved is read again, into `keys`. */
	async function choose(keys: Key[]): Promise<Key | undefined> {
		const found = await best(keys);
		if (found) return found;
		const later = await readAgain(service);
		if (!later) return undefined;
		keys.splice(0, keys.length, ...later);
		return best(keys);
	}

	/** All but a tool call cost nothing, so a marked key that is not invalid still serves them. */
	async function best(keys: Key[]): Promise<Key | undefined> {
		if (listing) return pickForListing(service, keys, tried);
		const key = await pick(service, keys, tried, !dozing);
		if (key || call) return key;
		return keys.find((other) => !tried.has(other.id) && markOf(other)?.kind !== "invalid");
	}

	/** Judge a reply and mark the key it blames. */
	async function judge(keys: Key[], key: Key, reply: Reply): Promise<Ruling> {
		const verdict = await decide(service, reply, () => readBalance(service, key));
		if (dozing && (!verdict || verdict.kind === "not the key")) use(service, key);
		if (!verdict || verdict.kind === "not the key") {
			const unread = (error: Error) => log(`${name}: balance not read after a call: ${error.message}`);
			if (call) void watch(service, key).catch(unread);
			return { failed: false, lines: [] };
		}
		if (verdict.kind === "asleep") dozing = true;
		else if (verdict.kind !== "in doubt") mark(service, key, verdict);
		// The file may have been edited while the request ran: the next key comes from it as it is now. A file that no
		// longer reads stops the service, yet what this reply said still stands.
		let current = keys;
		const stopped: string[] = [];
		try {
			current = await readKeys(service);
		} catch (error) {
			if (!(error instanceof KeysFault)) throw error;
			stopped.push(says.keysFault(name, error.file));
		}
		const { refused } = verdict;
		if (verdict.kind === "invalid") invalid.add(key.label);
		else if (verdict.kind === "in doubt") {
			// Not repeated, unless the request costs nothing: move for the next one.
			const next = leave(service, current, key);
			const line = says.inDoubt(name, key.label, verdict.doubt, next);
			if (call) return { failed: true, lines: [line, ...stopped] };
		} else if (verdict.kind !== "asleep" && call && !refused) {
			// The call may have done work, so it is not repeated: move for the next one.
			const next = await pick(service, current, new Set());
			const moved = next && next.id !== key.id ? next.label : undefined;
			return { failed: true, lines: [says.mayHaveRun(name, key.label, verdict.kind, moved), ...stopped] };
		}
		if (stopped.length) return { failed: true, stuck: true, lines: stopped };
		if (await choose(current)) return "again";
		// Every key asleep is the service's own error. One that is marked was not asleep.
		if (verdict.kind === "asleep" && !current.some(markOf)) return { failed: true, lines: [] };
		// A key the service rejects has refused the call, however the reply words it.
		const stuck = !usable(service, current).length || (call && (refused || verdict.kind === "invalid"));
		return { failed: true, stuck, lines: stuck ? [noUsable(current)] : [] };
	}

	/** A service that gave no reply, or half of one, failed the request like any other error. */
	async function lost(keys: Key[], key: Key, error: unknown): Promise<Failure | undefined> {
		if (error instanceof KeysFault) throw error;
		const text = errorText(error);
		dozing = false; // no reply is no answer: the key that was to prove itself has not
		const ruling = await judge(keys, key, { error: true, judged, blocks: [text] });
		if (ruling === "again") return undefined;
		return { text, lines: hubLines(keys, ruling.lines), stuck: ruling.stuck };
	}

	/** Send the request on the best key and pass its reply back. */
	async function send(): Promise<Response> {
		const keys = await readKeys(service);
		const key = await choose(keys);
		if (!key) {
			// A key may be other than invalid and still unproven, when its balance read gives no answer.
			const unchecked = listing && keys.some((other) => markOf(other)?.kind !== "invalid");
			const line = unchecked ? says.unlisted(name) : noUsable(keys);
			return failure({ lines: hubLines(keys, [line]), stuck: true });
		}
		tried.add(key.id);
		sent.push(key.key, JSON.stringify(key.key).slice(1, -1));
		// The longest first: a key may begin like another, as a half-saved file can leave it.
		sent.sort((a, b) => b.length - a.length);
		try {
			return await exchange(keys, key);
		} catch (error) {
			if (req.signal.aborted) throw error;
			const answer = await lost(keys, key, error);
			return answer ? failure(answer) : attempt();
		}
	}

	async function exchange(keys: Key[], key: Key): Promise<Response> {
		const headers = carried(req.headers);
		headers.set(...credential(service, key.key));
		const r = await fetch(plain ? service.api + path : service.url, {
			method: req.method,
			headers,
			body,
			signal: req.signal,
			redirect: "manual",
			timeout: false,
		} as RequestInit);
		const out = { status: r.status, headers: scrubbed(carried(r.headers)) };

		if (!r.ok) {
			// A body cut off midway costs the text, never the status.
			const text = scrub(
				await r.text().catch((error) => {
					if (req.signal.aborted) throw error;
					return errorText(error);
				}),
			);
			const ruling = await judge(keys, key, { status: r.status, error: true, judged, blocks: [text] });
			if (ruling === "again") return attempt();
			const lines = hubLines(keys, ruling.lines);
			// A 401 or 403 makes an app sign in, and a redirect would take the caller past the Hub.
			const asItIs = r.status >= 400 && (plain || (r.status !== 401 && r.status !== 403));
			if (asItIs && !lines.length) return new Response(text || null, out);
			if (asItIs && plain) return plainReply(ruling.stuck ? 503 : r.status, text, lines, out.headers);
			return failure({ text: text || `${name} answered HTTP ${r.status}`, lines, stuck: ruling.stuck });
		}
		if (plain) return passed(keys, key, r, out);
		async function settle(raw: string): Promise<string | undefined> {
			const message = scrub(raw);
			const answer = judged ? parsed(message) : undefined;
			if (!answers(answer)) return message;
			const mended = mend(answer);
			const ruling = await judge(keys, key, { ...outcome(answer), judged });
			if (ruling === "again") return undefined;
			const lines = hubLines(keys, ruling.lines).join("\n");
			if (!lines && !ruling.failed) return mended ? JSON.stringify(answer) : message;
			return JSON.stringify(withLines(answer, lines, ruling.failed));
		}
		if (isStream(r)) {
			return new Response(streamOf(relayed(r.body!, settle, (error) => lost(keys, key, error))), out);
		}
		const reply = await settle(await r.text());
		return reply === undefined ? attempt() : new Response(reply || null, out);
	}

	/** A success on a plain route. A streamed one passes as it comes; only a whole body is judged. */
	async function passed(keys: Key[], key: Key, r: Response, out: { status: number; headers: Headers }) {
		if (isStream(r)) return new Response(streamOf(cleaned(r.body!)), out);
		const text = scrub(await r.text());
		const ruling = await judge(keys, key, { error: false, judged, blocks: [text] });
		if (ruling === "again") return attempt();
		// The lines need an object to stand in; a key left unnamed here is named by a later reply.
		const lines = fields(text) ? hubLines(keys, ruling.lines) : [];
		if (!lines.length) return new Response(text, out);
		return plainReply(ruling.stuck ? 503 : out.status, text, lines, out.headers);
	}

	async function* cleaned(source: ReadableStream<Uint8Array>): AsyncGenerator<string> {
		for await (const event of events(source)) yield scrub(event);
	}

	/** A streamed reply, event by event. In place of a message to be sent again comes what the repeat brings. */
	async function* relayed(
		source: ReadableStream<Uint8Array>,
		settle: Settle,
		onLost: Lost,
	): AsyncGenerator<string | Uint8Array> {
		/** An app resumes a stream whose events are numbered, and gets its answer there. */
		let resumable = false;
		try {
			for await (const event of events(source)) {
				const clean = scrub(event);
				const finished = /\n\r?\n$/.test(clean);
				// An app keeps the number of a finished event only, and an empty one is no number.
				if (finished && /^id:/m.test(clean)) resumable = /^id:[ \t]*\S/m.test(clean);
				const message = dataOf(clean);
				const settled = message ? await settle(message) : message;
				if (settled === undefined) return yield* repeated();
				const answering = answers(parsed(settled));
				answered ||= answering;
				// An app drops an event that was never finished. So the answer is given its end, and a scrap before the
				// answer is left out, where it would run into what stands in for it.
				if (!finished && !answered) continue;
				const passed = settled === message ? clean : withData(clean, settled);
				yield answering && !finished && settled === message ? `${passed}\n\n` : passed;
			}
			if (!answered && !resumable && id !== null) throw new Error("the stream ended without an answer");
		} catch (error) {
			if (answered) return; // the app has its answer: nothing it waits for is lost
			if (req.signal.aborted || id === null) throw error;
			const answer = await onLost(error).catch(faultOf);
			if (!answer) return yield* repeated();
			yield eventOf(JSON.stringify(message(answer)));
		}
	}

	/** The repeat's reply, put into a stream already under way. */
	async function* repeated(): AsyncGenerator<string | Uint8Array> {
		const r = await attempt();
		if (isStream(r)) return yield* chunksOf(r.body!);
		const text = await r.text();
		const wrapped = () => failureOf(id, call, `${name} answered HTTP ${r.status}: ${text}`, []);
		answered = true;
		yield eventOf(answers(parsed(text)) ? text : JSON.stringify(wrapped()));
	}

	async function attempt(): Promise<Response> {
		try {
			return await send();
		} catch (error) {
			if (req.signal.aborted) throw error;
			return failure(faultOf(error));
		}
	}

	/** A listing that brought tools is kept; one that brought none gets the last list, so that tools never vanish. */
	async function listed(r: Response): Promise<Response> {
		const page = String(msg.params?.cursor ?? "");
		const body = await r.text();
		const messages = isStream(r) ? body.split(/\r?\n\r?\n/).map(dataOf) : [body];
		const answer = messages.map(parsed).find(answers);
		if (answer?.result?.tools?.length) {
			saveList(service, page, answer.result);
			return new Response(body, r);
		}
		const result = savedList(service, page);
		return result ? Response.json({ jsonrpc: "2.0", id, result }) : new Response(body, r);
	}

	return listing ? listed(await attempt()) : attempt();
}

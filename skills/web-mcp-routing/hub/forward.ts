// Carries one request of an app to a service and the service's reply back, and repeats it on the next key when the
// verdict allows. A request is a message to the hosted MCP server or, on a plain route, a request to the service's API.
import { browserEnded } from "./browser";
import { choose } from "./choose";
import { keepJobs } from "./jobs";
import { parsed } from "./json";
import { type Failure, hubLines, judge, judgeCut, lost, noUsable, wanted } from "./judge";
import { type Key, KeysFault, ownerOf, readKeys } from "./keys";
import { listed } from "./listing";
import { log } from "./log";
import { markOf } from "./marks";
import { fields, withHub } from "./plain";
import { answers, appRequest, errorText, scrub } from "./request";
import { failureOf, mend, outcome, withLines } from "./rpc";
import { says } from "./says";
import { cancel, close, handshakeOf, hold, lose, opened, sentBy, SESSION, sessionFor } from "./sessions";
import { credential, type Service } from "./settings";
import { chunksOf, dataOf, eventOf, events, isStream, streamOf, withData } from "./stream";
import { follow } from "./streams";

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

/** The first revision of the protocol whose streams cannot be resumed. */
const NO_RESUMING = "2026-07-28";

/** A stream to listen on that the service would not open: the protocol lets a server offer none, and an app that hears so
 *  asks no more. */
const noStream = () => new Response(null, { status: 405, headers: { allow: "POST, DELETE" } });

/** One message of a reply as it goes back; nothing when the request is to be sent again instead. */
type Settle = (message: string) => Promise<string | undefined>;
/** The Hub's answer to a request that lost its reply; nothing when the request is to be sent again instead. */
type Lost = (error: unknown) => Promise<Failure | undefined>;

/** A reply the service did not give, or gave only half of. Any other error is the Hub's own, and no key's fault. */
class LostReply extends Error {
	constructor(cause: unknown) {
		super((cause as Error).message);
	}
}
/** A request to the service, or a read of its reply. */
const fromService = <T>(work: Promise<T>) => work.catch((error) => Promise.reject(new LostReply(error)));
/** A stream of the service's, event by event. */
async function* received(source: ReadableStream<Uint8Array>): AsyncGenerator<string> {
	try {
		yield* events(source);
	} catch (error) {
		throw new LostReply(error);
	}
}

/** A reply on a plain route with the Hub's own status and body. */
function plainReply(status: number, text: string | undefined, lines: string[], from?: Headers): Response {
	const headers = new Headers(from);
	headers.set("content-type", "application/json");
	return new Response(withHub(text, lines), { status, headers });
}

export async function forward(service: Service, req: Request, path?: string): Promise<Response> {
	const ask = await appRequest(service, req, path);
	const { name } = service;
	const { plain, body, msg, call, judged, id, listing } = ask;
	/** The session the app sent; an `initialize` sends none. */
	const app = ask.session;
	const tool = String(msg.params?.name ?? "");
	const route = path?.split("?")[0] ?? "";
	const unheard = app !== undefined && msg.method === "notifications/cancelled"
		&& cancel(service, app, msg.params?.requestId);
	/** This request, held from before a key is chosen, so that the app may cancel it at any time. */
	const held = app !== undefined && msg.method && id !== null ? hold(service, app, id) : undefined;
	/** A cancelled request is not sent, or sent again, and no answer that stays out is lost. */
	const cancelled = () => !!held?.cancelled;
	const givenUp = () => new Response(null, { status: 202 });
	/** Nothing waits for the reply: the app has cancelled the request, or dropped its connection. */
	const unwanted = () => cancelled() || req.signal.aborted;
	const scrubbed = (headers: Headers) =>
		new Headers([...headers].map(([header, value]) => [header, scrub(ask, value)]));

	const message = ({ text, lines }: Failure) => failureOf(id, call, text, lines);
	/** `status` is what a plain route answers when a key is usable; an app's request always succeeds as HTTP. */
	function failure(of: Failure, status = 502): Response {
		if (plain) return plainReply(of.stuck ? 503 : status, of.text, of.lines);
		if (ask.listen) return noStream();
		// A resumed stream takes its answer as an event.
		if (!ask.resumes) return Response.json(message(of));
		const headers = { "content-type": "text/event-stream" };
		return new Response(eventOf(JSON.stringify(message(of))), { headers });
	}
	/** What goes back when no reply can: the file at fault, or what went wrong in the Hub. */
	function faultOf(error: unknown): Failure {
		if (error instanceof KeysFault) return { lines: [says.keysFault(name, error.file)], stuck: true };
		const text = errorText(ask, error);
		log(`the Hub failed: ${text}`);
		return { text, lines: [] };
	}

	/** Send the request on the best key and pass its reply back. */
	async function send(): Promise<Response> {
		// Given up while a refusal was judged, say: no further key is chosen, and no session opened.
		if (unwanted()) return givenUp();
		const keys = await readKeys(service);
		const key = await choose(service, keys, wanted(ask));
		if (!key) {
			if (ask.pinned) {
				const line = says.jobKey(name, ask.pinned.label, "not in the keys file");
				return failure({ lines: hubLines(ask, keys, [line]), stuck: true });
			}
			// A key may be other than invalid and still unproven, when its balance read gives no answer.
			const unchecked = listing && keys.some((other) => markOf(other)?.kind !== "invalid");
			const line = unchecked ? says.unlisted(name) : noUsable(ask, keys);
			return failure({ lines: hubLines(ask, keys, [line]), stuck: true });
		}
		ask.tried.add(key.id);
		ask.sent.push(key.key, JSON.stringify(key.key).slice(1, -1));
		// The longest first: a key may begin like another, as a half-saved file can leave it.
		ask.sent.sort((a, b) => b.length - a.length);
		// Each try is a new one to the service: this key has not been sent it yet.
		if (held) Object.assign(held, { owner: ownerOf(key), sent: false });
		try {
			return await exchange(keys, key);
		} catch (error) {
			if (req.signal.aborted || !(error instanceof LostReply)) throw error;
			if (cancelled()) return givenUp();
			const answer = await lost(ask, keys, key, error);
			return answer ? failure(answer) : attempt();
		}
	}

	async function exchange(keys: Key[], key: Key): Promise<Response> {
		const headers = carried(req.headers);
		headers.set(...credential(service, key.key));
		const upstream = app === undefined ? undefined : await fromService(sessionFor(service, app, key));
		if (cancelled()) return givenUp();
		let r: Response;
		/** No session could be opened: what the service answered stands for the reply to what was never sent. */
		const unsent = upstream !== undefined && "refused" in upstream;
		if (unsent) r = new Response(upstream.refused.text, upstream.refused);
		else {
			if (upstream?.sid) headers.set(SESSION, upstream.sid);
			else if (upstream) headers.delete(SESSION);
			if (held) held.sent = true;
			r = await fromService(fetch(plain ? `${service.api}${path}` : service.url, {
				method: req.method,
				headers,
				body,
				signal: req.signal,
				redirect: "manual",
				timeout: false,
			} as RequestInit));
		}
		const handed = r.headers.get(SESSION);
		// A number that quotes the key is not saved: the app gets it scrubbed, and no session is opened for it.
		if (!plain && msg.method === "initialize" && r.ok && handed && scrub(ask, handed) === handed) {
			ask.session = opened(service, ask.session, handshakeOf(req.headers, body!), key, handed);
		}
		const out = { status: r.status, headers: scrubbed(carried(r.headers)) };
		// The app knows one session, whichever key's answered.
		if (ask.session !== undefined && out.headers.has(SESSION)) out.headers.set(SESSION, ask.session);

		// A 404 means a lost session only when the request carried one.
		if (!unsent && r.status === 404 && !plain && headers.has(SESSION)) {
			const text = scrub(ask, await fromService(r.text()));
			// What the Hub never saw opened it cannot open: the app is told, and connects again.
			if (!upstream) return new Response(text || null, out);
			if ("sid" in upstream) lose(service, app!, key, upstream.sid);
			// The rest of a stream went with its session.
			if (!ask.resumes && !ask.reopened.has(key.id)) {
				ask.reopened.add(key.id);
				return exchange(keys, key);
			}
			ask.lostSession = true;
			return ask.listen ? noStream() : failure({ text: text || `${name} answered HTTP 404`, lines: [] });
		}

		if (!r.ok) {
			// A body cut off midway costs the text, never the status.
			const text = scrub(
				ask,
				await r.text().catch((error) => {
					if (req.signal.aborted) throw error;
					return errorText(ask, error);
				}),
			);
			const reply = { status: r.status, error: true, judged, blocks: [text], unsent };
			const ruling = await judge(ask, keys, key, reply);
			if (ruling === "again") return attempt();
			if (ask.listen) return noStream();
			const lines = hubLines(ask, keys, ruling.lines);
			// A 401 or 403 makes an app sign in, and a redirect would take the caller past the Hub.
			const asItIs = !unsent && !ask.resumes && r.status >= 400
				&& (plain || (r.status !== 401 && r.status !== 403));
			if (asItIs && !lines.length) return new Response(text || null, out);
			if (asItIs && plain) return plainReply(ruling.stuck ? 503 : r.status, text, lines, out.headers);
			return failure({ text: text || `${name} answered HTTP ${r.status}`, lines, stuck: ruling.stuck });
		}
		if (plain) return passed(keys, key, r, out);
		async function settle(raw: string): Promise<string | undefined> {
			const message = scrub(ask, raw);
			const answer = judged ? parsed(message) : undefined;
			if (!answers(ask, answer)) return message;
			const mended = mend(answer);
			const ruling = await judge(ask, keys, key, { ...outcome(answer), judged });
			if (ruling === "again") return undefined;
			const said = hubLines(ask, keys, ruling.lines);
			if (call) {
				const { blocks, structured } = outcome(answer);
				keepJobs(service, tool, key, blocks, structured);
				const ended = ruling.failed ? undefined : browserEnded(service, app ?? "", tool, key);
				if (ended) said.push(ended);
			}
			const lines = said.join("\n");
			if (!lines && !ruling.failed) return mended ? JSON.stringify(answer) : message;
			return JSON.stringify(withLines(answer, lines, ruling.failed));
		}
		if (isStream(r)) {
			const onLost = (error: unknown) => lost(ask, keys, key, error);
			const onCut = (error: unknown) => judgeCut(ask, keys, key, error);
			const of = { ...ownerOf(key), request: id, method: String(msg.method), tool };
			return new Response(streamOf(relayed(r.body!, of, settle, onLost, onCut)), out);
		}
		const whole = await fromService(r.text());
		// A request that has a number is owed an answer with that number.
		if (msg.method && id !== null && !answers(ask, parsed(whole))) {
			throw new LostReply(new Error("the reply did not answer the request"));
		}
		const reply = await settle(whole);
		return reply === undefined ? attempt() : new Response(reply || null, out);
	}

	/** A success on a plain route. A streamed one passes as it comes; only a whole body is judged. */
	async function passed(keys: Key[], key: Key, r: Response, out: { status: number; headers: Headers }) {
		if (isStream(r)) return new Response(streamOf(cleaned(r.body!, key)), out);
		const text = scrub(ask, await fromService(r.text()));
		const ruling = await judge(ask, keys, key, { error: false, judged, blocks: [text] });
		if (ruling === "again") return attempt();
		keepJobs(service, route, key, [text]);
		// The lines need an object to stand in; a key left unnamed here is named by a later reply.
		const lines = fields(text) ? hubLines(ask, keys, ruling.lines) : [];
		if (!lines.length) return new Response(text, out);
		return plainReply(ruling.stuck ? 503 : out.status, text, lines, out.headers);
	}

	async function* cleaned(source: ReadableStream<Uint8Array>, key: Key): AsyncGenerator<string> {
		for await (const event of events(source)) {
			const clean = scrub(ask, event);
			keepJobs(service, route, key, [dataOf(clean)]);
			yield clean;
		}
	}

	/** A streamed reply, event by event. In place of a message to be sent again comes what the repeat brings. */
	async function* relayed(
		source: ReadableStream<Uint8Array>,
		of: Parameters<ReturnType<typeof follow>["at"]>[1],
		settle: Settle,
		onLost: Lost,
		onCut: (error: unknown) => Promise<void>,
	): AsyncGenerator<string | Uint8Array> {
		/** An app resumes a stream whose events are numbered, and gets its answer there. */
		let resumable = !!ask.resumes;
		const canResume = (req.headers.get("mcp-protocol-version") ?? "") < NO_RESUMING;
		const followed = follow(service, req.headers, ask.resumes);
		try {
			for await (const event of received(source)) {
				const clean = scrub(ask, event);
				const finished = /\n\r?\n$/.test(clean);
				// An app keeps the number of a finished event only, and an empty one is no number.
				const numbered = finished ? clean.match(/^id:[ \t]*(.*?)\r?$/m) : null;
				if (numbered) {
					resumable = canResume && numbered[1] !== "";
					if (resumable && id !== null) followed.at(numbered[1]!, of);
					else followed.done();
				}
				const message = dataOf(clean);
				const sent = message ? parsed(message) : undefined;
				// The app's answer to a request from the service goes where the request came from.
				if (app !== undefined && sent?.method && sent.id !== undefined) {
					hold(service, app, sentBy(sent.id), { key: of.key, label: of.label });
				}
				const settled = message ? await settle(message) : message;
				if (settled === undefined) {
					followed.done();
					return yield* repeated();
				}
				const answering = answers(ask, settled === message ? sent : parsed(settled));
				ask.answered ||= answering;
				if (answering) followed.done();
				// An app drops an event that was never finished. So the answer is given its end, and a scrap before the
				// answer is left out, where it would run into what stands in for it.
				if (!finished && !ask.answered) continue;
				const passed = settled === message ? clean : withData(clean, settled);
				yield answering && !finished && settled === message ? `${passed}\n\n` : passed;
			}
			if (!ask.answered && !resumable && id !== null && !cancelled()) {
				throw new LostReply(new Error("the stream ended without an answer"));
			}
		} catch (error) {
			if (ask.answered) return; // the app has its answer: nothing it waits for is lost
			if (req.signal.aborted || id === null) throw error;
			// Nothing waits for a cancelled request; a fault of the Hub's own is still logged.
			if (cancelled()) return void (error instanceof LostReply || faultOf(error));
			// Left without an answer: the app fetches the rest of it, and the result it paid for.
			if (resumable && error instanceof LostReply) return void await onCut(error).catch(faultOf);
			const answer = error instanceof LostReply ? await onLost(error).catch(faultOf) : faultOf(error);
			if (!answer) return yield* repeated();
			yield eventOf(JSON.stringify(message(answer)));
		} finally {
			followed.end();
		}
	}

	/** The repeat's reply, put into a stream already under way. */
	async function* repeated(): AsyncGenerator<string | Uint8Array> {
		const r = await attempt();
		if (unwanted()) return;
		if (isStream(r)) return yield* chunksOf(r.body!);
		const text = await r.text();
		const wrapped = () => failureOf(id, call, `${name} answered HTTP ${r.status}: ${text}`, []);
		ask.answered = true;
		yield eventOf(answers(ask, parsed(text)) ? text : JSON.stringify(wrapped()));
	}

	async function attempt(): Promise<Response> {
		try {
			return await send();
		} catch (error) {
			if (req.signal.aborted) throw error;
			return failure(faultOf(error));
		}
	}

	/** An app that ends its session, when the Hub opened sessions for it. A keys file at fault is told by the request
	 *  itself. */
	const ends = async () =>
		req.method === "DELETE" && app !== undefined && close(service, app, await readKeys(service).catch(() => []));
	if (await ends()) return new Response(null, { status: 200 });
	if (unheard) return givenUp();
	return listing ? listed(ask, await attempt()) : attempt();
}

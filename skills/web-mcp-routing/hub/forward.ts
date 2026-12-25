// Carries one request of an app to a service and the service's reply back, and repeats it on the next key when the
// verdict allows. A request is a message to the hosted MCP server or, on a plain route, a request to the service's API.
import { browserEnded } from "./browser";
import { choose } from "./choose";
import { keepJobs } from "./jobs";
import { parsed } from "./json";
import { type Failure, hubLines, judge, judgeCut, lost, noUsable, wanted } from "./judge";
import { type Key, KeysFault, labelOf, ownerOf, readKeys } from "./keys";
import { listed } from "./listing";
import { log } from "./log";
import { markOf } from "./marks";
import { fields, withHub } from "./plain";
import { fromService, LostReply, relayed } from "./relay";
import { answers, type AppRequest, appRequest, errorText, scrub } from "./request";
import { answerIn, failureOf, mend, outcome, saidIn, withLines } from "./rpc";
import { says } from "./says";
import { cancel, close, handshakeOf, hold, lose, opened, SESSION, sessionFor } from "./sessions";
import { credential, type Service } from "./settings";
import { dataOf, eventOf, events, isStream, streamOf } from "./stream";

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

/** A stream to listen on that the service would not open: the protocol lets a server offer none, and an app that hears so
 *  asks no more. */
const noStream = () => new Response(null, { status: 405, headers: { allow: "POST, DELETE" } });

/** A reply on a plain route with the Hub's own status and body. */
function plainReply(status: number, text: string | undefined, lines: string[], from?: Headers): Response {
	const headers = new Headers(from);
	headers.set("content-type", "application/json");
	return new Response(withHub(text, lines), { status, headers });
}

/** A reply with the Hub's lines added. One nested too deep to be written out goes as the service gave it: what it holds
 *  is worth more than the lines. */
function added<T>(ask: AppRequest, write: () => T, own: T): T {
	try {
		return write();
	} catch (error) {
		log(`no line of the Hub's added to a reply: ${errorText(ask, error)}`);
		return own;
	}
}

/** A text of the Hub's, with what the service said in place of an answer. */
const told = (ask: AppRequest, text?: string, said?: string) => (said ? `${text}: ${scrub(ask, said)}` : text);

/** What fails outside `attempt` is answered and logged all the same. The answer names no request: its number may be what
 *  failed, as one nested too deep cannot be written back. */
export const forward = (service: Service, req: Request, path?: string): Promise<Response> =>
	carry(service, req, path).catch((error: Error) => {
		if (req.signal.aborted) throw error;
		const text = `${service.name}: ${error.message}`;
		log(`the Hub failed: ${text}`);
		return Response.json(failureOf(null, false, text, []), { status: path === undefined ? 200 : 502 });
	});

async function carry(service: Service, req: Request, path?: string): Promise<Response> {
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
				const line = says.jobKey(name, labelOf(keys, ask.pinned), "not in the keys file");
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
			return answer ? failure({ ...answer, text: told(ask, answer.text, error.said) }) : attempt();
		}
	}

	async function exchange(keys: Key[], key: Key): Promise<Response> {
		const headers = carried(req.headers);
		headers.set(...credential(service, key.key));
		// The keys file may have taken a second to read: a request given up since opens no session.
		if (unwanted()) return givenUp();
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
			return failure({ text: text || `${name} answered HTTP 404`, lines: [] });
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
			const said = unsent ? upstream.refused.said : undefined;
			return failure({
				text: told(ask, text || `${name} answered HTTP ${r.status}`, said),
				lines,
				stuck: ruling.stuck,
			});
		}
		if (plain) return passed(keys, key, r, out);
		async function settle(raw: string): Promise<string | undefined> {
			const message = scrub(ask, raw);
			const answer = judged || id !== null ? parsed(message) : undefined;
			if (!answers(ask, answer)) return message;
			const mended = mend(answer);
			// What is not judged is passed on all the same, whole.
			if (!judged) return mended ? JSON.stringify(answer) : message;
			const ruling = await judge(ask, keys, key, { ...outcome(answer), judged });
			if (ruling === "again") return undefined;
			const said = hubLines(ask, keys, ruling.lines);
			if (call) {
				const { blocks, structured } = outcome(answer);
				keepJobs(service, tool, key, blocks, structured);
				const worked = !ruling.failed && !ruling.refused;
				const ended = worked ? browserEnded(service, app ?? "", tool, keys, key) : undefined;
				if (ended) said.push(ended);
			}
			const lines = said.join("\n");
			if (!lines && !ruling.failed) return mended ? JSON.stringify(answer) : message;
			return added(ask, () => JSON.stringify(withLines(answer, lines, ruling.failed)), message);
		}
		if (isStream(r)) {
			const onLost = (error: unknown) => lost(ask, keys, key, error);
			const onCut = (error: unknown) => judgeCut(ask, keys, key, error);
			const of = { ...ownerOf(key), request: id, method: String(msg.method), tool };
			const stream = { ask, app, of, settle, onLost, onCut, cancelled, unwanted, faultOf, attempt };
			return new Response(streamOf(relayed(r.body!, stream)), out);
		}
		let whole = await fromService(r.text());
		// A request that has a number is owed an answer with that number.
		if (msg.method && id !== null && !answers(ask, parsed(whole))) {
			const sent = parsed(whole);
			const found = answerIn(sent, id);
			// An error that names another request answers nothing either: the app would wait on for its answer.
			if (!found) throw new LostReply(new Error("the reply did not answer the request"), saidIn(sent));
			whole = JSON.stringify(found);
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
		const status = ruling.stuck ? 503 : out.status;
		return added(ask, () => plainReply(status, text, lines, out.headers), new Response(text, out));
	}

	async function* cleaned(source: ReadableStream<Uint8Array>, key: Key): AsyncGenerator<string> {
		for await (const event of events(source)) {
			const clean = scrub(ask, event);
			keepJobs(service, route, key, [dataOf(clean)]);
			yield clean;
		}
	}

	async function attempt(): Promise<Response> {
		try {
			return await send();
		} catch (error) {
			if (req.signal.aborted) throw error;
			return failure(faultOf(error));
		}
	}

	/** An app that ends its session, when the Hub opened sessions for it. With the keys file at fault none of them can be
	 *  ended at the service: that is logged, and the service drops them in its own time. */
	async function ends() {
		if (req.method !== "DELETE" || app === undefined) return false;
		let fault: Error | undefined;
		const keys = await readKeys(service).catch((error: Error) => {
			fault = error;
			return [];
		});
		const held = close(service, app, keys);
		if (held && fault) log(`${name}: session not ended at the service: ${fault.message}`);
		return held;
	}
	if (await ends()) return new Response(null, { status: 200 });
	if (unheard) return givenUp();
	return listing ? listed(ask, await attempt()) : attempt();
}

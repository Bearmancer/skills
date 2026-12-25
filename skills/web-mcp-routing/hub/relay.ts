// Passes a streamed reply of the hosted MCP server back to the app, event by event: each message is judged as it comes,
// and the stream is followed, so that its rest can be fetched. A reply the service fails to give, whole or streamed, is
// told apart here from a fault of the Hub's own.
import { parsed } from "./json";
import type { Failure } from "./judge";
import { answers, type AppRequest, scrub } from "./request";
import { failureOf, heldBack, mend, withAnswer } from "./rpc";
import { hold, sentBy } from "./sessions";
import { chunksOf, dataOf, eventOf, events, isStream, withData } from "./stream";
import { follow } from "./streams";

/** The first revision of the protocol whose streams cannot be resumed. */
const NO_RESUMING = "2026-07-28";

/** One message of a reply as it goes back; nothing when the request is to be sent again instead. */
export type Settle = (message: string) => Promise<string | undefined>;
/** The Hub's answer to a request that lost its reply; nothing when the request is to be sent again instead. */
type Lost = (error: unknown) => Promise<Failure | undefined>;

/** What the relay needs of the request whose reply it passes on. */
type Stream = {
	ask: AppRequest;
	/** The app's session, as the app sent it. */
	app: string | undefined;
	/** The request the stream answers, and the key it began on. */
	of: Parameters<ReturnType<typeof follow>["at"]>[1];
	settle: Settle;
	onLost: Lost;
	onCut: (error: unknown) => Promise<void>;
	cancelled: () => boolean;
	/** Cancelled, or the app's connection dropped. */
	unwanted: () => boolean;
	faultOf: (error: unknown) => Failure;
	/** Send the request again. */
	attempt: () => Promise<Response>;
};

/** A reply the service did not give, or gave only half of. Any other error is the Hub's own, and no key's fault. */
export class LostReply extends Error {
	/** `said`: what the service sent in place of an answer. The app is told it, and no key is judged by it. */
	constructor(cause: unknown, readonly said?: string) {
		super((cause as Error).message);
	}
}
/** A request to the service, or a read of its reply. */
export const fromService = <T>(work: Promise<T>) => work.catch((error) => Promise.reject(new LostReply(error)));
/** A stream of the service's, event by event. */
async function* received(source: ReadableStream<Uint8Array>): AsyncGenerator<string> {
	try {
		yield* events(source);
	} catch (error) {
		throw new LostReply(error);
	}
}

/** A streamed reply, event by event. In place of a message to be sent again comes what the repeat brings. */
export async function* relayed(
	source: ReadableStream<Uint8Array>,
	stream: Stream,
): AsyncGenerator<string | Uint8Array> {
	const { ask, app, of, settle, onLost, onCut, cancelled, unwanted, faultOf } = stream;
	const { service, req, id, call } = ask;
	/** An app resumes a stream whose events are numbered, and gets its answer there. */
	let resumable = !!ask.resumes;
	const canResume = (req.headers.get("mcp-protocol-version") ?? "") < NO_RESUMING;
	const followed = follow(service, req.headers, ask.resumes);
	const onHeld = (error: string) => heldBack(service.name, scrub(ask, error));
	// A stream to listen on answers no request: it passes as it is.
	const incoming = ask.msg.method && id !== null
		? withAnswer(received(source), id, onHeld, () => resumable)
		: received(source);
	try {
		for await (const event of incoming) {
			const clean = scrub(ask, event);
			const finished = /\n\r?\n$/.test(clean);
			// An app keeps the number of a finished event only, and an empty one is no number.
			const numbered = finished ? clean.match(/^id:[ \t]*(.*?)\r?$/m) : null;
			if (numbered) resumable = canResume && numbered[1] !== "";
			const message = dataOf(clean);
			const sent = message ? parsed(message) : undefined;
			// The app's answer to a request from the service goes where the request came from.
			if (app !== undefined && sent?.method && sent.id !== undefined) {
				hold(service, app, sentBy(sent.id), { key: of.key, label: of.label });
			}
			const settled = message ? await settle(message) : message;
			if (settled === undefined) {
				// The repeat takes this stream's place. An app that has gone has seen none of it, and may yet resume this one.
				if (!unwanted()) followed.done();
				return yield* repeated(stream);
			}
			const answering = answers(ask, settled === message ? sent : parsed(settled));
			ask.answered ||= answering;
			// An app drops an event that was never finished. So the answer is given its end, and a scrap before the
			// answer is left out, where it would run into what stands in for it.
			if (!finished && !ask.answered) continue;
			// Noted just before the event is handed over, so that the number is known when the app has it. What is numbered
			// after the answer has nothing left to be fetched.
			if (numbered && resumable && id !== null && (answering || !ask.answered)) followed.at(numbered[1]!, of);
			const passed = settled === message ? clean : withData(clean, settled);
			yield answering && !finished && settled === message ? `${passed}\n\n` : passed;
			// Reached only once the event has been taken: until then the app may still ask by an earlier number.
			if (answering || (numbered && !resumable)) followed.done();
		}
		if (!ask.answered && !resumable && id !== null) {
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
		if (!answer) return yield* repeated(stream);
		yield eventOf(JSON.stringify(failureOf(id, call, answer.text, answer.lines)));
	} finally {
		followed.end();
	}
}

/** The repeat's reply, put into a stream already under way. */
async function* repeated({ ask, unwanted, attempt, faultOf }: Stream): AsyncGenerator<string | Uint8Array> {
	const { id, call } = ask;
	const r = await attempt();
	// Closed at the service too. Not waited for: it ends only once the service's next chunk has come.
	if (unwanted()) return void r.body?.cancel().catch(faultOf);
	if (isStream(r)) return yield* chunksOf(r.body!);
	const text = await r.text();
	const wrapped = () => failureOf(id, call, `${ask.service.name} answered HTTP ${r.status}: ${text}`, []);
	const sent = parsed(text);
	ask.answered = true;
	// A reply over HTTP has not been through `mend`.
	const own = () => (mend(sent) ? JSON.stringify(sent) : text);
	yield eventOf(answers(ask, sent) ? own() : JSON.stringify(wrapped()));
}

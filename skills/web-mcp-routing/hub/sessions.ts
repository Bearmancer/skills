// The sessions an app holds with a service. The app knows one; each key has its own, which the Hub opens with the app's
// handshake once the calls have moved to that key, or anew once the service has lost it.
import { parsed } from "./json";
import { fingerprintIn, type Key, type Owner } from "./keys";
import { log } from "./log";
import { records } from "./records";
import { answerIn, answersId, heldBack, saidIn, withAnswer } from "./rpc";
import { credential, type Service } from "./settings";
import { dataOf, events, isStream } from "./stream";
import { turnsAway } from "./verdict";

export const SESSION = "mcp-session-id";

type Handshake = { headers: Record<string, string>; body: string };
/** `upstream` holds each key's session number, by the key's name. */
type Session = { handshake: Handshake; upstream: Record<string, string> };

const sessions = records<Session>("sessions.json", "sessions");
const idOf = ({ name }: Service, app: string) => `${name} ${app}`;

/** The headers that say how to talk to an app. None of them holds anything of the app's own. */
const KEPT = /^(accept|content-type|user-agent|mcp-(?!session-id$).*)$/;

export const handshakeOf = (headers: Headers, body: string): Handshake => ({
	headers: Object.fromEntries([...headers].filter(([name]) => KEPT.test(name))),
	body,
});

/** The service has opened a session with a key for an app's handshake. Returns the number the app knows it by: `app`,
 *  when it already has one, else this one. */
export function opened(service: Service, app: string | undefined, handshake: Handshake, key: Key, sid: string): string {
	const known = app ?? sid;
	const before = app === undefined ? undefined : sessions.get(idOf(service, app));
	sessions.set([idOf(service, known)], { handshake, upstream: { ...before?.upstream, [key.id]: sid } });
	return known;
}

/** A service's answer in place of a session. `said`: an error it sent that answers nothing, told and not judged. */
type Refused = { status: number; headers: [string, string][]; text: string; said?: string };
/** A key's session number, empty where the service gives none. */
export type Upstream = { sid: string } | { refused: Refused };

/** The message of a reply that answers the request with this number; else the first error that names another. */
async function answerTo(r: Response, id: unknown, onHeld: (error: string) => void): Promise<any> {
	if (!isStream(r)) {
		const message = parsed(await r.text());
		return answerIn(message, id) ?? (message?.error ? message : undefined);
	}
	let other: unknown;
	for await (const event of withAnswer(events(r.body!), id, onHeld)) {
		const message = parsed(dataOf(event));
		if (answersId(message, id)) return message;
		if (message?.error) other ??= message;
	}
	return other;
}

/** Open a session with a key, as the app opened its own. */
async function open(service: Service, handshake: Handshake, key: Key): Promise<Upstream> {
	const { headers, body } = handshake;
	const [header, value] = credential(service, key.key);
	const send = (sent: string, extra: Record<string, string> = {}) =>
		fetch(service.url, {
			method: "POST",
			headers: { ...headers, ...extra, [header]: value },
			body: sent,
			redirect: "manual",
			signal: AbortSignal.timeout(60_000),
		});
	const r = await send(body);
	const sid = r.headers.get(SESSION) ?? "";
	let used = false;
	try {
		if (!r.ok) return { refused: { status: r.status, headers: [...r.headers], text: await r.text() } };
		// The error is JSON, so a key in it stands as JSON writes it.
		const quoted = JSON.stringify(key.key).slice(1, -1);
		const onHeld = (error: string) => heldBack(service.name, error.replaceAll(quoted, "[key]"));
		const number = parsed(body)?.id;
		const reply = await answerTo(r, number, onHeld);
		if (!reply?.result) {
			const answered = answersId(reply, number);
			const text = answered ? JSON.stringify(reply.error) : "the service did not open a session";
			return { refused: { status: 502, headers: [], text, said: answered ? undefined : saidIn(reply) } };
		}
		// It would be saved, and no file of the Hub's holds a key.
		if (sid.includes(key.key)) {
			return { refused: { status: 502, headers: [], text: "the session number holds the key" } };
		}
		const version = reply.result.protocolVersion;
		const ready = await send(JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }), {
			...(sid && { [SESSION]: sid }),
			...(typeof version === "string" && { "mcp-protocol-version": version }),
		});
		if (ready.ok) await ready.body?.cancel();
		else {
			const text = await ready.text().catch(() => "");
			// Any other error status is ignored: the session may work all the same.
			if (ready.status === 404 || turnsAway(service, ready.status, text)) {
				return { refused: { status: ready.status, headers: [...ready.headers], text } };
			}
		}
		used = true;
		return { sid };
	} finally {
		// Whatever kept it from use, a time limit included, a session the service has numbered is over.
		if (!used) end(service, handshake, key, sid);
	}
}

/** The sessions being opened, so that calls that move together open one. */
const opening = new Map<string, Promise<Upstream>>();

/** The key's session that stands for the app's, opened now if it has none. Nothing when the Hub never saw the app's
 *  handshake, or no longer remembers it. */
export async function sessionFor(service: Service, app: string, key: Key): Promise<Upstream | undefined> {
	const id = idOf(service, app);
	const session = sessions.get(id);
	if (!session) return undefined;
	const sid = session.upstream[key.id];
	if (sid !== undefined) return { sid };
	const slot = `${id} ${key.id}`;
	let pending = opening.get(slot);
	if (!pending) {
		/** A session that could not be opened, for whatever reason: the request it was for was never sent. */
		const none = (error: Error): Upstream => {
			const text = `${service.name}: no session opened: ${error.message}`;
			return { refused: { status: 502, headers: [], text } };
		};
		pending = open(service, session.handshake, key).catch(none).then((found) => {
			if (!("sid" in found)) return found;
			// The app may have ended its session while this one was being opened: it is ended too.
			if (sessions.get(id)) opened(service, app, session.handshake, key, found.sid);
			else end(service, session.handshake, key, found.sid);
			return found;
		}).finally(() => opening.delete(slot));
		opening.set(slot, pending);
	}
	return pending;
}

/** The service no longer knows this session of a key's. */
export function lose(service: Service, app: string, key: Key, sid: string) {
	const id = idOf(service, app);
	const session = sessions.get(id);
	if (session?.upstream[key.id] !== sid) return;
	const { [key.id]: _, ...upstream } = session.upstream;
	sessions.set([id], { handshake: session.handshake, upstream });
}

/** Tell the service that a key's session is over, and do not wait for it. */
function end(service: Service, { headers }: Handshake, key: Key, sid: string) {
	if (!sid) return;
	const [header, value] = credential(service, key.key);
	void fetch(service.url, {
		method: "DELETE",
		headers: { ...headers, [SESSION]: sid, [header]: value },
		redirect: "manual",
		signal: AbortSignal.timeout(10_000),
	}).then((r) => r.body?.cancel()).catch((error) =>
		log(`${service.name} key ${key.label}: session not ended: ${error.name}`)
	);
}

/** The app ends its session: every one the Hub holds for it is ended with its key. False when it holds none. */
export function close(service: Service, app: string, keys: Key[]): boolean {
	const id = idOf(service, app);
	const session = sessions.get(id);
	if (!session) return false;
	sessions.delete(id);
	for (const [holder, sid] of Object.entries(session.upstream)) {
		const key = keys.find((found) => found.id === holder);
		if (key) end(service, session.handshake, key, sid);
		// With no keys at all the file is at fault, which the caller logs.
		else if (sid && keys.length) {
			const gone = `key ${fingerprintIn(holder)} is not in the keys file`;
			log(`${service.name}: session not ended at the service: ${gone}`);
		}
	}
	return true;
}

/** A request on its way in a session: the key that holds it, once one does, whether it has been sent, and whether the
 *  app has given it up. */
export type Held = { owner?: Owner; sent?: boolean; cancelled?: boolean };

/** The requests of the apps and of the services, the latest thousand: what is said of one later goes to its key. */
const holders = new Map<string, Held>();
const requestOf = (service: Service, app: string, request: unknown) =>
	`${idOf(service, app)} ${JSON.stringify(request)}`;

/** A request of the service's own, which may have the same number as one of the app's. */
export const sentBy = (request: unknown) => ["service", request];

export function hold(service: Service, app: string, request: unknown, owner?: Owner): Held {
	const id = requestOf(service, app, request);
	const held: Held = { owner };
	// Deleted first, so that a number used again counts as new.
	holders.delete(id);
	holders.set(id, held);
	if (holders.size > 1000) holders.delete(holders.keys().next().value!);
	return held;
}

export const holderOf = (service: Service, app: string, request: unknown) =>
	holders.get(requestOf(service, app, request))?.owner;

/** The app has given its request up. True when it was never sent, so that the service need not hear of it. */
export function cancel(service: Service, app: string, request: unknown): boolean {
	const held = holders.get(requestOf(service, app, request));
	if (!held) return false;
	held.cancelled = true;
	return !held.sent;
}

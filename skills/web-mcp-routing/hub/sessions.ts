// The sessions an app holds with a service. The app knows one; each key has its own, which the Hub opens with the app's
// handshake once the calls have moved to that key, or anew once the service has lost it.
import type { Owner } from "./jobs";
import { parsed } from "./json";
import type { Key } from "./keys";
import { log } from "./log";
import { records } from "./records";
import { credential, type Service } from "./settings";
import { dataOf, events, isStream } from "./stream";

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
	sessions.set(idOf(service, known), { handshake, upstream: { ...before?.upstream, [key.id]: sid } });
	return known;
}

/** A service's answer in place of a session. */
type Refused = { status: number; headers: [string, string][]; text: string };
/** A key's session number, empty where the service gives none. */
export type Upstream = { sid: string } | { refused: Refused };

/** The message of a reply that answers the request with this number. */
async function answerTo(r: Response, id: unknown): Promise<any> {
	const answers = (message: any) => message?.id === id && (message.result || message.error);
	if (!isStream(r)) {
		const message = parsed(await r.text());
		return answers(message) ? message : undefined;
	}
	for await (const event of events(r.body!)) {
		const message = parsed(dataOf(event));
		if (answers(message)) return message;
	}
	return undefined;
}

/** Open a session with a key, as the app opened its own. */
async function open(service: Service, { headers, body }: Handshake, key: Key): Promise<Upstream> {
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
	if (!r.ok) return { refused: { status: r.status, headers: [...r.headers], text: await r.text() } };
	const reply = await answerTo(r, parsed(body)?.id);
	if (!reply?.result) {
		const text = reply ? JSON.stringify(reply.error) : "the service did not open a session";
		return { refused: { status: 502, headers: [], text } };
	}
	const sid = r.headers.get(SESSION) ?? "";
	const version = reply.result.protocolVersion;
	const ready = await send(JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }), {
		...(sid && { [SESSION]: sid }),
		...(typeof version === "string" && { "mcp-protocol-version": version }),
	});
	await ready.body?.cancel();
	return { sid };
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
			if ("sid" in found) opened(service, app, session.handshake, key, found.sid);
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
	sessions.set(id, { handshake: session.handshake, upstream });
}

/** The app ends its session: every one the Hub holds for it is ended with its key. False when it holds none. */
export function close(service: Service, app: string, keys: Key[]): boolean {
	const id = idOf(service, app);
	const session = sessions.get(id);
	if (!session) return false;
	sessions.delete(id);
	for (const key of keys) {
		const sid = session.upstream[key.id];
		if (!sid) continue;
		const [header, value] = credential(service, key.key);
		const headers = { ...session.handshake.headers, [SESSION]: sid, [header]: value };
		void fetch(service.url, { method: "DELETE", headers, redirect: "manual", signal: AbortSignal.timeout(10_000) })
			.then((r) => r.body?.cancel())
			.catch((error) => log(`${service.name} key ${key.label}: session not ended: ${error.name}`));
	}
	return true;
}

/** The key that holds each request on its way in a session, from the app or from the service, the latest thousand of
 *  them: what is said of a request later goes to that key. */
const holders = new Map<string, Owner & { cancelled?: boolean }>();
const requestOf = (service: Service, app: string, request: unknown) => `${idOf(service, app)} ${JSON.stringify(request)}`;

/** A request of the service's own, which may have the same number as one of the app's. */
export const sentBy = (request: unknown) => ["service", request];

export function hold(service: Service, app: string, request: unknown, owner: Owner) {
	holders.set(requestOf(service, app, request), { ...owner });
	if (holders.size > 1000) holders.delete(holders.keys().next().value!);
}

export const holderOf = (service: Service, app: string, request: unknown) => holders.get(requestOf(service, app, request));

/** The app has given its request up. */
export function cancel(service: Service, app: string, request: unknown) {
	const holder = holderOf(service, app, request);
	if (holder) holder.cancelled = true;
}

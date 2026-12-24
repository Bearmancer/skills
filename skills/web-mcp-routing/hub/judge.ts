// What follows from a reply: the key it blames is marked or left, and the request is sent again or passed back with the
// Hub's lines.
import { readBalance } from "./balance";
import { choose, leave, pick, usable, use, watch } from "./choose";
import { type Key, KeysFault, readKeys } from "./keys";
import { log } from "./log";
import { mark, markOf, takeUntold } from "./marks";
import { type AppRequest, errorText } from "./request";
import { says } from "./says";
import { decide, type Reply } from "./verdict";

/** What follows from a reply: send the request again, or pass it back with the Hub's lines. `stuck`: no key is usable. */
export type Ruling = "again" | { failed: boolean; stuck?: boolean; lines: string[] };
/** What the Hub answers when it has no reply to pass on. `stuck`: no key is usable, or the keys file is at fault. */
export type Failure = { text?: string; lines: string[]; stuck?: boolean };

export const wanted = (ask: AppRequest) => ({
	listing: ask.listing,
	call: ask.call,
	tried: ask.tried,
	move: !ask.dozing,
});

export const noUsable = ({ service }: AppRequest, keys: Key[]) =>
	says.noUsableKey(
		service.name,
		keys.flatMap((key) => {
			const found = markOf(key);
			return found ? [{ label: key.label, ...found }] : [];
		}),
	);

/** The Hub's lines for this reply. A tool reply also names every invalid key, also when the repeat worked. */
export function hubLines(ask: AppRequest, keys: Key[], lines: string[]): string[] {
	if (!ask.call) return lines;
	const named = new Set([...ask.invalid, ...takeUntold(keys)]);
	return [...[...named].map((label) => says.invalid(ask.service.name, label)), ...lines];
}

/** Judge a reply and mark the key it blames. */
export async function judge(ask: AppRequest, keys: Key[], key: Key, reply: Reply): Promise<Ruling> {
	const { service, call } = ask;
	const { name } = service;
	const verdict = await decide(service, reply, () => readBalance(service, key));
	if (ask.dozing && (!verdict || verdict.kind === "not the key")) use(service, key);
	if (!verdict || verdict.kind === "not the key") {
		const unread = (error: Error) => log(`${name}: balance not read after a call: ${error.message}`);
		if (call) void watch(service, key).catch(unread);
		return { failed: false, lines: [] };
	}
	if (verdict.kind === "asleep") ask.dozing = true;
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
	if (verdict.kind === "invalid") ask.invalid.add(key.label);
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
	if (await choose(service, current, wanted(ask))) return "again";
	// Every key asleep is the service's own error. One that is marked was not asleep.
	if (verdict.kind === "asleep" && !current.some(markOf)) return { failed: true, lines: [] };
	// A key the service rejects has refused the call, however the reply words it.
	const stuck = !usable(service, current).length || (call && (refused || verdict.kind === "invalid"));
	return { failed: true, stuck, lines: stuck ? [noUsable(ask, current)] : [] };
}

/** A service that gave no reply, or half of one, failed the request like any other error. */
export async function lost(ask: AppRequest, keys: Key[], key: Key, error: unknown): Promise<Failure | undefined> {
	if (error instanceof KeysFault) throw error;
	const text = errorText(ask, error);
	ask.dozing = false; // no reply is no answer: the key that was to prove itself has not
	const ruling = await judge(ask, keys, key, { error: true, judged: ask.judged, blocks: [text] });
	if (ruling === "again") return undefined;
	return { text, lines: hubLines(ask, keys, ruling.lines), stuck: ruling.stuck };
}

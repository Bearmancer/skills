// What follows from a reply: the key it blames is marked or left, and the request is sent again or passed back with the
// Hub's lines.
import { readBalance } from "./balance";
import { browserEnded } from "./browser";
import { choose, leave, pick, takeOver, trust, usable, watch } from "./choose";
import { type Key, KeysFault, ownerOf, readKeys } from "./keys";
import { log } from "./log";
import { mark, markOf, takeUntold } from "./marks";
import { type AppRequest, errorText } from "./request";
import { says } from "./says";
import { decide, type Reply, type Verdict } from "./verdict";

/** What follows from a reply: send the request again, or pass it back with the Hub's lines. `stuck`: no key is usable.
 *  `refused`: the service turned the request away before doing any work. */
export type Ruling = "again" | { failed: boolean; stuck?: boolean; refused?: boolean; lines: string[] };
/** What the Hub answers when it has no reply to pass on. `stuck`: no key is usable, or the keys file is at fault. */
export type Failure = { text?: string; lines: string[]; stuck?: boolean };

export const wanted = (ask: AppRequest) => ({
	pinned: ask.pinned?.key,
	listing: ask.listing,
	call: ask.call,
	tried: ask.tried,
	move: !ask.asleep.size,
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

/** Judge a reply and mark the key it blames. `answered` is false for a request whose reply was lost: the key has then
 *  proven nothing. A browser tool that failed may have run on the key all the same, so that is noted. */
export async function judge(ask: AppRequest, keys: Key[], key: Key, reply: Reply, answered = true): Promise<Ruling> {
	const verdict = await decide(ask.service, reply, () => readBalance(ask.service, key));
	const ruling = await weigh(ask, keys, key, reply, verdict, answered);
	if (ruling === "again") return ruling;
	const refused = verdict?.refused;
	// A request no key would take and one refused, as one never sent is, did no work.
	if (!ruling.stuck && reply.error && !refused && ask.call) {
		browserEnded(ask.service, ask.session ?? "", String(ask.msg.params?.name ?? ""), keys, key, true);
	}
	return { ...ruling, refused };
}

async function weigh(
	ask: AppRequest,
	keys: Key[],
	key: Key,
	reply: Reply,
	verdict: Verdict | undefined,
	answered: boolean,
): Promise<Ruling> {
	const { service, call } = ask;
	const { name } = service;
	if (!verdict || verdict.kind === "not the key") {
		if (answered && ask.asleep.size) takeOver(service, key, ask.asleep);
		if (!reply.error) trust(key);
		const unread = (error: Error) => log(`${name}: balance not read after a call: ${error.message}`);
		if (call) void watch(service, key).catch(unread);
		return { failed: false, lines: [] };
	}
	if (verdict.kind === "asleep") ask.asleep.add(key.id);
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
	/** For a request that belongs to one key and was not refused: that it may have run, said beside whose it is. */
	const ran: string[] = [];
	if (verdict.kind === "invalid") ask.invalid.add(key.label);
	else if (verdict.kind === "in doubt") {
		// Not repeated, unless the request costs nothing: move for the next one.
		const next = await leave(service, current, key, ask.asleep);
		const line = says.inDoubt(name, key.label, verdict.doubt, next);
		if (call && !ask.pinned) return { failed: true, lines: [line, ...stopped] };
		if (call && !refused) ran.push(line);
	} else if (verdict.kind !== "asleep" && call && !refused) {
		// The call may have done work, so it is not repeated: move for the next one.
		const next = await pick(service, current, new Set(ask.asleep));
		const moved = next && next.id !== key.id ? next.label : undefined;
		const line = says.mayHaveRun(name, key.label, verdict.kind, moved);
		if (!ask.pinned) return { failed: true, lines: [line, ...stopped] };
		ran.push(line);
	}
	// A request that belongs to one key is never sent on another.
	if (ask.pinned) return { failed: true, lines: [says.jobKey(name, key.label, verdict.kind), ...ran, ...stopped] };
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
	const ruling = await judge(ask, keys, key, { error: true, judged: ask.judged, blocks: [text] }, false);
	if (ruling === "again") return undefined;
	return { text, lines: hubLines(ask, keys, ruling.lines), stuck: ruling.stuck };
}

/** A cut stream that the app can resume: the key is judged, nothing is said in place of the answer, and the call is not
 *  sent again, since the rest of its answer is still to be had from that key. */
export async function judgeCut(ask: AppRequest, keys: Key[], key: Key, error: unknown): Promise<void> {
	ask.pinned ??= ownerOf(key);
	await judge(ask, keys, key, { error: true, judged: ask.judged, blocks: [errorText(ask, error)] }, false);
}

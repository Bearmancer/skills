// Which key a request goes on: the one place that orders, moves and leaves keys.
import { accepted, readBalance } from "./balance";
import { type Key, readAgain, readKeys } from "./keys";
import { log } from "./log";
import { correct, mark, markOf, unmark } from "./marks";
import { config, type Service } from "./settings";
import { save, state } from "./state";
import { standing } from "./verdict";

/** Whether a key was left in doubt, not long enough ago to be trusted again. */
const doubted = (key: Key) => (state.doubted?.[key.id] ?? 0) > Date.now();

/** A key that has answered is in doubt no longer. */
export function trust(key: Key) {
	if (state.doubted?.[key.id] === undefined) return;
	delete state.doubted[key.id];
	save();
}

/** The keys a call may use, best first: those without a mark from the key in use onwards, then the nearly empty, the
 *  fullest first; and behind them all, in the same order, the keys in doubt. */
export function usable({ name }: Service, keys: Key[]): Key[] {
	const from = Math.max(0, keys.findIndex((key) => key.id === state.inUse[name]));
	const unmarked = [...keys.slice(from), ...keys.slice(0, from)].filter((key) => !markOf(key));
	const low = keys.filter((key) => markOf(key)?.kind === "nearly empty");
	const order = [...unmarked, ...low.sort((a, b) => markOf(b)!.left! - markOf(a)!.left!)];
	// The sort keeps the order of the rest.
	return order.sort((a, b) => Number(doubted(a)) - Number(doubted(b)));
}

/** A mark whose time is up is checked against the balance: cleared, set again, or kept a while longer. A service that
 *  marks by refusal alone ends it by the clock, and the next call decides. */
async function endDue(service: Service, key: Key) {
	const due = () => {
		const held = markOf(key);
		return held && held.until <= Date.now() ? held : undefined;
	};
	if (!due()) return;
	if (service.byRefusal) return unmark(service, key);
	const found = standing(await readBalance(service, key));
	const ended = due();
	if (!ended || correct(service, key, found)) return; // another call may have settled it
	ended.until = Date.now() + config.graceMs;
	save();
}

/** The last such check of each service: calls that arrive while it runs wait for it. */
const revivals = new Map<string, { at: number; done: Promise<unknown> }>();

/** Every key of a service invalid at once, where it has two or more, is taken for a fault at the service: check again,
 *  now and then. Without a balance to read, the call itself is the check. */
async function revive(service: Service, keys: Key[]) {
	if (keys.length < 2) return;
	let last = revivals.get(service.name);
	const due = !last || Date.now() - last.at >= config.recheckMs;
	if (due && keys.every((key) => markOf(key)?.kind === "invalid")) {
		const done = Promise.all(keys.map(async (key) => {
			if (!service.balance.length || accepted(await readBalance(service, key, true))) unmark(service, key);
		}));
		revivals.set(service.name, last = { at: Date.now(), done });
	}
	await last?.done;
}

/** When each key's balance was last read after a call. */
const watched = new Map<string, number>();

/** For a service that runs into debt instead of refusing: read the balance beside the work, not after a failure. */
export async function watch(service: Service, key: Key) {
	if (service.watchMs === undefined || Date.now() - (watched.get(key.id) ?? -Infinity) < service.watchMs) return;
	watched.set(key.id, Date.now());
	const found = standing(await readBalance(service, key, true));
	if (found.kind === "hidden") await leave(service, await readKeys(service), key);
	else correct(service, key, found);
}

const endDueMarks = (service: Service, keys: Key[]) => Promise.all(keys.map((key) => endDue(service, key)));

/** Before a key is chosen: end the marks that are due and, for a request that has sent no key yet, check a service whose
 *  keys are all invalid. */
async function refresh(service: Service, keys: Key[], tried: Set<string>) {
	await endDueMarks(service, keys);
	if (!tried.size) await revive(service, keys);
}

/** Make this the key in use. */
export function use({ name }: Service, key: Key) {
	if (state.inUse[name] === key.id) return;
	state.inUse[name] = key.id;
	save();
	log(`${name} now on key ${key.label}`);
}

/** The best key not yet tried. It becomes the key in use, which changes only by being left, unless `move` is off. */
export async function pick(service: Service, keys: Key[], tried: Set<string>, move = true): Promise<Key | undefined> {
	await refresh(service, keys, tried);
	const key = usable(service, keys).find((key) => !tried.has(key.id));
	if (key && move) use(service, key);
	return key;
}

/** A key to list tools with: one whose balance read has just been accepted, since some services answer an invalid key
 *  with a short list. Without a balance to read, any key not marked invalid. Listing moves no work. */
export async function pickForListing(service: Service, keys: Key[], tried: Set<string>): Promise<Key | undefined> {
	await refresh(service, keys, tried);
	const spent = keys.filter((key) => markOf(key)?.kind === "exhausted");
	const [first, ...rest] = [...usable(service, keys), ...spent].filter((key) => !tried.has(key.id));
	if (!service.balance.length) return first;
	const proven = async (key: Key) => {
		const reads = await readBalance(service, key);
		if (standing(reads).kind === "invalid") mark(service, key, { kind: "invalid" });
		return accepted(reads) ? key : undefined;
	};
	// One read usually does. Without it the others are read together, so that a slow balance host cannot hold a listing.
	return (first && await proven(first)) ?? (await Promise.all(rest.map(proven))).find((key) => key);
}

/** After asleep keys, the key that answers becomes the key in use, unless the calls have moved on since. */
export function takeOver(service: Service, key: Key, asleep: Set<string>) {
	const current = state.inUse[service.name];
	if (current === undefined || asleep.has(current)) use(service, key);
}

/** Leave a key in doubt: the next calls use the next one that is neither marked nor in doubt, else a nearly empty one,
 *  else another in doubt, and calls that failed together move once. `asleep` are the keys the request found asleep, one
 *  of which may still be the key in use. Returns the label of the key the calls use, when it is another. */
export async function leave(
	service: Service,
	keys: Key[],
	key: Key,
	asleep: Set<string> = new Set(),
): Promise<string | undefined> {
	// A mark that has run out is ended first: its key may be the one to move to.
	await endDueMarks(service, keys);
	(state.doubted ??= {})[key.id] = Date.now() + config.graceMs;
	save();
	const { name } = service;
	const at = keys.findIndex((other) => other.id === key.id);
	const passed = (other: Key) => other.id === key.id || asleep.has(other.id);
	const after = [...keys.slice(at + 1), ...keys.slice(0, at + 1)].filter((other) => !passed(other));
	const low = usable(service, keys).filter((other) => !passed(other) && markOf(other));
	const next = after.find((other) => !markOf(other) && !doubted(other))
		?? low.find((other) => !doubted(other))
		?? after.find((other) => !markOf(other))
		?? low[0];
	// With no key in use, the one that was has left the file while this call ran.
	const current = state.inUse[name] ?? key.id;
	if (next && (current === key.id || asleep.has(current))) use(service, next);
	return keys.find((other) => other.id === state.inUse[name] && other.id !== key.id)?.label;
}

/** What a request needs of a key: the one key it belongs to, whether it lists tools, whether it is a tool call, the
 *  keys it has tried, and whether the key it gets becomes the key in use. */
export type Wanted = { pinned?: string; listing: boolean; call: boolean; tried: Set<string>; move: boolean };

/** A request that belongs to a key gets that key, marked or not, and moves nothing. All but a tool call cost nothing,
 *  so a marked key that is not invalid still serves them. */
async function best(service: Service, keys: Key[], wanted: Wanted): Promise<Key | undefined> {
	const { pinned, listing, call, tried, move } = wanted;
	if (pinned !== undefined) return keys.find((key) => key.id === pinned && !tried.has(key.id));
	if (listing) return pickForListing(service, keys, tried);
	const key = await pick(service, keys, tried, move);
	if (key || call) return key;
	return keys.find((other) => !tried.has(other.id) && markOf(other)?.kind !== "invalid");
}

/** The key to send on. Before there is none, a keys file that may be half saved is read again, into `keys`. */
export async function choose(service: Service, keys: Key[], wanted: Wanted): Promise<Key | undefined> {
	const found = await best(service, keys, wanted);
	if (found) return found;
	const later = await readAgain(service);
	if (!later) return undefined;
	keys.splice(0, keys.length, ...later);
	return best(service, keys, wanted);
}

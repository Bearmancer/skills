// A stream that the app can resume, by the numbers of its last events: the request it answers and the key it began on,
// so that the rest is fetched with that key.
// Every event of a stream moves its records, so the file is written at most every tenth of a second, and when the stream
// ends: the Hub is swapped only while no call runs, so that loses nothing. A crash or a freeze can lose what the last
// tenth changed in streams still running. The app then asks with an event number the Hub does not know, and gets the
// rest only if the key in use is still the one the call began on. A Hub that ends before an answered stream is forgotten
// keeps its records until they age out.
import { records } from "./records";
import { SESSION } from "./sessions";
import { config, type Service } from "./settings";

type Begun = { key: string; label: string; request: unknown; method: string; tool?: string };

const streams = records<Begun>("streams.json", "streams", true);

/** How many event numbers of a stream stay known. The latest may never reach the app, nor those just before it when the
 *  connection drops in a burst, while a stream of thousands still leaves only a handful of records. */
const KEPT = 8;
/** The numbers that are to be forgotten, each with the timer that will do it. */
const leaving = new Map<string, ReturnType<typeof setTimeout>>();

/** Forget a number a little later: an answer handed over may not have reached the app, which then asks again. */
function forget(id: string) {
	clearTimeout(leaving.get(id));
	const gone = () => {
		leaving.delete(id);
		streams.delete(id);
	};
	leaving.set(id, setTimeout(gone, config.forgetMs).unref());
}

/** An event number is unique within its session. */
const idOf = ({ name }: Service, headers: Headers, event: string) => `${name} ${headers.get(SESSION) ?? ""} ${event}`;

/** The stream a request asks to have resumed, when the Hub followed it. */
export function begun(service: Service, headers: Headers): Begun | undefined {
	const last = headers.get("last-event-id");
	return last === null ? undefined : streams.get(idOf(service, headers, last));
}

/** Follow one stream. `at` takes each new event number, and the last several stay known. `done` has them forgotten once
 *  there is nothing left to fetch, and `end` is called when the stream is over, however it ended. */
export function follow(service: Service, headers: Headers, stream: Begun | undefined) {
	const last = headers.get("last-event-id");
	/** Oldest first. */
	const numbers = stream && last !== null ? [idOf(service, headers, last)] : [];
	/** A number in use again is not forgotten by the timer that an earlier use of it set. */
	function keep(id: string) {
		clearTimeout(leaving.get(id));
		leaving.delete(id);
	}
	numbers.forEach(keep);
	return {
		at(event: string, of: Begun) {
			const next = idOf(service, headers, event);
			if (numbers.includes(next)) return;
			// A stream may number its events as one that has just been answered did.
			keep(next);
			numbers.push(next);
			streams.set([next], of, numbers.length > KEPT ? numbers.shift() : undefined);
		},
		done: () => numbers.splice(0).forEach(forget),
		end: streams.flush,
	};
}

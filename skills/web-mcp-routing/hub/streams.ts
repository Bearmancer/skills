// A stream that the app can resume, by the number of its last event: the request it answers and the key it began on,
// so that the rest is fetched with that key.
// Every event of a stream moves its record, so the file is written at most every tenth of a second, and when the stream
// ends: the Hub is swapped only while no call runs, so that loses nothing. A crash or a freeze can lose what the last
// tenth changed in streams still running. The app then asks with an event number the Hub does not know, and gets the
// rest only if the key in use is still the one the call began on.
import { records } from "./records";
import { SESSION } from "./sessions";
import type { Service } from "./settings";

type Begun = { key: string; label: string; request: unknown; method: string; tool?: string };

const streams = records<Begun>("streams.json", "streams", true);

/** An event number is unique within its session. */
const idOf = ({ name }: Service, headers: Headers, event: string) => `${name} ${headers.get(SESSION) ?? ""} ${event}`;

/** The stream a request asks to have resumed, when the Hub followed it. */
export function begun(service: Service, headers: Headers): Begun | undefined {
	const last = headers.get("last-event-id");
	return last === null ? undefined : streams.get(idOf(service, headers, last));
}

/** Follow one stream. `at` takes each new event number, and the one before it stays known, since the new one may never
 *  reach the app. `done` drops both once there is nothing left to fetch, and `end` is called when the stream is over,
 *  however it ended. */
export function follow(service: Service, headers: Headers, stream: Begun | undefined) {
	const last = headers.get("last-event-id");
	let id = stream && last !== null ? idOf(service, headers, last) : undefined;
	let before: string | undefined;
	const done = () => {
		for (const each of [before, id]) if (each !== undefined) streams.delete(each);
		before = id = undefined;
	};
	return {
		at(event: string, of: Begun) {
			const next = idOf(service, headers, event);
			if (next === id) return;
			streams.set([next], of, before);
			before = id;
			id = next;
		},
		done,
		end: streams.flush,
	};
}

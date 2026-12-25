// A stream that the app can resume, by the number of its last event: the request it answers and the key it began on,
// so that the rest is fetched with that key.
import { records } from "./records";
import { SESSION } from "./sessions";
import type { Service } from "./settings";

type Begun = { key: string; label: string; request: unknown; method: string; tool?: string };

const streams = records<Begun>("streams.json", "streams");

/** An event number is unique within its session. */
const idOf = ({ name }: Service, headers: Headers, event: string) => `${name} ${headers.get(SESSION) ?? ""} ${event}`;

/** The stream a request asks to have resumed, when the Hub followed it. */
export function begun(service: Service, headers: Headers): Begun | undefined {
	const last = headers.get("last-event-id");
	return last === null ? undefined : streams.get(idOf(service, headers, last));
}

/** Follow one stream: `at` takes each new event number, and `done` ends it once there is nothing left to fetch. */
export function follow(service: Service, headers: Headers, stream: Begun | undefined) {
	const last = headers.get("last-event-id");
	let id = stream && last !== null ? idOf(service, headers, last) : undefined;
	const done = () => {
		if (id !== undefined) streams.delete(id);
		id = undefined;
	};
	return {
		at(event: string, of: Begun) {
			const next = idOf(service, headers, event);
			streams.set([next], of, id);
			id = next;
		},
		done,
	};
}

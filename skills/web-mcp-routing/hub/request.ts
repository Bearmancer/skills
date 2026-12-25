// One request of an app as the Hub carries it: what it asks, and what has happened to it so far.
import { jobIn } from "./jobs";
import { parsed } from "./json";
import type { Owner } from "./keys";
import { answersId } from "./rpc";
import { holderOf, sentBy, SESSION } from "./sessions";
import type { Service } from "./settings";
import { begun } from "./streams";

export type AppRequest = {
	service: Service;
	req: Request;
	/** What follows the plain route in the address; none for the hosted MCP server. */
	path?: string;
	plain: boolean;
	body?: string;
	/** The message to the hosted server, or for a resumed stream what it answers; empty on a plain route. */
	msg: any;
	/** A stream to listen on, which answers no request. */
	listen: boolean;
	/** The stream this request resumes, when the Hub followed it. */
	resumes?: ReturnType<typeof begun>;
	/** The one key this request may be sent on. */
	pinned?: Owner;
	/** The app's session: the one it sent, or the one an `initialize` has just opened for it. */
	session?: string;
	/** The keys on which this request has had a lost session opened anew. */
	reopened: Set<string>;
	/** Whether the session was lost again, and the request has its answer saying so. */
	lostSession: boolean;
	id: unknown;
	/** A tool call, or any request on the plain route: what costs credit. */
	call: boolean;
	listing: boolean;
	/** A failure of these is judged even when the service did not refuse. */
	judged: boolean;
	/** The keys this request has used: a repeat tries each at most once. */
	tried: Set<string>;
	/** The labels of the keys this request found to be invalid. */
	invalid: Set<string>;
	/** The keys this request has sent, as they are and as JSON writes them: nothing that goes back may quote one. */
	sent: string[];
	/** Whether the app has had its answer out of a stream. */
	answered: boolean;
	/** The keys this request found asleep: the key that answers becomes the key in use, and none before it. */
	asleep: Set<string>;
};

export async function appRequest(service: Service, req: Request, path?: string): Promise<AppRequest> {
	const plain = path !== undefined;
	const body = req.method === "GET" || req.method === "HEAD" ? undefined : await req.text();
	const get = !plain && req.method === "GET";
	const resumes = get ? begun(service, req.headers) : undefined;
	const resumed = resumes && { id: resumes.request, method: resumes.method, params: { name: resumes.tool } };
	const msg = resumed ?? (plain ? undefined : parsed(body)) ?? {};
	const call = plain || msg.method === "tools/call";
	const listing = !resumes && msg.method === "tools/list";
	const session = plain ? undefined : req.headers.get(SESSION) ?? undefined;
	/** A resumed stream, a cancel, an answer to the service and a job's call each belong to one key. */
	function pinnedTo(): Owner | undefined {
		if (resumes) return { key: resumes.key, label: resumes.label };
		if (plain) return jobIn(service, [path, parsed(body)]);
		if (msg.method === "notifications/cancelled" && session !== undefined) {
			return holderOf(service, session, msg.params?.requestId);
		}
		if (!msg.method && (msg.result || msg.error) && session !== undefined) {
			return holderOf(service, session, sentBy(msg.id));
		}
		return listing || msg.method === "initialize" ? undefined : jobIn(service, msg.params);
	}
	return {
		service,
		req,
		path,
		plain,
		body,
		msg,
		listen: get && !resumes,
		resumes,
		pinned: pinnedTo(),
		session,
		reopened: new Set(),
		lostSession: false,
		id: msg.id ?? null,
		call,
		listing,
		judged: call || listing || msg.method === "initialize" || msg.method === "server/discover",
		tried: new Set(),
		invalid: new Set(),
		sent: [],
		answered: false,
		asleep: new Set(),
	};
}

export const scrub = (ask: AppRequest, text: string) =>
	ask.sent.reduce((clean, key) => clean.replaceAll(key, "[key]"), text);

export const errorText = (ask: AppRequest, error: unknown) =>
	scrub(ask, `${ask.service.name}: ${(error as Error).message}`);

/** Whether this message answers the app's request. */
export const answers = (ask: AppRequest, message: any) => answersId(message, ask.msg.id);

// One request of an app as the Hub carries it: what it asks, and what has happened to it so far.
import { parsed } from "./json";
import type { Service } from "./settings";

export type AppRequest = {
	service: Service;
	req: Request;
	/** What follows the plain route in the address; none for the hosted MCP server. */
	path?: string;
	plain: boolean;
	body?: string;
	/** The message to the hosted server; empty on a plain route. */
	msg: any;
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
	/** A key was asleep: the key that answers becomes the key in use, and none before it. */
	dozing: boolean;
};

export async function appRequest(service: Service, req: Request, path?: string): Promise<AppRequest> {
	const plain = path !== undefined;
	const body = req.method === "POST" ? await req.text() : undefined;
	const msg = (plain ? undefined : parsed(body)) ?? {};
	const call = plain || msg.method === "tools/call";
	const listing = msg.method === "tools/list";
	return {
		service,
		req,
		path,
		plain,
		body,
		msg,
		id: msg.id ?? null,
		call,
		listing,
		judged: call || listing || msg.method === "initialize",
		tried: new Set(),
		invalid: new Set(),
		sent: [],
		answered: false,
		dozing: false,
	};
}

export const scrub = (ask: AppRequest, text: string) => ask.sent.reduce((clean, key) => clean.replaceAll(key, "[key]"), text);

export const errorText = (ask: AppRequest, error: unknown) =>
	scrub(ask, `${ask.service.name}: ${(error as Error).message}`);

/** Whether this message answers the app's request. */
export const answers = (ask: AppRequest, message: any) =>
	!!(message?.result || message?.error) && message.id === ask.msg.id;

// The last tool list of each service, by the page asked for, kept in a file of its own. It is served when no listing
// brings tools, so that tools never vanish.
import { parsed } from "./json";
import { answers, type AppRequest } from "./request";
import type { Service } from "./settings";
import { stored } from "./state";
import { dataOf, isStream } from "./stream";

const { data: lists, save } = stored<Record<string, Record<string, object>>>(
	"lists.json",
	"tool lists",
	() => ({}),
	(saved) => typeof saved === "object" && saved !== null,
);

const savedList = ({ name }: Service, page: string): object | undefined => lists[name]?.[page];

function saveList({ name }: Service, page: string, list: object) {
	if (JSON.stringify(lists[name]?.[page]) === JSON.stringify(list)) return;
	(lists[name] ??= {})[page] = list;
	save();
}

/** A listing that brought tools is kept; one that brought none gets the last list. */
export async function listed(ask: AppRequest, r: Response): Promise<Response> {
	const page = String(ask.msg.params?.cursor ?? "");
	const body = await r.text();
	const messages = isStream(r) ? body.split(/\r?\n\r?\n/).map(dataOf) : [body];
	const answer = messages.map(parsed).find((message) => answers(ask, message));
	if (answer?.result?.tools?.length) {
		saveList(ask.service, page, answer.result);
		return new Response(body, r);
	}
	const result = savedList(ask.service, page);
	return result ? Response.json({ jsonrpc: "2.0", id: ask.id, result }) : new Response(body, r);
}

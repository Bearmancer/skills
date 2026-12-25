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

/** The app names the page, so only a page that was saved counts. */
const savedList = ({ name }: Service, page: string): object | undefined =>
	lists[name] && Object.hasOwn(lists[name], page) ? lists[name][page] : undefined;

function saveList(service: Service, page: string, list: object) {
	if (JSON.stringify(savedList(service, page)) === JSON.stringify(list)) return;
	// A changed first page means other tools: the pages that followed the old one are gone with it.
	const kept = page === "" ? {} : lists[service.name];
	lists[service.name] = { ...kept, [page]: list };
	save();
}

/** A listing that brought tools is kept; one that brought none gets the last list. */
export async function listed(ask: AppRequest, r: Response): Promise<Response> {
	// A lost session must show: a saved list in its place would keep the app in it.
	if (r.status === 404 || ask.lostSession) return r;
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

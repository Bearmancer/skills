// The Hub: one process on 127.0.0.1 with one address per web-data service, each forwarded to that service's hosted
// MCP server with a key from the owner's keys file. A service with a plain route has it under `/<service>/api/`. Run it
// with `bun hub.ts`.
// GET /check answers with its name, its version (version.ts), how many calls are running and the keys files at fault.
// POST /check, or POST /check/<service>, is "check now": every key's balance is read and its state shown.
// With HUB_TRIAL set the keeper is only trying this version: the Hub answers GET /check and nothing else, writes and
// logs nothing, and ends when its input does, so also when the keeper is cut off.
import "./fatal"; // first, to catch what fails while the rest loads
import { checkNow } from "./check-now";
import { forward } from "./forward";
import { keysFaults } from "./keys";
import { calls, counted, listening } from "./running";
import { config, services } from "./settings";
import { versionOf } from "./version";

const version = versionOf(import.meta.dir);
if (config.trial) void Bun.stdin.text().then(() => process.exit());

const server = Bun.serve({
	hostname: "127.0.0.1",
	port: config.port,
	idleTimeout: 0,
	async fetch(req) {
		// A web page, or another name for this address, must not spend credit. Not 401 or 403: an app would sign in.
		const from = req.headers.get("sec-fetch-site");
		const foreign = from === "cross-site" || from === "same-site";
		if (req.headers.get("host") !== `127.0.0.1:${server.port}` || req.headers.has("origin") || foreign) {
			return new Response("refused", { status: 400 });
		}
		const { pathname, search } = new URL(req.url);
		const [, name = "", route, ...rest] = pathname.split("/");
		// A trial reaches no service and no key's state.
		if (config.trial && (pathname !== "/check" || req.method !== "GET")) {
			return new Response("on trial", { status: 503 });
		}
		const serviceOf = (wanted: string) => (Object.hasOwn(services, wanted) ? services[wanted]! : undefined);
		if (name === "check" && req.method === "POST") {
			const asked = route === undefined ? Object.values(services) : [serviceOf(route)].filter((found) => !!found);
			if (!asked.length) return new Response("unknown service", { status: 404 });
			return counted(checkNow(asked).then((report) => Response.json(report)));
		}
		if (pathname === "/check") {
			const faults = keysFaults(Object.keys(services));
			return Response.json({ name: "web-data-hub", version, calls: calls(), faults });
		}
		const service = serviceOf(name);
		if (service && route === undefined) {
			return listening(service, req) ? forward(service, req) : counted(forward(service, req));
		}
		if (service?.api && route === "api") return counted(forward(service, req, `/${rest.join("/")}${search}`));
		return new Response("unknown service", { status: 404 });
	},
});

console.log(`listening on http://127.0.0.1:${server.port}`);

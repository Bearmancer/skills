// The Hub: one process on 127.0.0.1 with one address per web-data service, each forwarded to that service's hosted
// MCP server with a key from the owner's keys file. A service with a plain route has it under `/<service>/api/`. Run it
// with `bun hub.ts`.
// GET /check answers with its name, its version and the keys files at fault. The version is a hash of the files the Hub
// runs from.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { forward } from "./forward";
import { keysFaults } from "./keys";
import { config, services } from "./settings";

const hash = new Bun.CryptoHasher("sha256");
const files = readdirSync(import.meta.dir, { withFileTypes: true }).filter((entry) => entry.isFile());
for (const name of files.map((entry) => entry.name).sort()) {
	hash.update(name).update(readFileSync(join(import.meta.dir, name)));
}
const version = hash.digest("hex").slice(0, 12);

const server = Bun.serve({
	hostname: "127.0.0.1",
	port: config.port,
	idleTimeout: 0,
	async fetch(req) {
		// A web page, or another name for this address, must not spend credit. Not 401 or 403: an app would sign in.
		if (req.headers.get("host") !== `127.0.0.1:${server.port}` || req.headers.has("origin")) {
			return new Response("refused", { status: 400 });
		}
		const { pathname, search } = new URL(req.url);
		if (pathname === "/check") {
			return Response.json({ name: "web-data-hub", version, faults: keysFaults(Object.keys(services)) });
		}
		const [, name = "", route, ...rest] = pathname.split("/");
		const service = Object.hasOwn(services, name) ? services[name]! : undefined;
		if (service && route === undefined) return forward(service, req);
		if (service?.api && route === "api") return forward(service, req, `/${rest.join("/")}${search}`);
		return new Response("unknown service", { status: 404 });
	},
});

console.log(`listening on http://127.0.0.1:${server.port}`);

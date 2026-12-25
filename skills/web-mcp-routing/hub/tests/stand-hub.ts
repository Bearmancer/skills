// A stand-in for the Hub, as the keeper starts it: it answers the check address on HUB_PORT. A file `stand-hub` in its
// throwaway home holding "freeze" leaves every request unanswered, and "slow" has each answered after two seconds.
import { readFileSync } from "node:fs";
import { join } from "node:path";

const home = process.env.HUB_HOME;
const port = Number(process.env.HUB_PORT);
if (!home || !port || port === 8787) throw new Error("the stand-in Hub needs a throwaway HUB_HOME and an unused port");

const mode = () => {
	try {
		return readFileSync(join(home, "stand-hub"), "utf8");
	} catch {
		return "";
	}
};

Bun.serve({
	hostname: "127.0.0.1",
	port,
	idleTimeout: 0,
	async fetch() {
		if (mode() === "freeze") await new Promise(() => {});
		if (mode() === "slow") await Bun.sleep(2000);
		// `requests` shows what the keeper set in its environment.
		const requests = process.env.BUN_CONFIG_MAX_HTTP_REQUESTS;
		return Response.json({ name: "web-data-hub", version: "stand-in", faults: [], pid: process.pid, requests });
	},
});

// Should a test fail to stop it, it does not stay.
setTimeout(() => process.exit(), 60_000);

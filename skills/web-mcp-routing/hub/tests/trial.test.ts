// The Hub as the keeper tries a new version of it: on a spare port, where it writes nothing.
import { expect, onTestFinished, test } from "bun:test";
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { HUB, sandbox, SHIPPED, throwawayHome } from "./harness";
import { standIn } from "./stand-in";

test("on trial the Hub answers the check address only, writes nothing and ends when its input does", async () => {
	const stand = standIn();
	const home = throwawayHome(async () => stand.stop());
	const folder = join(home, ".rigor", "hub");
	mkdirSync(folder, { recursive: true });
	// What would make the Hub write as it loads: a mark long past its time, which it drops, and damaged files, which it
	// sets aside and logs.
	const old = { inUse: {}, marks: { gone: { kind: "exhausted", until: 0 } } };
	writeFileSync(join(folder, "state.json"), JSON.stringify(old));
	for (const file of ["jobs", "sessions", "streams", "browsers"]) {
		writeFileSync(join(folder, `${file}.json`), "{ half");
	}
	const tavily = JSON.parse(readFileSync(SHIPPED, "utf8")).tavily;
	const settings = join(home, "services.json");
	writeFileSync(settings, JSON.stringify({ tavily: { ...tavily, url: `${stand.url}/mcp/tavily` } }));
	writeFileSync(join(home, ".secrets", "tavily.env"), "L1=tvly-made-up-trial\n");
	const onDisk = () => readdirSync(folder).map((name) => [name, readFileSync(join(folder, name), "utf8")]);
	const before = onDisk();

	const env = sandbox(home, { HUB_HOME: home, HUB_PORT: "0", HUB_SETTINGS: settings, HUB_TRIAL: "1" });
	const hub = Bun.spawn([process.execPath, HUB], { env, stdin: "pipe", stdout: "pipe", stderr: "ignore" });
	onTestFinished(async () => {
		hub.kill();
		await hub.exited;
	});
	const reader = hub.stdout.getReader();
	const url = new TextDecoder().decode((await reader.read()).value).match(/http:\S+/)![0];

	expect((await (await fetch(`${url}/check`)).json()).name).toBe("web-data-hub");
	for (const [path, method] of [["/tavily", "POST"], ["/check", "POST"], ["/tavily", "GET"]] as const) {
		const body = method === "POST"
			? JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: "tavily_search" } })
			: undefined;
		expect((await fetch(`${url}${path}`, { method, body })).status).toBe(503);
	}
	expect(stand.requests).toEqual([]);
	expect(stand.reads).toEqual([]);
	expect(onDisk()).toEqual(before);

	hub.stdin.end();
	expect(await hub.exited).toBe(0);
});

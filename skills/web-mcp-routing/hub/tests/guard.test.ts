// What the Hub refuses, and what it never lets out.
import { expect, test } from "bun:test";
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { HUB, rig, sandbox, SHIPPED, throwawayHome } from "./harness";
import { recorded, streamed } from "./stand-in";

for (
	const [what, headers] of [
		["an Origin header", { origin: "http://127.0.0.1" }],
		["another Host", { host: "attacker.example" }],
		["the name localhost as Host", { host: "localhost" }],
		["a mark that another site sent it", { "sec-fetch-site": "cross-site" }],
		["a mark that a sibling site sent it", { "sec-fetch-site": "same-site" }],
	] as const
) {
	test(`a request with ${what} is refused and reaches nothing`, async () => {
		const { stand, give, send, url } = await rig();
		give([{ name: "first" }]);

		const { status } = await send("tools/call", { name: "tavily_search" }, "tavily", headers);
		const check = await fetch(`${url()}/check`, { headers });

		expect(status).toBe(400);
		expect(check.status).toBe(400);
		expect(stand.requests).toEqual([]);
	});
}

for (const code of [401, 403]) {
	test(`an app never receives the service's HTTP ${code}, on any method`, async () => {
		const { give, url } = await rig();
		give([{ name: "first", door: { status: code, body: "not you" } }]);

		for (const method of ["GET", "DELETE", "POST"]) {
			const body = method === "POST"
				? JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" })
				: undefined;
			const r = await fetch(`${url()}/tavily`, { method, body });
			// A GET listens: the protocol lets a server offer no stream, and an app then asks no more.
			if (method === "GET") {
				expect(r.status).toBe(405);
				continue;
			}
			expect(r.status).toBe(200);
			expect(((await r.json()) as { error: { message: string } }).error.message).toContain("not you");
		}
	});
}

const quoted = [{ type: "text", text: "you sent {key}" }];
for (
	const [what, account, stream] of [
		["a tool error", { call: { result: { isError: true, content: quoted } } }, false],
		["a streamed success", { call: { result: { content: quoted } } }, true],
		["a protocol error", { call: { error: { code: -32602, message: "you sent {key}" } } }, false],
		["an HTTP error", { call: { status: 500, body: "you sent {key}" } }, false],
		["a refusal at the door", { door: { status: 403, body: "you sent {key}" } }, false],
	] as const
) {
	test(`no key appears in a reply or a log when ${what} quotes it back`, async () => {
		const { stand, give, send, seen, written } = await rig();
		const keys = give([{ name: "first", ...account }]);
		stand.state.stream = stream;

		await send("tools/call", { name: "tavily_search" });

		const everything = seen.join("") + written();
		expect(everything).toContain("you sent [key]");
		for (const key of keys) expect(everything).not.toContain(key);
	});
}

test("no key appears in the log or the state after a switch, a mark and a restart", async () => {
	const { give, search, restart, written, seen } = await rig();
	const keys = give([{ name: "first", credits: 0, call: recorded.tavilySpent }, {
		name: "second",
		usage: 401,
		door: recorded.madeUpKey,
	}, { name: "third" }]);

	await search();
	await restart();
	await search();

	expect(written()).toContain("marked invalid");
	for (const key of keys) expect(seen.join("") + written()).not.toContain(key);
});

const event = "id: {key}\n: {key}\nevent: {key}\ndata: {\"jsonrpc\":\"2.0\",\"id\":7,\"result\":{\"content\":[]}}\n\n";
for (
	const [what, call] of [
		["a reply header", {
			status: 200,
			body: "{\"jsonrpc\":\"2.0\",\"id\":7,\"result\":{\"content\":[]}}",
			headers: { "content-type": "application/json", "x-echo": "{key}" },
		}],
		["the other lines of a stream event", streamed(event)],
	] as const
) {
	test(`no key reaches the app in ${what}`, async () => {
		const { give, send, seen } = await rig();
		const keys = give([{ name: "first", call }]);

		await send("tools/call", { name: "tavily_search" });

		expect(seen.join("")).toContain("[key]");
		for (const key of keys) expect(seen.join("")).not.toContain(key);
	});
}

test("no key reaches the app in JSON that escapes it", async () => {
	const { stand, keysFile, send } = await rig();
	const key = "tvly-made-up-\\escaped\\-inside"; // a key that JSON writes differently
	const content = [{ type: "text", text: `you sent ${key}` }];
	const body = JSON.stringify({ jsonrpc: "2.0", id: 7, result: { content } });
	const call = { status: 200, body, headers: { "content-type": "application/json" } };
	stand.accounts.set(key, { name: "first", call });
	writeFileSync(keysFile(), `L1=${key}\n`);

	const reply = await send("tools/call", { name: "tavily_search" });

	expect(reply.body).toContain("[key]");
	expect(reply.body).not.toContain("tvly-made-up");
});

test("a bare key line is no key, and is never shown", async () => {
	const { give, keysFile, search, written, seen } = await rig();
	const [key] = give([{ name: "first" }]);
	writeFileSync(keysFile(), `c2VjcmV0LW1hZGUtdXA==\nL1=${key}\n`);

	expect(await search()).toEqual(["answer from first"]);
	expect(written() + seen.join("")).not.toContain("c2VjcmV0LW1hZGUtdXA");
});

test("a redirect of the service is not passed on for the app to follow", async () => {
	const { give, send, seen } = await rig();
	const door = { status: 307, body: "", headers: { location: "http://127.0.0.1:1/?key={key}" } };
	const keys = give([{ name: "first", door }]);

	const { headers } = await send("tools/list");

	expect(headers.get("location")).toBeNull();
	for (const key of keys) expect(seen.join("")).not.toContain(key);
});

test("a key that no header can carry is not quoted in the reply", async () => {
	const { give, keysFile, send, seen, written } = await rig();
	give([{ name: "first" }]);
	writeFileSync(keysFile(), "L1=tvly-made-up-\u2603-unsendable\n");

	const { status, body } = await send("tools/call", { name: "tavily_search" });

	expect(status).toBe(200);
	expect(JSON.parse(body).result.isError).toBe(true);
	expect(seen.join("") + written()).not.toContain("unsendable");
});

test("test settings without a throwaway home are refused, so no test can read a real keys file", async () => {
	const home = throwawayHome();

	const proc = Bun.spawn([process.execPath, HUB], {
		env: sandbox(home, { HUB_PORT: "0", HUB_SETTINGS: `${home}/services.json` }),
		stdout: "pipe",
		stderr: "pipe",
	});

	expect(await new Response(proc.stderr).text()).toContain("needs HUB_HOME");
	expect(await proc.exited).not.toBe(0);
});

test("no code names a single service: what differs between them stands in the settings file", () => {
	const names = Object.keys(JSON.parse(readFileSync(SHIPPED, "utf8")));
	const single = new RegExp(`\\b(${names.join("|")}|bright data)\\b`, "i");
	const code = readdirSync(dirname(HUB)).filter((file) => file.endsWith(".ts"));

	expect(code.length).toBeGreaterThan(5);
	expect(code.filter((file) => single.test(readFileSync(join(dirname(HUB), file), "utf8")))).toEqual([]);
});

test("a request that no other site sent is served, whatever else a browser marks it", async () => {
	const { give, send } = await rig();
	give([{ name: "first" }]);

	for (const site of ["none", "same-origin"]) {
		const { status } = await send("tools/call", { name: "tavily_search" }, "tavily", { "sec-fetch-site": site });
		expect(status).toBe(200);
	}
});

// What the Hub refuses, and what it never lets out.
import { expect, onTestFinished, test } from "bun:test";
import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { HUB, rig, sandbox, SHIPPED, throwawayHome } from "./harness";
import { invalid } from "./lines";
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

for (const name of ["HUB_KEEP_MS", "HUB_MARK_MS", "HUB_GRACE_MS", "HUB_RECHECK_MS", "HUB_FORGET_MS"]) {
	test(`${name} without a throwaway home is refused too`, async () => {
		const home = throwawayHome();
		const env = sandbox(home, { HUB_PORT: "0", [name]: "1" });
		const proc = Bun.spawn([process.execPath, HUB], { env, stdout: "pipe", stderr: "pipe" });
		onTestFinished(async () => {
			proc.kill();
			await proc.exited;
		});

		// A Hub that took the setting says on its output that it listens.
		expect((await proc.stdout.getReader().read()).value).toBeUndefined();
		expect(await new Response(proc.stderr).text()).toContain("needs HUB_HOME");
	});
}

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

/** As long as a service's keys are, and longer than either side of an e-mail address may be to show. */
const long = "tvly-SECRET-abcdefghijklmnopqrst";
for (
	const [how, line, secret] of [
		["before a comment with =", "tvly-SECRET-abcdefgh # limit=1000 credits", "tvly-SECRET-abcdefgh"],
		["before the label", "tvly-SECRET-abcdefgh=main-account", "tvly-SECRET-abcdefgh"],
		["after export", "export tvly-SECRET-abcdefgh=main-account", "tvly-SECRET-abcdefgh"],
		["before a comment with //", "tvly-SECRET-abcdefgh // plan=1000 credits", "tvly-SECRET-abcdefgh"],
		["after an address", "me@x.com:tvly-SECRET-abcdefghijkl=main-account", "tvly-SECRET-abcdefghijkl"],
		["before the @ of an address", `${long}@x.com=main-account`, long],
		["after an address and a hyphen", `me@x.com-${long}=main-account`, long],
		["after an address and an underscore", `me@x.com_${long}=main-account`, long],
		["after an address and a dot", `me@x.com.${long}=main-account`, long],
	] as const
) {
	test(`a key written ${how} is in the label's place, and is never shown`, async () => {
		const { give, keysFile, search, written, seen, http } = await rig();
		const [key] = give([{ name: "first" }]);
		writeFileSync(keysFile(), `${line}\nL2=${key}\n`);

		const texts = await search();
		const check = await http("/check/tavily", { method: "POST" });

		expect(texts).toEqual(["answer from first", invalid("tavily", "line 1")]);
		expect(JSON.parse(check.body).tavily.keys.map((k: any) => k.label)).toEqual(["line 1", "L2"]);
		expect(written()).toContain("tavily key line 1 marked invalid");
		expect(written() + seen.join("")).not.toContain(secret);
	});
}

test("a long word names a label by its line, unless it is an e-mail address, and the key is used all the same", async () => {
	const { give, keysFile, search, http } = await rig();
	const labels = [
		"an-account-with-a-long-name",
		"an account with a long name",
		"owner.of.this@example.com",
		"main account",
		"export L1",
		"Lance (second account, free)",
		"TAVILY_API_KEY_2",
	];
	const keys = give(labels.map((_, i) => ({ name: i ? `other ${i}` : "first" })));
	writeFileSync(keysFile(), labels.map((label, i) => `${label}=${keys[i]}\n`).join(""));

	expect(await search()).toEqual(["answer from first"]);
	const check = await http("/check/tavily", { method: "POST" });

	expect(JSON.parse(check.body).tavily.keys.map((k: any) => k.label)).toEqual(["line 1", ...labels.slice(1)]);
});

const secret = "tvly-SECRET-abcdefgh";
/** A record as an earlier version may have saved it: of a key that has left the keys file, under a label that is one. */
const saved = (service: string, more: object = {}) => ({
	key: `${service}/000000000000`,
	label: secret,
	used: Date.now(),
	...more,
});
const gone = "[Hub] this tavily job belongs to key 000000000000, which is not in the keys file.";
const savedLabels = [
	{ file: "jobs.json", service: "tavily", id: "tavily job-1", record: saved("tavily"), line: gone },
	{
		file: "streams.json",
		service: "tavily",
		id: "tavily  7",
		record: saved("tavily", { request: 7, method: "tools/call", tool: "tavily_search" }),
		line: gone,
	},
	{
		file: "browsers.json",
		service: "brightdata",
		id: "brightdata ",
		record: saved("brightdata"),
		line: "[Hub] the brightdata browser session ended with key 000000000000. Open a new one.",
	},
];
for (const { file, service, id, record, line } of savedLabels) {
	test(`a label saved in ${file} that could be a key is never printed`, async () => {
		const { give, home, restart, http, seen } = await rig({ service });
		give([{ name: "first" }]);
		writeFileSync(join(home, ".rigor", "hub", file), JSON.stringify({ [id]: record }));
		await restart();
		const params = { name: "scraping_browser_navigate", arguments: { id: "job-1" } };
		const body = JSON.stringify({ jsonrpc: "2.0", id: 7, method: "tools/call", params });

		await http(
			`/${service}`,
			file === "streams.json"
				? { method: "GET", headers: { "last-event-id": "7" } }
				: { method: "POST", body },
		);

		expect(seen.join("")).toContain(line);
		// The file holds the label as it was planted, so only what was sent and what was logged are looked at.
		const log = join(home, ".rigor", "hub", "hub.log");
		expect(seen.join("") + (existsSync(log) ? readFileSync(log, "utf8") : "")).not.toContain(secret);
	});
}

test("a saved line number whose key has left the file gives way to the fingerprint: another may stand there", async () => {
	const { give, home, restart, http, seen } = await rig();
	give([{ name: "first" }]);
	const record = { ...saved("tavily"), label: "line 3" };
	writeFileSync(join(home, ".rigor", "hub", "jobs.json"), JSON.stringify({ "tavily job-1": record }));
	await restart();
	const params = { name: "tavily_search", arguments: { id: "job-1" } };

	await http("/tavily", {
		method: "POST",
		body: JSON.stringify({ jsonrpc: "2.0", id: 7, method: "tools/call", params }),
	});

	expect(seen.join("")).toContain(gone);
});

test("the app's own credentials never reach the service, and the service's cookie never reaches the app", async () => {
	const { stand, give, send } = await rig({ service: "exa" });
	const body = JSON.stringify({ jsonrpc: "2.0", id: 7, result: { content: [] } });
	const headers = { "content-type": "application/json", "set-cookie": "session=made-up" };
	give([{ name: "first", call: { status: 200, body, headers } }]);
	const own = { authorization: "Bearer app-own", "proxy-authorization": "Basic app-own", cookie: "app=own" };

	const reply = await send("tools/call", { name: "web_search_exa" }, "exa", own);

	const sent = stand.requests.at(-1)!.headers;
	expect(Object.keys(own).map((name) => sent.get(name))).toEqual([null, null, null]);
	expect(reply.headers.get("set-cookie")).toBeNull();
});

test("a balance read that is redirected is not followed, so the key goes nowhere else", async () => {
	const reached: Headers[] = [];
	const elsewhere = Bun.serve({
		hostname: "127.0.0.1",
		port: 0,
		fetch(req) {
			reached.push(req.headers);
			return Response.json({ credit_limit: 5000, usage_credits: 0 });
		},
	});
	onTestFinished(() => elsewhere.stop(true));
	const { give, http } = await rig({ service: "zenrows" });
	give([{ name: "first", moved: `http://127.0.0.1:${elsewhere.port}/` }]);

	const check = await http("/check/zenrows", { method: "POST" });

	expect(reached).toEqual([]);
	expect(JSON.parse(check.body).zenrows.keys[0].balance).toEqual([{ state: "down" }]);
});

test("a request the Hub cannot carry is answered and logged, never a bare HTTP 500", async () => {
	const { give, http, written } = await rig();
	give([{ name: "first" }]);
	const id = `${"[".repeat(100_000)}1${"]".repeat(100_000)}`;

	const r = await http("/tavily", {
		method: "POST",
		headers: { "mcp-session-id": "made-up" },
		body: `{"jsonrpc":"2.0","id":${id},"method":"tools/call","params":{"name":"tavily_search"}}`,
	});

	expect(r.status).toBe(200);
	expect(JSON.parse(r.body)).toMatchObject({ id: null, error: { message: expect.stringContaining("tavily: ") } });
	expect(written()).toContain("the Hub failed: tavily: ");
});

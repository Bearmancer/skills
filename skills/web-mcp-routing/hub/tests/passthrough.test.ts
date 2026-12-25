import { expect, test } from "bun:test";
import { lastMessage, rig } from "./harness";
import { documented, progress, recorded, streamed, TOOLS, untied } from "./stand-in";

test("an app connects, lists the tools and searches with the first key in the keys file", async () => {
	const { stand, give, rpc, send, search } = await rig();
	const [first] = give([{ name: "first" }, { name: "second" }]);

	expect((await rpc("initialize", { protocolVersion: "2025-11-25" })).result.protocolVersion).toBe("2025-11-25");
	expect((await rpc("tools/list")).result.tools.map((t: { name: string }) => t.name)).toEqual(TOOLS);
	expect(await search()).toEqual(["answer from first"]);

	await send("tools/list", {}, "tavily", {
		authorization: "Bearer of-the-app",
		"mcp-protocol-version": "2025-11-25",
	});
	const reached = stand.requests.at(-1)!.headers;
	expect(reached.get("authorization")).toBe(`Bearer ${first}`);
	expect(reached.get("mcp-protocol-version")).toBe("2025-11-25");
});

test("a streamed reply passes through whole, progress first", async () => {
	const { stand, give, send } = await rig();
	give([{ name: "first" }]);
	stand.state.stream = true;

	const { body } = await send("tools/call", { name: "tavily_search" });

	expect(body).toBe(
		"event: message\ndata: {\"jsonrpc\":\"2.0\",\"method\":\"notifications/progress\",\"params\":{\"progress\":1}}\n\n"
			+ "event: message\ndata: {\"jsonrpc\":\"2.0\",\"id\":7,\"result\":{\"content\":[{\"type\":\"text\",\"text\":\"answer from first\"}]}}\n\n",
	);
});

test("the check address answers with the Hub's name and version while a slow call runs", async () => {
	const { stand, give, search, url, keysFile } = await rig({ also: ["other"] }); // "other" has no keys file
	give([{ name: "first", slow: 1500 }]);
	let done = false;
	const slow = search().then((texts) => ((done = true), texts));
	while (!stand.calls().length) await Bun.sleep(10);

	const check = await (await fetch(`${url()}/check`)).json();

	expect(done).toBe(false);
	expect(check).toEqual({
		name: "web-data-hub",
		version: expect.stringMatching(/^[0-9a-f]{12}$/),
		faults: [{ service: "other", file: keysFile("other") }],
		calls: 1,
	});
	expect(await slow).toEqual(["answer from first"]);
});

test("a notification is answered as the service answers it", async () => {
	const { give, url } = await rig();
	give([{ name: "first" }]);

	const r = await fetch(`${url()}/tavily`, {
		method: "POST",
		body: JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }),
	});

	expect([r.status, await r.text()]).toEqual([202, ""]);
});

test("progress arrives while the call is still running", async () => {
	const { stand, give, open } = await rig();
	give([{ name: "first", slow: 1500 }]);
	stand.state.stream = true;
	const started = Date.now();

	const reader = (await open("tools/call", { name: "tavily_search" })).body!.getReader();
	const first = new TextDecoder().decode((await reader.read()).value);

	expect(first).toContain("notifications/progress");
	expect(first).not.toContain("answer from first");
	expect(Date.now() - started).toBeLessThan(1400);
	await reader.cancel();
});

test("a rewritten message that came over several data lines still does", async () => {
	const { give, send } = await rig();
	const body =
		"data: {\"jsonrpc\":\"2.0\",\"id\":7,\ndata: \"result\":{\"content\":[{\"type\":\"text\",\"text\":\"you sent {key}\"}]}}\n\n";
	give([{ name: "first", call: streamed(body) }]);

	const reply = await send("tools/call", { name: "tavily_search" });

	expect(reply.body).toBe(
		"data: {\"jsonrpc\":\"2.0\",\"id\":7,\ndata: \"result\":{\"content\":[{\"type\":\"text\",\"text\":\"you sent [key]\"}]}}\n\n",
	);
});

for (
	const [when, stream, account] of [
		["before the service has answered", false, { slow: 5000 }],
		["while a stream is quiet", true, { slow: 5000 }],
		["while a stream is busy", true, { call: streamed(Array<string>(200).fill(progress)) }],
	] as const
) {
	test(`a call the app drops ${when} is dropped at the service`, async () => {
		const { stand, give, open, written } = await rig();
		give([{ name: "first", ...account }, { name: "second" }]);
		stand.state.stream = stream;
		const app = new AbortController();
		const reply = open("tools/call", { name: "tavily_search" }, app.signal).then(async (r) => {
			const reader = r.body!.getReader();
			await reader.read();
			app.abort();
		});
		if (!stream) {
			while (!stand.calls().length) await Bun.sleep(10);
			app.abort();
		}
		await reply.catch(() => {});

		for (let i = 0; i < 200 && !stand.dropped.length; i++) await Bun.sleep(10);

		expect(stand.dropped).toEqual(["first"]);
		expect(stand.calls()).toEqual(["first"]);
		// Nothing is held against the key.
		expect(stand.reads).toEqual([]);
		expect(written()).not.toMatch(/marked|now on key L2/);
	});
}

for (
	const [when, call] of [
		["before it answers", { status: 200, body: [""], drop: true }],
		["halfway through its answer", { status: 200, body: ["{\"jsonrpc\""], drop: true }],
		["halfway through a stream", streamed([progress], true)],
	] as const
) {
	test(`a call whose connection the service drops ${when} gets an error, and is sent once`, async () => {
		const { stand, give, send } = await rig();
		give([{ name: "first", call }, { name: "second" }]);

		const { status, body } = await send("tools/call", { name: "tavily_search" });

		const last = body.startsWith("event:") ? lastMessage(body) : JSON.parse(body);
		expect([status, last.id, last.result.isError]).toEqual([200, 7, true]);
		expect(stand.calls()).toEqual(["first"]);
	});
}

const deep = "[".repeat(100_000) + "]".repeat(100_000);
const json = { "content-type": "application/json" };

test("a reply too deep to be written with a line of the Hub's passes as the service sent it", async () => {
	const { give, send, written } = await rig();
	const result = `{"content":[{"type":"text","text":"done"}],"structuredContent":{"a":${deep}}}`;
	const body = `{"jsonrpc":"2.0","id":7,"result":${result}}`;
	// The first key is invalid, so the second key's reply has a line to say it.
	give([
		{ name: "first", door: recorded.madeUpKey, usage: 401 },
		{ name: "second", call: { status: 200, body, headers: json } },
	]);

	const reply = await send("tools/call", { name: "tavily_search" });

	expect(reply.body).toBe(body);
	expect(written()).toContain("no line of the Hub's added to a reply");
});

test("a reply on the plain route too deep to be written with a line of the Hub's passes as it came", async () => {
	const { give, http, written } = await rig({ service: "exa" });
	const body = `{"results":${deep}}`;
	give([
		{ name: "first", api: documented.exaApiMadeUp },
		{ name: "second", api: { status: 200, body, headers: json } },
	]);

	const reply = await http("/exa/api/search", { method: "POST", body: "{}" });

	expect([reply.status, reply.body]).toEqual([200, body]);
	expect(written()).toContain("no line of the Hub's added to a reply");
});

const whole = (message: string) => ({
	status: 200,
	body: untied(message),
	headers: { "content-type": "application/json" },
});

test("an error that names no request keeps its text, under the app's own number", async () => {
	const { give, rpc, written } = await rig();
	give([{ name: "first", call: whole("Rate limit of 100 a minute") }, { name: "second" }]);

	const reply = await rpc("tools/call", { name: "tavily_search" });

	expect(reply).toEqual({ jsonrpc: "2.0", id: 7, error: { code: -32029, message: "Rate limit of 100 a minute" } });
	expect(written()).not.toContain("marked");
});

test("a refusal wording in an error that names no request is read", async () => {
	const { give, search } = await rig();
	const call = whole("This request exceeds your plan's set usage limit.");
	give([{ name: "first", credits: 0, call }, { name: "second" }]);

	expect(await search()).toEqual(["answer from second"]);
});

test("an error that names another request answers nothing: the Hub says so at once, with the service's words", async () => {
	const { stand, give, send, written } = await rig();
	const wording = "This request exceeds your plan's set usage limit.";
	const body = untied(`${wording} Sent {key}`, 3);
	const [key] = give([{ name: "first", call: { status: 200, body, headers: json } }, { name: "second" }]);

	const reply = await send("tools/call", { name: "tavily_search" });

	// The words are told and not judged: no line of the Hub's, no mark, no repeat.
	const text = `tavily: the reply did not answer the request: ${wording} Sent [key]`;
	const result = { isError: true, content: [{ type: "text", text }] };
	expect(JSON.parse(reply.body)).toEqual({ jsonrpc: "2.0", id: 7, result });
	expect(reply.body).not.toContain(key);
	expect(stand.calls()).toEqual(["first"]);
	expect(written()).not.toContain("marked");
});

/** Errors short of what the protocol asks, each with what the app is to get. */
const malformed: [what: string, sent: string, code: number, message: string][] = [
	["only a text for an error", "{\"error\":\"overloaded\"}", -32000, "overloaded"],
	["no jsonrpc", "{\"id\":7,\"error\":{\"code\":-32029,\"message\":\"busy\"}}", -32029, "busy"],
	["no code", "{\"jsonrpc\":\"2.0\",\"id\":7,\"error\":{\"message\":\"busy\"}}", -32000, "busy"],
	[
		"a code that is no number",
		"{\"jsonrpc\":\"2.0\",\"id\":null,\"error\":{\"code\":\"E1\",\"message\":\"busy\"}}",
		-32000,
		"busy",
	],
	["no message", "{\"jsonrpc\":\"2.0\",\"id\":7,\"error\":{\"code\":503}}", 503, "{\"code\":503}"],
	["a list for an error", "{\"error\":[\"busy\"]}", -32000, "[\"busy\"]"],
];
/** A tool call, whose reply is judged, and a request whose reply is not. */
for (const method of ["tools/call", "resources/list"]) {
	for (const streams of [false, true]) {
		for (const [what, sent, code, message] of malformed) {
			const how = `${method}, ${streams ? "streamed" : "plain"}`;
			test(`an error with ${what} is made whole for the app: ${how}`, async () => {
				const { give, send } = await rig();
				const call = streams
					? streamed([progress, `event: message\ndata: ${sent}\n\n`])
					: { status: 200, body: sent, headers: json };
				give([{ name: "first", call }]);

				const { body } = await send(method, { name: "tavily_search" });

				const reply = streams ? lastMessage(body) : JSON.parse(body);
				expect(reply).toEqual({ jsonrpc: "2.0", id: 7, error: { code, message } });
			});
		}
	}
}

test("a malformed error that a repeat puts into a stream over HTTP is made whole too", async () => {
	const { give, send } = await rig();
	const refused = JSON.stringify({ jsonrpc: "2.0", id: 7, ...recorded.tavilySpent });
	const call = streamed([progress, `event: message\ndata: ${refused}\n\n`]);
	const second = { status: 500, body: "{\"id\":7,\"error\":\"overloaded\"}", headers: json };
	give([{ name: "first", credits: 0, call }, { name: "second", call: second }]);

	const { body } = await send("tools/call", { name: "tavily_search" });

	expect(lastMessage(body)).toEqual({ jsonrpc: "2.0", id: 7, error: { code: -32000, message: "overloaded" } });
});

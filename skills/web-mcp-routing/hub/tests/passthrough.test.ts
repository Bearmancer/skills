import { expect, test } from "bun:test";
import { rig } from "./harness";
import { TOOLS } from "./stand-in";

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
	give([{ name: "first", call: { status: 200, body, headers: { "content-type": "text/event-stream" } } }]);

	const reply = await send("tools/call", { name: "tavily_search" });

	expect(reply.body).toBe(
		"data: {\"jsonrpc\":\"2.0\",\"id\":7,\ndata: \"result\":{\"content\":[{\"type\":\"text\",\"text\":\"you sent [key]\"}]}}\n\n",
	);
});

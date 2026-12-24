// The verdict rows that hold for Tavily: 1 invalid, 4 exhausted by balance, 5 nearly empty, 7 not the key.
import { expect, test } from "bun:test";
import { rig } from "./harness";
import { type Account, ok, recorded, toolError } from "./stand-in";

/** A made-up key as Tavily was recorded to treat one: 401 on every MCP request and on the balance read. */
const madeUp = (name: string): Account => ({ name, door: recorded.madeUpKey, usage: 401 });
const spent = (name: string, credits = 0): Account => ({ name, credits, call: recorded.tavilySpent });
const spentText = (recorded.tavilySpent.result as { content: { text: string }[] }).content[0]!.text;
const timedOut = toolError("Search timed out");
const time = /\d{4}-\d\d-\d\dT[\d:.]+Z/g;

test("row 1: an invalid key is repeated on the next one, and named although the call worked", async () => {
	const { stand, give, search, written } = await rig();
	give([madeUp("first"), { name: "second" }]);

	expect(await search()).toEqual(["answer from second", "[Hub] tavily key L1 is invalid. Replace it."]);
	expect(await search()).toEqual(["answer from second"]);
	expect(stand.calls()).toEqual(["first", "second", "second"]);
	expect(written()).toContain("tavily key L1 marked invalid");
});

test("row 1 while connecting: tools are listed with the next key and the first call names the invalid one", async () => {
	const { give, rpc, search } = await rig();
	give([madeUp("first"), { name: "second" }]);

	expect((await rpc("initialize")).result.serverInfo).toBeDefined();
	expect((await rpc("tools/list")).result.tools).toHaveLength(5);
	expect(await search()).toEqual(["answer from second", "[Hub] tavily key L1 is invalid. Replace it."]);
	expect(await search()).toEqual(["answer from second"]);
});

test("row 1 with no other key: the service's text, then the Hub's lines, inside a tool error", async () => {
	const { give, send } = await rig();
	give([madeUp("first")]);

	const { status, body } = await send("tools/call", { name: "tavily_search" });

	expect(status).toBe(200);
	expect(JSON.parse(body).result).toEqual({
		isError: true,
		content: [
			{ type: "text", text: recorded.madeUpKey.body },
			{
				type: "text",
				text: "[Hub] tavily key L1 is invalid. Replace it.\n[Hub] no usable tavily key: L1 invalid.",
			},
		],
	});
});

test("row 1 wins over the refusal wording when the balance read rejects the key", async () => {
	const { give, search } = await rig();
	give([{ name: "first", usage: 401, call: recorded.tavilySpent }, { name: "second" }]);

	expect(await search()).toEqual(["answer from second", "[Hub] tavily key L1 is invalid. Replace it."]);
});

test("row 4: a call that spends the last credit and times out runs once, and the next call moves on", async () => {
	const { stand, give, call, search } = await rig();
	give([{ name: "first", credits: 0, call: timedOut }, { name: "second" }]);

	const { result } = await call();

	expect(result.isError).toBe(true);
	expect(result.content.map((c: { text: string }) => c.text)).toEqual([
		"Search timed out",
		"[Hub] tavily key L1 is exhausted; now on L2. This call may already have run: repeat it only if that is safe.",
	]);
	expect(stand.calls()).toEqual(["first"]);
	expect(await search()).toEqual(["answer from second"]);
});

test("row 4 with no other key says so", async () => {
	const { give, search } = await rig();
	give([{ name: "first", credits: 0, call: timedOut }]);

	expect(await search()).toEqual([
		"Search timed out",
		"[Hub] tavily key L1 is exhausted; no other key has more. This call may already have run: repeat it only if that is safe.",
	]);
});

test("row 4: the key's own spending limit counts, not only the plan's", async () => {
	const { give, search } = await rig();
	give([{ ...spent("first", 500), keyLimit: { limit: 100, used: 100 } }, { name: "second" }]);

	expect(await search()).toEqual(["answer from second"]);
});

test("every key exhausted: each is tried once, then the Hub says when each is tried again", async () => {
	const { stand, give, call, search } = await rig();
	give([spent("first"), spent("second"), spent("third")]);
	const none =
		"[Hub] no usable tavily key: L1 exhausted, tried again T; L2 exhausted, tried again T; L3 exhausted, tried again T.";

	const { result } = await call();

	expect(stand.calls()).toEqual(["first", "second", "third"]);
	expect(result.isError).toBe(true);
	expect(result.content[0].text).toBe(spentText);
	expect(result.content[1].text.replace(time, "T")).toBe(none);
	expect((await search()).map((text) => text.replace(time, "T"))).toEqual([none]);
	expect(stand.calls()).toHaveLength(3);
});

test("row 5: below two credits a key is nearly empty, not exhausted", async () => {
	const { give, search } = await rig();
	give([{ name: "first", credits: 1, call: timedOut }, { name: "second" }]);

	expect(await search()).toEqual([
		"Search timed out",
		"[Hub] tavily key L1 is nearly empty; now on L2. This call may already have run: repeat it only if that is safe.",
	]);
});

test("row 5: nearly empty keys are used last, the fullest first", async () => {
	const { stand, give, search } = await rig();
	const [, fuller] = give([spent("half", 0.5), spent("fuller", 1.5), spent("none")]);
	await search();
	expect(stand.calls()).toEqual(["half", "fuller", "none"]);

	delete stand.accounts.get(fuller!)!.call;

	expect(await search()).toEqual(["answer from fuller"]);
});

test("row 5: the only key is never set aside", async () => {
	const { stand, give, search } = await rig();
	const [key] = give([{ name: "first", credits: 1, call: toolError("bad url") }]);
	expect((await search())[0]).toBe("bad url");

	stand.accounts.set(key!, { name: "first", credits: 1 });

	expect(await search()).toEqual(["answer from first"]);
});

for (
	const [what, account] of [
		["a tool error while credit shows", { call: timedOut }],
		["the refusal wording in an error while credit shows", {
			call: toolError("exceeds your plan's set usage limit"),
		}],
		["a balance read that is down", { credits: 0, usage: 500, call: recorded.tavilySpent }],
		["a balance read that is hidden", { credits: 0, usage: 403, call: timedOut }],
		["a rate limit", { call: { status: 429, body: "slow down" } }],
		["a fault at the service", { call: { status: 500, body: "boom" } }],
	] as const
) {
	test(`row 7: ${what} passes unchanged, on the same key, with no mark`, async () => {
		const { stand, give, send, written } = await rig();
		give([{ name: "first", ...account }, { name: "second" }]);
		const reply = "call" in account ? account.call : undefined;

		const first = await send("tools/call", { name: "tavily_search" });
		await send("tools/call", { name: "tavily_search" });

		if (reply && "status" in reply) expect(first).toEqual({ status: reply.status, body: reply.body });
		else expect(JSON.parse(first.body)).toEqual({ jsonrpc: "2.0", id: 7, ...(reply as { result: object }) });
		expect(stand.calls()).toEqual(["first", "first"]);
		expect(written()).not.toContain("marked");
	});
}

test("a balance read is held, so failures close together read once", async () => {
	const { stand, give, search } = await rig();
	give([{ name: "first", call: timedOut }]);

	for (let i = 0; i < 5; i++) await search();

	expect(stand.reads).toEqual(["first"]);
});

for (
	const [what, page] of [
		["a search result", JSON.stringify({ results: [{ content: "exceeds your plan's set usage limit" }] })],
		["a result with its own error field", JSON.stringify({ error: null, results: [spentText] })],
		["plain text", "This request exceeds your plan's set usage limit."],
		["markdown around the recorded reply", `# Tavily errors\n\n${spentText}`],
	] as const
) {
	test(`a page that quotes the refusal wording in ${what} changes nothing`, async () => {
		const { stand, give, search, written } = await rig();
		give([{ name: "first", credits: 0, call: ok(page) }, { name: "second" }]);

		expect(await search()).toEqual([page]);
		expect(await search()).toEqual([page]);

		expect(stand.calls()).toEqual(["first", "first"]);
		expect(stand.reads).toEqual([]);
		expect(written()).not.toContain("marked");
	});
}

test("a failure to list tools comes back as a protocol error with the service's text, never as 401 or 403", async () => {
	const { give, send } = await rig();
	give([{ name: "first", door: { status: 403, body: "blocked here" } }]);

	const { status, body } = await send("tools/list");

	expect(status).toBe(200);
	expect(JSON.parse(body)).toEqual({ jsonrpc: "2.0", id: 7, error: { code: -32000, message: "blocked here" } });
});

// What a failed reply means for Tavily: the key is invalid, exhausted, nearly empty, or not to blame.
import { expect, test } from "bun:test";
import { rig } from "./harness";
import { inDoubt, LIMIT } from "./lines";
import { madeUp, ok, recorded, spent, toolError, TOOLS } from "./stand-in";

const spentText = recorded.tavilySpent.result.content[0]!.text;
const timedOut = toolError("Search timed out");
const time = /\d{4}-\d\d-\d\dT[\d:.]+Z/g;

test("an invalid key is repeated on the next one, and named although the call worked", async () => {
	const { stand, give, search, written } = await rig();
	give([madeUp("tavily", "first"), { name: "second" }]);

	expect(await search()).toEqual(["answer from second", "[Hub] tavily key L1 is invalid. Replace it."]);
	expect(await search()).toEqual(["answer from second"]);
	expect(stand.calls()).toEqual(["first", "second", "second"]);
	expect(written()).toContain("tavily key L1 marked invalid");
});

test("an invalid key while connecting: tools are listed with the next key and the first call names the invalid one", async () => {
	const { give, rpc, search } = await rig();
	give([madeUp("tavily", "first"), { name: "second" }]);

	expect((await rpc("initialize")).result.serverInfo).toBeDefined();
	expect((await rpc("tools/list")).result.tools).toHaveLength(5);
	expect(await search()).toEqual(["answer from second", "[Hub] tavily key L1 is invalid. Replace it."]);
	expect(await search()).toEqual(["answer from second"]);
});

test("an invalid key with no other: the service's text, then the Hub's lines, inside a tool error", async () => {
	const { give, send } = await rig();
	give([madeUp("tavily", "first")]);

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

test("invalid wins over the refusal wording when the balance read rejects the key", async () => {
	const { give, search } = await rig();
	give([{ name: "first", usage: 401, call: recorded.tavilySpent }, { name: "second" }]);

	expect(await search()).toEqual(["answer from second", "[Hub] tavily key L1 is invalid. Replace it."]);
});

test("exhausted: a call that spends the last credit and times out runs once, and the next call moves on", async () => {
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

test("exhausted with no other key says so", async () => {
	const { give, search } = await rig();
	give([{ name: "first", credits: 0, call: timedOut }]);

	expect(await search()).toEqual([
		"Search timed out",
		"[Hub] tavily key L1 is exhausted; no other key has more. This call may already have run: repeat it only if that is safe.",
	]);
});

test("exhausted: the key's own spending limit counts, not only the plan's", async () => {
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

test("nearly empty: below two credits a key is nearly empty, not exhausted", async () => {
	const { give, search } = await rig();
	give([{ name: "first", credits: 1, call: timedOut }, { name: "second" }]);

	expect(await search()).toEqual([
		"Search timed out",
		"[Hub] tavily key L1 is nearly empty; now on L2. This call may already have run: repeat it only if that is safe.",
	]);
});

test("nearly empty: nearly empty keys are used last, the fullest first", async () => {
	const { stand, give, search } = await rig();
	const [, fuller] = give([spent("half", 0.5), spent("fuller", 1.5), spent("none")]);
	await search();
	expect(stand.calls()).toEqual(["half", "fuller", "none"]);

	delete stand.accounts.get(fuller!)!.call;

	expect(await search()).toEqual(["answer from fuller"]);
});

test("nearly empty: the only key is never set aside", async () => {
	const { stand, give, search } = await rig();
	const [key] = give([{ name: "first", credits: 1, call: toolError("bad url") }]);
	expect((await search())[0]).toBe("bad url");

	stand.accounts.set(key!, { name: "first", credits: 1 });

	expect(await search()).toEqual(["answer from first"]);
});

for (
	const [what, account] of [
		["a tool error while credit shows", { call: timedOut }],
		["a balance read that is down", { credits: 0, usage: 500, call: recorded.tavilySpent }],
		["a rate limit", { call: { status: 429, body: "slow down" } }],
		["a fault at the service", { call: { status: 500, body: "boom" } }],
	] as const
) {
	test(`not the key: ${what} passes unchanged, on the same key, with no mark`, async () => {
		const { stand, give, send, written } = await rig();
		give([{ name: "first", ...account }, { name: "second" }]);
		const reply = "call" in account ? account.call : undefined;

		const first = await send("tools/call", { name: "tavily_search" });
		await send("tools/call", { name: "tavily_search" });

		if (reply && "status" in reply) expect<unknown>([first.status, first.body]).toEqual([reply.status, reply.body]);
		else expect(JSON.parse(first.body)).toEqual({ jsonrpc: "2.0", id: 7, ...reply });
		expect(stand.calls()).toEqual(["first", "first"]);
		expect(written()).not.toContain("marked");
	});
}

test("the refusal wording in an error while credit shows is in doubt, not exhausted", async () => {
	const { give, search, written } = await rig();
	const wording = "exceeds your plan's set usage limit";
	give([{ name: "first", call: toolError(wording) }, { name: "second" }]);

	expect(await search()).toEqual([wording, inDoubt("tavily", LIMIT)]);
	expect(written()).not.toContain("marked");
});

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

test("a refused call is never told it may have run", async () => {
	const { give, search } = await rig();
	give([spent("low", 1), spent("empty")]);

	const lines = (await search())[1]!;

	expect(lines).not.toContain("may already have run");
	expect(lines.replace(time, "T")).toBe(
		"[Hub] no usable tavily key: L1 nearly empty, tried again T; L2 exhausted, tried again T.",
	);
});

test("with only nearly empty keys, an error does not move work off the fullest one", async () => {
	const { stand, give, search } = await rig();
	const [fuller, half] = give([spent("fuller", 1.5), spent("half", 0.5)]);
	await search();
	stand.accounts.set(fuller!, { name: "fuller", credits: 1.5, call: toolError("bad url") });
	stand.accounts.set(half!, { name: "half", credits: 0.5 });

	const lines = await search();
	await search();

	expect(lines[1]).toContain("L1 is nearly empty; no other key has more.");
	expect(stand.calls().slice(-2)).toEqual(["fuller", "fuller"]);
});

test("tools are still listed with a marked key when the key in use turns out to be invalid", async () => {
	const { stand, give, search, rpc } = await rig();
	const [, second] = give([spent("first"), { name: "second" }]);
	await search();
	stand.accounts.set(second!, madeUp("tavily", "second"));

	expect((await rpc("tools/list")).result.tools).toHaveLength(TOOLS.length);
});

const refusalAsError =
	"{\"jsonrpc\":\"2.0\",\"id\":7,\"error\":{\"code\":-32000,\"message\":\"exceeds your plan's set usage limit\"}}";
for (
	const [what, door] of [
		["an HTTP 500", { status: 500, body: "boom" }],
		["a protocol error", { status: 200, body: refusalAsError, headers: { "content-type": "application/json" } }],
		["a cut connection", { status: 200, body: ["{"], drop: true }],
	] as const
) {
	test(`listing that meets ${what} on an empty key is repeated on the next one`, async () => {
		const { give, rpc } = await rig();
		give([{ name: "first", credits: 0, door }, { name: "second" }]);

		expect((await rpc("tools/list")).result?.tools).toHaveLength(TOOLS.length);
	});
}

for (
	const [what, content] of [
		["a second block", [{ type: "text", text: spentText }, { type: "text", text: "a result" }]],
		["a field beside the error", [{
			type: "text",
			text: JSON.stringify({ ...JSON.parse(spentText), results: ["a result"] }),
		}]],
		["an object beside the error", [{
			type: "text",
			text: JSON.stringify({ ...JSON.parse(spentText), results: { first: "a result" } }),
		}]],
	] as const
) {
	for (const stream of [false, true]) {
		const how = stream ? "streamed" : "plain";
		test(`a reply that holds a result in ${what} neither marks nor repeats, ${how}`, async () => {
			const { stand, give, call, written } = await rig();
			stand.state.stream = stream;
			give([{ name: "first", credits: 0, call: { result: { content } } }, { name: "second" }]);

			expect((await call()).result).toEqual({ content });
			expect(stand.calls()).toEqual(["first"]);
			expect(written()).not.toContain("marked");
		});
	}
}

for (
	const [what, accounts, each] of [
		["the only key", [spent("low", 1)], "L1 nearly empty, tried again T"],
		[
			"every key",
			[spent("fuller", 1.5), spent("half", 0.5)],
			"L1 nearly empty, tried again T; L2 nearly empty, tried again T",
		],
	] as const
) {
	test(`a call refused by ${what}, nearly empty, is told there is no usable key`, async () => {
		const { give, search } = await rig();
		give([...accounts]);

		expect((await search())[1]!.replace(time, "T")).toBe(`[Hub] no usable tavily key: ${each}.`);
	});
}

for (const [what, content] of [["a string", "plain words"], ["a null block", [null]]] as const) {
	test(`a success whose content is ${what} passes as it is`, async () => {
		const { give, call } = await rig();
		give([{ name: "first", call: { result: { content } } }]);

		expect((await call()).result).toEqual({ content });
	});
}

for (const [what, limit] of [["missing", undefined], ["null", null]] as const) {
	test(`a ${what} amount in a balance read is unreadable, never 0`, async () => {
		const { give, search, written } = await rig();
		const report = { account: { plan_usage: 5, plan_limit: limit } };
		give([{ name: "first", report, call: toolError("bad url") }, { name: "second" }]);

		expect(await search()).toEqual(["bad url"]);
		expect(written()).not.toContain("marked");
	});
}

test("the same verdict again does not push a mark back", async () => {
	const { give, search } = await rig();
	give([spent("low", 1)]);
	const first = await search();
	await Bun.sleep(20);

	expect((await search())[1]).toBe(first[1]!);
});

for (const status of [403, 429]) {
	test(`an HTTP ${status} is a refusal: on an empty key the call is repeated`, async () => {
		const { give, search } = await rig();
		give([{ name: "first", credits: 0, call: { status, body: "not now" } }, { name: "second" }]);

		expect(await search()).toEqual(["answer from second"]);
	});
}

for (
	const [what, account] of [
		["no dollars and its free credits unreadable", { credits: 0, usage: [undefined, 500] as number[] }],
		["no free credits and 0.02 dollars", { credits: 0.02, free: 0 }],
	] as const
) {
	test(`brightdata: a key with ${what} is not marked`, async () => {
		const { give, search, written } = await rig({ service: "brightdata", settings: { watchMs: undefined } });
		give([{ name: "first", ...account, call: timedOut }, { name: "second" }]);

		expect(await search()).toEqual(["Search timed out"]);
		expect(written()).not.toContain("marked");
	});
}

test("a balance read is held for seconds where the service names no time of its own", async () => {
	const { stand, give, search } = await rig({ service: "zenrows" });
	give([{ name: "first", call: timedOut }]);

	await search();
	await Bun.sleep(1500);
	await search();

	expect(stand.reads).toEqual(["first"]);
});

test("a failed initialize is judged, and repeated on the next key", async () => {
	const { give, rpc, written } = await rig();
	give([{ name: "first", credits: 0, door: { status: 500, body: "boom" } }, { name: "second" }]);

	expect((await rpc("initialize")).result.serverInfo).toBeDefined();
	expect(written()).toContain("tavily key L1 marked exhausted");
});

// The edges between the rules: refusals a service words in other ways, verdicts that meet in one call, work that runs at
// the same time, and a keys file that breaks under a call.
import { expect, test } from "bun:test";
import { rmSync, utimesSync, writeFileSync } from "node:fs";
import { rig } from "./harness";
import { inDoubt, invalid, LIMIT, mayHaveRun, noUsable, timeless } from "./lines";
import { documented, madeUp, progress, recorded, type Reply, spent, streamed, toolError, TOOLS } from "./stand-in";

/** ZenRows's other refusals with HTTP 402, as its error-code page names them. */
const worded = (code: string) => toolError(`Zenrows error 402: ... ${code} ...`);
for (const code of ["AUTH005", "AUTH010", "AUTH011", "AUTH012", "payment_required", "api_key_cap_reached"]) {
	test(`zenrows: ${code} on an empty key is a refusal, so the call is repeated`, async () => {
		const { give, search } = await rig({ service: "zenrows" });
		give([{ name: "first", credits: 0, call: worded(code) }, { name: "second" }]);

		expect(await search()).toEqual(["answer from second"]);
	});
}

test("zenrows: a key's credit cap on a batch tool, with credit showing, is in doubt", async () => {
	const { give, search } = await rig({ service: "zenrows" });
	give([{ name: "first", call: worded("api_key_cap_reached") }, { name: "second" }]);

	expect((await search()).at(-1)).toBe(inDoubt("zenrows", LIMIT));
});

test("an invalid key found after a refusal, with none left, is told there is no usable key", async () => {
	const { give, search } = await rig({ service: "zenrows" });
	give([{ name: "first", credits: 1, call: documented.zenrowsSpent }, madeUp("zenrows", "second")]);

	const none = noUsable("zenrows", "L1 nearly empty, tried again T", "L2 invalid");

	expect(timeless((await search()).at(-1)!)).toBe(`${invalid("zenrows", "L2")}\n${none}`);
});

test("calls that meet every key invalid at once all wait for the one check", async () => {
	const { stand, give, search } = await rig({ settings: { holdMs: 0 } });
	const keys = give([madeUp("tavily", "first"), madeUp("tavily", "second")]);
	await search();
	stand.accounts.set(keys[0]!, { name: "first", readMs: 100 });
	stand.accounts.set(keys[1]!, { name: "second", readMs: 100 });

	const answers = await Promise.all([search(), search(), search()]);

	for (const answer of answers) expect(answer[0]).toStartWith("answer from ");
});

test("a keys file that breaks under a call keeps the service's text and the warning that it may have run", async () => {
	const { stand, give, search, keysFile } = await rig();
	give([{ name: "first", credits: 0, slow: 300, call: toolError("boom") }, { name: "second" }]);

	const answer = search();
	while (!stand.calls().length) await Bun.sleep(10);
	rmSync(keysFile());

	expect(await answer).toEqual([
		"boom",
		`${mayHaveRun("tavily", "exhausted")}\n[Hub] tavily is stopped: cannot read ${keysFile()}.`,
	]);
});

for (const [first, second] of [["asleep", "exhausted"], ["exhausted", "asleep"]] as const) {
	test(`one key ${first} and the next ${second}: no usable key, whichever comes first`, async () => {
		const { give, search } = await rig({ service: "brightdata" });
		const account = {
			asleep: { call: recorded.asleep },
			exhausted: { credits: 0, free: 0, call: documented.brightdataLimit },
		};
		give([{ name: "first", ...account[first] }, { name: "second", ...account[second] }]);

		const label = first === "exhausted" ? "L1" : "L2";

		expect(timeless((await search()).at(-1)!)).toBe(noUsable("brightdata", `${label} exhausted, tried again T`));
	});
}

test("a key that gives no reply after an asleep one does not become the key in use", async () => {
	const { stand, give, search } = await rig({ service: "brightdata", settings: { watchMs: undefined } });
	const cut = { status: 200, body: ["{"], drop: true };
	const keys = give([{ name: "first", call: recorded.asleep }, { name: "second", call: cut }]);
	await search();
	stand.accounts.set(keys[0]!, { name: "first" });
	stand.accounts.set(keys[1]!, { name: "second" });

	expect(await search()).toEqual(["answer from first"]);
});

test("a result in structuredContent beside a refusal neither marks nor repeats", async () => {
	const result = {
		isError: true,
		content: [{ type: "text", text: "Insufficient credits" }],
		structuredContent: { error: "insufficient_credits", data: [{ url: "https://example.com" }] },
	};
	const { stand, give, call } = await rig({ service: "firecrawl" });
	give([{ name: "first", call: { result } }, { name: "second" }]);

	expect((await call()).result).toEqual(result);
	expect(stand.calls()).toEqual(["first"]);
});

for (const [what, then] of [["a later balance read", "call"], ["check now", "check"]] as const) {
	test(`an invalid mark is cleared by ${what} that knows the key and hides the figure`, async () => {
		const env = { HUB_MARK_MS: "300" };
		const { stand, give, search, http, written } = await rig({ env, settings: { holdMs: 0 } });
		const [first] = give([madeUp("tavily"), { name: "second" }]);
		await search();
		stand.accounts.set(first!, { name: "first", usage: 403 });

		if (then === "check") await http("/check/tavily", { method: "POST" });
		else {
			await Bun.sleep(350);
			await search();
		}

		expect(written()).toContain("tavily key L1 unmarked");
	});
}

test("a listing that brings no tools gets the last list", async () => {
	const { stand, give, rpc } = await rig();
	const [key] = give([{ name: "first" }]);
	await rpc("tools/list");
	stand.accounts.set(key!, { name: "first", tools: [] });

	expect((await rpc("tools/list")).result.tools).toHaveLength(TOOLS.length);
});

test("after the first key, the balances listing needs are read at the same time", async () => {
	const { stand, give, rpc } = await rig();
	give(["a", "b", "c", "d", "e"].map((name) => ({ name, usage: 500, readMs: 50 })));

	await rpc("tools/list");

	expect(stand.reads.toSorted()).toEqual(["a", "b", "c", "d", "e"]);
	expect(stand.mostReads).toBe(4);
});

test("firecrawl: an empty balance does not mark a key whose failure is not its own refusal", async () => {
	const { stand, give, search, written } = await rig({ service: "firecrawl" });
	give([{ name: "first", credits: 0, call: toolError("Search timed out") }, { name: "second" }]);

	expect(await search()).toEqual(["Search timed out"]);
	expect(await search()).toEqual(["Search timed out"]);
	expect(stand.calls()).toEqual(["first", "first"]);
	expect(written()).not.toContain("marked");
});

test("a stream that ends without an answer is a lost reply: answered, and judged", async () => {
	const { give, search } = await rig();
	give([{ name: "first", credits: 0, call: streamed([progress]) }, { name: "second" }]);

	const [text, line] = await search();

	expect(text).toBe("tavily: the stream ended without an answer");
	expect(line).toBe(mayHaveRun("tavily", "exhausted"));
});

test("an event the stream never finished does not spoil the answer that stands in for it", async () => {
	const { give, search } = await rig();
	give([{ name: "first", call: streamed([progress, "data: {\"jsonrpc\""]) }]);

	expect(await search()).toEqual(["tavily: the stream ended without an answer"]);
});

test("a stream the app can resume is left as it ends", async () => {
	const { stand, give, send, written } = await rig();
	const events = `id: 7\n${progress}`;
	give([{ name: "first", credits: 0, call: streamed([events]) }, { name: "second" }]);

	expect((await send("tools/call", { name: "tavily_search" })).body).toBe(events);
	expect(stand.reads).toEqual([]);
	expect(written()).not.toContain("marked");
});

for (const [how, call] of [["ends", streamed([progress])], ["is cut", streamed([progress], true)]] as const) {
	test(`a stream that ${how} on an invalid key is repeated on the next one`, async () => {
		const { give, search } = await rig();
		give([{ name: "first", usage: 401, call }, { name: "second" }]);

		expect(await search()).toEqual(["answer from second", invalid("tavily")]);
	});
}

test("an error body cut off midway keeps its HTTP status", async () => {
	const { give, search, written } = await rig({ service: "firecrawl" });
	give([{ name: "first", call: { status: 402, body: ["{"], drop: true } }, { name: "second" }]);

	expect(await search()).toEqual(["answer from second"]);
	expect(written()).toContain("firecrawl key L1 marked exhausted");
});

test("a key written in quotes is used without them, and is scrubbed however it is quoted back", async () => {
	const { stand, give, search, keysFile } = await rig();
	const [first, second] = give([{ name: "first" }, { name: "second" }]);
	const echo = toolError(JSON.stringify({ request: JSON.stringify({ key: first }) }));
	// A service that takes the key with or without its quotes, and quotes back the bare one.
	for (const written of [first!, `"${first}"`]) stand.accounts.set(written, { name: "first", call: echo });
	writeFileSync(keysFile(), `L1="${first}"\nL2='${second}'\n`);

	const [text] = await search();

	expect(text).not.toContain(first!);
	expect(stand.requests.at(-1)!.headers.get("authorization")).toBe(`Bearer ${first}`);
});

test("a JSON-RPC error that is a plain string is read like any other", async () => {
	const { give, rpc } = await rig();
	const call = { error: "boom" } as unknown as Reply;
	give([{ name: "first", credits: 0, call }, { name: "second" }]);

	const reply = await rpc("tools/call", { name: "tavily_search" });

	expect(reply.error).toEqual({ code: -32000, message: `boom\n${mayHaveRun("tavily", "exhausted")}` });
});

for (
	const [what, unfit] of [
		["a NUL", "made\0up"],
		["a wide character", "made\u20acup"],
		[
			"an unmatched quote",
			"\"made-up",
		],
		["a quote after it", "made-up\""],
		["a quote before its end", "made-up\";"],
		["nothing but a comment", " # made nothing"],
	] as const
) {
	test(`a key with ${what}, which cannot be sent, is passed over and never printed`, async () => {
		const { give, search, keysFile, seen, written } = await rig();
		const [, second] = give([{ name: "first" }, { name: "second" }]);
		writeFileSync(keysFile(), `L1=${unfit}\nL2=${second}\n`);

		expect(await search()).toEqual(["answer from second"]);
		expect(seen.join("") + written()).not.toContain("made");
	});
}

test("a keys file half saved while a call runs does not hide the next key", async () => {
	const { stand, give, search, keysFile } = await rig();
	const [first, second] = give([{ ...spent("first"), slow: 300 }, { name: "second" }]);

	const answer = search();
	while (!stand.calls().length) await Bun.sleep(10);
	writeFileSync(keysFile(), `L1=${first}\n`);
	await Bun.sleep(600);
	writeFileSync(keysFile(), `L1=${first}\nL2=${second}\n`);

	expect(await answer).toEqual(["answer from second"]);
});

test("a keys file half saved as a call begins does not hide the next key", async () => {
	const { give, search, keysFile } = await rig();
	const [first, second] = give([spent("first"), { name: "second" }]);
	writeFileSync(keysFile(), `L1=${first}\n`);
	// A file at rest: the call that spends the first key waits for no second read of it.
	const saved = new Date(Date.now() - 60_000);
	utimesSync(keysFile(), saved, saved);
	await search();
	writeFileSync(keysFile(), `L1=${first}\n`);

	const answer = search();
	await Bun.sleep(300);
	writeFileSync(keysFile(), `L1=${first}\nL2=${second}\n`);

	expect(await answer).toEqual(["answer from second"]);
});

test("a key in doubt yields to the nearly empty keys, the fullest first, and comes after them", async () => {
	const { stand, give, search, http, restart } = await rig({ settings: { holdMs: 0 } });
	const low = { name: "low", credits: 1 };
	const fuller = { name: "fuller", credits: 1.5 };
	const [doubted, second, third] = give([{ name: "doubted", call: recorded.tavilySpent }, low, fuller]);
	await http("/check/tavily", { method: "POST" });

	expect((await search()).at(-1)).toBe(inDoubt("tavily", LIMIT, "Now on L3"));
	await restart();
	expect(await search()).toEqual(["answer from fuller"]);

	stand.accounts.set(doubted!, { name: "doubted" });
	stand.accounts.set(third!, spent("fuller"));
	expect(await search()).toEqual(["answer from low"]);
	stand.accounts.set(second!, spent("low"));
	expect(await search()).toEqual(["answer from doubted"]);
});

for (const [free, marked] of [[100, false], [3, true]] as const) {
	test(`brightdata: a balance below zero with ${free} free credits left is not exhausted, and stays in use`, async () => {
		const { stand, give, search, written } = await rig({ service: "brightdata" });
		give([{ name: "first", credits: -0.5, free }]);

		expect(await search()).toEqual(["answer from first"]);
		while (!stand.reads.length) await Bun.sleep(10);
		await Bun.sleep(100);

		expect(await search()).toEqual(["answer from first"]);
		expect(written()).not.toContain("marked exhausted");
		expect(written().includes("marked nearly empty")).toBe(marked);
	});
}

for (
	const [how, line] of [
		["with spaces inside its quotes", (key: string) => `" ${key} "`],
		["in quotes with a comment after them", (key: string) => `"${key}" # spare`],
		["bare with a comment after it", (key: string) => `${key} # spare`],
	] as const
) {
	test(`a key written ${how} is sent and scrubbed as the key alone`, async () => {
		const { stand, give, search, keysFile } = await rig();
		const [first] = give([{ name: "first" }]);
		stand.accounts.set(first!, { name: "first", call: toolError(JSON.stringify({ sent: JSON.stringify(first) })) });
		writeFileSync(keysFile(), `L1=${line(first!)}\n`);

		const [text] = await search();

		expect(text).not.toContain(first!);
		expect(stand.requests.at(-1)!.headers.get("authorization")).toBe(`Bearer ${first}`);
	});
}

test("a key that begins like another sent before it is scrubbed whole", async () => {
	const { stand, give, search, keysFile } = await rig();
	const [first] = give([{ name: "first" }]);
	stand.accounts.set(first!, { name: "first", call: toolError(`you sent ${first}`) });
	// What a half-saved file can leave: the start of a key, then the key.
	writeFileSync(keysFile(), `L1=${first!.slice(0, -6)}\nL2=${first}\n`);

	expect(await search()).toEqual(["you sent [key]", invalid("tavily")]);
});

const lateAnswer = JSON.stringify({ jsonrpc: "2.0", id: 7, result: { content: [{ type: "text", text: "late" }] } });

test("an answer in an event the stream never finished is passed on finished, so that the app reads it", async () => {
	const { give, send } = await rig();
	give([{ name: "first", call: streamed([progress, `data: ${lateAnswer}`]) }]);

	expect((await send("tools/call", { name: "tavily_search" })).body).toBe(`${progress}data: ${lateAnswer}\n\n`);
});

for (
	const [what, event] of [["in an unfinished event", "id: 7\n"], ["that is empty", "id:\n\n"], [
		"that an empty one took back",
		"id: 7\n\nid:\n\n",
	]] as const
) {
	test(`an event number ${what} does not let the app resume, so the call is answered`, async () => {
		const { give, search } = await rig();
		give([{ name: "first", call: streamed([progress, event]) }]);

		expect(await search()).toEqual(["tavily: the stream ended without an answer"]);
	});
}

test("a plain-string error that is not the key's fault reaches the app as an object", async () => {
	const { give, rpc } = await rig();
	give([{ name: "first", call: { error: "boom" } as unknown as Reply }]);

	expect((await rpc("tools/call", { name: "tavily_search" })).error).toEqual({ code: -32000, message: "boom" });
});

test("a doubt about a key ends when the key is marked", async () => {
	const { stand, give, search, http } = await rig({ settings: { holdMs: 0 } });
	const [doubted] = give([{ name: "doubted", call: recorded.tavilySpent }, { name: "low", credits: 1 }]);
	const check = () => http("/check/tavily", { method: "POST" });
	await check();
	await search();

	stand.accounts.set(doubted!, { name: "doubted", credits: 0 });
	await check();
	stand.accounts.set(doubted!, { name: "doubted" });
	await check();

	expect(await search()).toEqual(["answer from doubted"]);
});

test("a key in doubt that was taken out of the file during its call still says which key comes next", async () => {
	const { stand, give, search, keysFile } = await rig();
	const [, second] = give([{ name: "first", slow: 300, call: recorded.tavilySpent }, { name: "second" }]);

	const reply = search();
	while (!stand.calls().length) await Bun.sleep(10);
	writeFileSync(keysFile(), `L2=${second}\n`);

	expect((await reply).at(-1)).toBe(inDoubt("tavily", LIMIT, "Now on L2"));
});

for (
	const [what, sent] of [["an empty body", ""], [
		"a body that answers another request",
		"{\"jsonrpc\":\"2.0\",\"id\":8,\"result\":{}}",
	]] as const
) {
	test(`a success with ${what} is a lost reply: answered, and judged`, async () => {
		const { give, search } = await rig();
		const call = { status: 200, body: sent, headers: { "content-type": "application/json" } };
		give([{ name: "first", credits: 0, call }, { name: "second" }]);

		expect(await search()).toEqual([
			"tavily: the reply did not answer the request",
			mayHaveRun("tavily", "exhausted"),
		]);
	});
}

test("a no usable key line with no key to name says there is none left to try", async () => {
	const env = { HUB_MARK_MS: "300" };
	const settings = { watchMs: undefined, holdMs: 0 };
	const { stand, give, search, http, keysFile } = await rig({ service: "brightdata", env, settings });
	const [first, second] = give([{ name: "first", slow: 400, call: recorded.asleep }, {
		name: "second",
		credits: 0,
		free: 0,
	}]);
	await http("/check/brightdata", { method: "POST" });
	stand.accounts.set(second!, { name: "second", readMs: 500 });
	const read = stand.reads.length;

	const answer = search();
	// The second key's mark has run out: while its balance is read, it leaves the file.
	while (!stand.reads.slice(read).includes("second")) await Bun.sleep(10);
	writeFileSync(keysFile(), `L1=${first}\n`);

	expect((await answer).at(-1)).toBe("[Hub] no usable brightdata key: none is left to try.");
});

test("a fault of the Hub's own is logged and passed back, and no key is judged for it", async () => {
	const settings = { refusals: [{ pattern: "(", at: "error", means: "limit" }] };
	const { stand, give, search, written } = await rig({ settings });
	give([{ name: "first", credits: 0, call: toolError("Search timed out") }, { name: "second" }]);

	const [text] = await search();

	expect(text).toStartWith("tavily: ");
	expect(written()).toContain("the Hub failed: tavily: ");
	expect(written()).not.toContain("marked");
	expect(stand.calls()).toEqual(["first"]);
});

test("a result that is no object still carries the Hub's lines", async () => {
	const { give, call } = await rig();
	const plain = { result: "plain" } as unknown as Reply;
	give([madeUp("tavily"), { name: "second", call: plain }]);

	expect((await call()).result).toEqual({
		content: [{ type: "text", text: "plain" }, { type: "text", text: invalid("tavily") }],
	});
});

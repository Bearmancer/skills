// The edges between the rules: refusals a service words in other ways, verdicts that meet in one call, work that runs at
// the same time, and a keys file that breaks under a call.
import { expect, test } from "bun:test";
import { rmSync } from "node:fs";
import { rig } from "./harness";
import { inDoubt, invalid, LIMIT, mayHaveRun, noUsable, timeless } from "./lines";
import { documented, madeUp, recorded, toolError, TOOLS } from "./stand-in";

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

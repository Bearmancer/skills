// Listing tools: with a key the balance has just accepted, never from an invalid key's short list, also when every key is
// marked, and from the last list when no key can list them.
import { expect, test } from "bun:test";
import { rig } from "./harness";
import { invalid, noUsable, unlisted } from "./lines";
import { documented, madeUp, recorded, TOOLS } from "./stand-in";

const names = (reply: any) => reply.result.tools.map((tool: { name: string }) => tool.name);

test("a key with a short list, its balance read rejected, is never listed from", async () => {
	const { stand, give, rpc, search } = await rig({ service: "firecrawl" });
	give([madeUp("firecrawl"), { name: "second" }]);

	expect(names(await rpc("tools/list"))).toEqual(TOOLS);
	expect(stand.requests.map((r) => r.account)).toEqual(["second"]);
	expect(await search()).toEqual(["answer from second", invalid("firecrawl")]);
});

test("exa lists with any key not marked invalid", async () => {
	const { stand, give, rpc, search } = await rig({ service: "exa" });
	give([madeUp("exa"), { name: "second" }]);
	await search();

	expect(names(await rpc("tools/list"))).toEqual(TOOLS);
	expect(stand.requests.at(-1)!.account).toBe("second");
	expect(stand.reads).toEqual([]);
});

for (
	const [service, spent] of [
		["tavily", { credits: 0, call: recorded.tavilySpent }],
		["firecrawl", { call: documented.firecrawlSpent }],
		["exa", { call: documented.exaSpent }],
		["brightdata", { credits: 0, free: 0, call: documented.brightdataLimit }],
		["apify", { credits: 0, call: documented.apifyLimit }],
		["zenrows", { credits: 0, call: documented.zenrowsSpent }],
	] as const
) {
	test(`${service}: tools are still listed when every key is marked`, async () => {
		const { give, rpc, search, written } = await rig({ service });
		give([{ name: "first", ...spent }, { name: "second", ...spent }]);
		await search();
		expect(written()).toContain(`${service} key L2 marked`);

		expect(names(await rpc("tools/list"))).toEqual(TOOLS);
		expect((await rpc("initialize")).result.serverInfo).toBeDefined();
	});
}

for (const stream of [false, true]) {
	const how = stream ? "streamed" : "plain";
	test(`when no key can list them, the last list is served (${how}), also after a restart`, async () => {
		const { stand, give, rpc, restart, written } = await rig({ service: "firecrawl", settings: { holdMs: 0 } });
		stand.state.stream = stream;
		const [key] = give([{ name: "first" }]);
		expect(names(await rpc("tools/list"))).toEqual(TOOLS);
		stand.accounts.set(key!, madeUp("firecrawl"));

		expect(names(await rpc("tools/list"))).toEqual(TOOLS);
		await restart();
		expect(names(await rpc("tools/list"))).toEqual(TOOLS);
		expect(written()).toContain("firecrawl key L1 marked invalid");
		expect(written()).not.toContain(key!);
	});
}

test("when the listing itself fails, the last list is served", async () => {
	const { stand, give, rpc } = await rig();
	const [key] = give([{ name: "first" }]);
	await rpc("tools/list");
	stand.accounts.set(key!, { name: "first", door: { status: 500, body: "boom" } });

	expect(names(await rpc("tools/list"))).toEqual(TOOLS);
});

test("with no last list and no key accepted, listing says why, and nothing is listed from an unproven key", async () => {
	const { stand, give, rpc } = await rig();
	give([{ name: "first", usage: 500 }]);

	const reply = await rpc("tools/list");

	expect(reply.error.message).toBe(unlisted("tavily"));
	expect(stand.requests).toEqual([]);
});

test("a key whose balance read is hidden is one the service knows, and lists", async () => {
	const { give, rpc } = await rig();
	give([{ name: "first", usage: 403 }]);

	expect(names(await rpc("tools/list"))).toEqual(TOOLS);
});

test("listing does not move the key in use", async () => {
	const { stand, give, rpc, search } = await rig({ settings: { holdMs: 0 } });
	const [first] = give([{ name: "first" }, { name: "second" }]);
	await search();
	stand.accounts.set(first!, { name: "first", usage: 500 });
	await rpc("tools/list");
	stand.accounts.set(first!, { name: "first" });

	expect(stand.requests.at(-1)!.account).toBe("second");
	expect(await search()).toEqual(["answer from first"]);
});

for (
	const [what, second, line] of [
		["one key is invalid and the other's read is down", { name: "second", usage: 500 }, unlisted("tavily")],
		["every key is invalid", madeUp("tavily", "second"), noUsable("tavily", "L1 invalid", "L2 invalid")],
	] as const
) {
	test(`with no last list, when ${what} the listing says so`, async () => {
		const { give, rpc } = await rig();
		give([madeUp("tavily"), second]);

		expect((await rpc("tools/list")).error.message).toBe(line);
	});
}

test("a page asked for by a name of JavaScript's own is not taken for a saved list", async () => {
	const { stand, give, rpc, send } = await rig();
	const [key] = give([{ name: "first" }]);
	await rpc("tools/list");
	stand.accounts.set(key!, { name: "first", door: { status: 500, body: "boom" } });

	expect((await send("tools/list", { cursor: "constructor" })).body).toBe("boom");
});

test("when the first page changes, the other saved pages go", async () => {
	const { stand, give, rpc, send } = await rig();
	const [key] = give([{ name: "first" }]);
	await rpc("tools/list");
	await rpc("tools/list", { cursor: "p2" });
	stand.accounts.set(key!, { name: "first", tools: ["tavily_search"] });
	await rpc("tools/list");
	stand.accounts.set(key!, { name: "first", door: { status: 500, body: "boom" } });

	expect((await send("tools/list", { cursor: "p2" })).body).toBe("boom");
	expect(names(await rpc("tools/list"))).toEqual(["tavily_search"]);
});

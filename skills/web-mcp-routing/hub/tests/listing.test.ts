// Listing tools: with a key the balance has just accepted, never from an invalid key's short list, also when every key is
// marked, and from the last list when no key can list them.
import { expect, test } from "bun:test";
import { rig } from "./harness";
import { invalid } from "./lines";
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

	expect(reply.error.message).toBe("tavily: no key's balance read was accepted, so its tools cannot be listed");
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

// "Check now", which the owner runs as `POST /check` or `POST /check/<service>`: read every key's balance, correct the
// marks, and show each key's label, fingerprint, mark and balance, and which is in use.
import { expect, test } from "bun:test";
import { rmSync } from "node:fs";
import { rig } from "./harness";
import { invalid } from "./lines";
import { documented, madeUp, recorded, spent } from "./stand-in";

const fingerprint = (key: string) => new Bun.CryptoHasher("sha256").update(key).digest("hex").slice(0, 12);
const anyTime = expect.stringMatching(/^\d{4}-\d\d-\d\dT[\d:.]+Z$/);

async function checking(service: string, settings?: Record<string, unknown>) {
	const it = await rig({ service, settings });
	const check = async (path = `/check/${service}`) => JSON.parse((await it.http(path, { method: "POST" })).body);
	return { ...it, check };
}

test("it shows every key's label, fingerprint, mark and balance, and which is in use", async () => {
	const { give, check, seen } = await checking("tavily");
	const keys = give([{ name: "first", credits: 0 }, { name: "second", credits: 500 }, madeUp("tavily", "third")]);

	const shown = await check();

	expect(shown).toEqual({
		tavily: {
			inUse: "L2",
			keys: [
				{
					label: "L1",
					fingerprint: fingerprint(keys[0]!),
					mark: { kind: "exhausted", until: anyTime },
					balance: [{ state: "shown", left: 0 }],
				},
				{
					label: "L2",
					fingerprint: fingerprint(keys[1]!),
					mark: null,
					balance: [{ state: "shown", left: 500 }],
				},
				{
					label: "L3",
					fingerprint: fingerprint(keys[2]!),
					mark: { kind: "invalid", until: anyTime },
					balance: [{ state: "rejected" }],
				},
			],
		},
	});
	for (const key of keys) expect(seen.join("")).not.toContain(key);
});

test("it clears the mark of a key that has refilled, and the key in use stays", async () => {
	const { stand, give, check, search } = await checking("tavily", { holdMs: 0 });
	const [first] = give([spent("first"), { name: "second" }]);
	await search();
	stand.accounts.set(first!, { name: "first", credits: 500 });

	const shown = await check();

	expect(shown.tavily.keys[0].mark).toBeNull();
	expect(shown.tavily.inUse).toBe("L2");
	expect(await search()).toEqual(["answer from second"]);
});

test("a balance that gives no answer leaves the mark as it is", async () => {
	const { stand, give, check, search } = await checking("tavily", { holdMs: 0 });
	const [first] = give([spent("first"), { name: "second" }]);
	await search();
	stand.accounts.set(first!, { name: "first", usage: 500 });

	const shown = await check();

	expect(shown.tavily.keys[0]).toMatchObject({ mark: { kind: "exhausted" }, balance: [{ state: "down" }] });
});

test("Tavily's balance is still read at most once a minute for a key", async () => {
	const { stand, give, check } = await checking("tavily");
	give([{ name: "first" }]);

	await check();
	await check();

	expect(stand.reads).toEqual(["first"]);
});

test("Firecrawl's balance corrects an invalid mark only: it never judges credit", async () => {
	const { stand, give, check, search } = await checking("firecrawl", { holdMs: 0 });
	const [, second] = give([
		{ name: "first", call: documented.firecrawlSpent },
		madeUp("firecrawl", "second"),
		{ name: "third", credits: 0 },
	]);
	await search();
	stand.accounts.set(second!, { name: "second" });

	const { keys } = (await check()).firecrawl;

	expect(keys.map((key: any) => key.mark?.kind ?? null)).toEqual(["exhausted", null, null]);
	expect(keys[2].balance).toEqual([{ state: "shown", left: 0 }]);
});

test("Exa has no balance, so one tiny search says how each key stands", async () => {
	const { stand, give, check, search } = await checking("exa");
	const [first] = give([
		{ name: "first", call: documented.exaSpent },
		madeUp("exa", "second"),
		{ name: "third", api: documented.exaApiSpent },
		{ name: "fourth", api: { status: 500, body: "boom" } },
	]);
	await search();
	stand.accounts.set(first!, { name: "first" });
	const before = stand.requests.length;

	const { keys } = (await check()).exa;

	const asked = stand.requests.slice(before);
	expect(asked.map((r) => [r.account, r.method, JSON.parse(r.body!)]).sort()).toEqual(
		["first", "fourth", "second", "third"].map((name) => [name, "POST /search", { query: "exa", numResults: 1 }]),
	);
	expect(keys.map((key: any) => [key.mark?.kind ?? null, key.probeStatus])).toEqual([
		[null, 200],
		["invalid", 401],
		["exhausted", 402],
		[null, 500],
	]);
});

test("a key check now found invalid is still named to the next agent", async () => {
	const { give, check, search } = await checking("tavily");
	give([madeUp("tavily"), { name: "second" }]);

	await check();

	expect(await search()).toEqual(["answer from second", invalid("tavily")]);
});

test("without a service's name it checks all, and a keys file at fault is named", async () => {
	const { stand, give, keysFile, http } = await rig({ also: ["firecrawl"] });
	give([{ name: "first" }]);
	rmSync(keysFile("firecrawl"), { force: true });

	const reply = await http("/check", { method: "POST" });

	expect(JSON.parse(reply.body)).toMatchObject({
		tavily: { inUse: "L1" },
		firecrawl: { fault: keysFile("firecrawl") },
	});
	expect(stand.reads).toEqual(["first"]);
});

test("an unknown service is not found, and a web page cannot run it", async () => {
	const { give, http, stand } = await rig();
	give([{ name: "first", call: recorded.tavilySpent }]);

	expect((await http("/check/nothing", { method: "POST" })).status).toBe(404);
	expect((await http("/check", { method: "POST", headers: { origin: "http://x" } })).status).toBe(400);
	expect(stand.reads).toEqual([]);
});

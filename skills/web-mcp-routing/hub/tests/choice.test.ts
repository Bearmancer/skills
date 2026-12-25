// Which key the next calls use after one is asleep or in doubt.
import { expect, test } from "bun:test";
import { rig } from "./harness";
import { LIMIT } from "./lines";
import { documented, recorded, spent } from "./stand-in";

const doubt = (service: string, label: string, next: string) =>
	`[Hub] ${service} key ${label} is in doubt: ${LIMIT}. ${next}. Retry once if that is safe.`;

test("a key in doubt that two others refused alike gives way to a nearly empty one", async () => {
	const { give, search, http } = await rig();
	const refusing = { call: recorded.tavilySpent };
	give([{ name: "first", ...refusing }, { name: "second", ...refusing }, { name: "low", credits: 1 }]);
	await http("/check/tavily", { method: "POST" });

	expect((await search()).at(-1)).toBe(doubt("tavily", "L1", "Now on L2"));
	expect((await search()).at(-1)).toBe(doubt("tavily", "L2", "Now on L3"));
	expect(await search()).toEqual(["answer from low"]);
});

test("a long call that left an asleep key does not pull work back onto a key left since", async () => {
	const { stand, give, search } = await rig({ service: "brightdata", settings: { watchMs: undefined } });
	const [, second] = give([{ name: "first", call: recorded.asleep }, { name: "second", slow: 600 }, {
		name: "third",
	}]);
	const long = search();
	while (stand.calls().length < 2) await Bun.sleep(10);
	stand.accounts.set(second!, { name: "second", call: documented.brightdataLimit });

	expect((await search()).at(-1)).toBe(doubt("brightdata", "L2", "Now on L3"));
	expect(await long).toEqual(["answer from second"]);
	expect(await search()).toEqual(["answer from third"]);
});

test("a key whose mark fell due during the call is the one to move to", async () => {
	const env = { HUB_MARK_MS: "300" };
	const { stand, give, search } = await rig({ env, settings: { holdMs: 0 } });
	const [first, second] = give([spent("first"), { name: "second" }]);
	await search();
	stand.accounts.set(first!, { name: "first" });
	stand.accounts.set(second!, { name: "second", slow: 500, call: recorded.tavilySpent });

	expect((await search()).at(-1)).toBe(doubt("tavily", "L2", "Now on L1"));
});

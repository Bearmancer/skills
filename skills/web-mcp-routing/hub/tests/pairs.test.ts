// Each pair of rows that could both fit: the first one wins.
import { expect, test } from "bun:test";
import { rig } from "./harness";
import { HIDDEN, inDoubt, invalid, LIMIT, mayHaveRun } from "./lines";
import { type Account, documented, recorded, type Reply, toolError } from "./stand-in";

const rateLimit: Reply = { status: 429, body: "slow down" };
const timedOut = toolError("Search timed out");

/** What a case leads to: the answer of the next key with the invalid one named, or unmarked; or the Hub's line. */
type Outcome = "invalid" | "asleep" | "nearly empty" | { line: string };
const cases: [string, string, Account, Outcome][] = [
	["1 over 2", "brightdata", { name: "first", usage: 401, call: recorded.asleep }, "invalid"],
	["1 over 3", "firecrawl", { name: "first", usage: 401, call: recorded.firecrawlDirectSpent }, "invalid"],
	["1 over 7", "tavily", { name: "first", usage: 401, call: rateLimit }, "invalid"],
	["2 over 4", "brightdata", { name: "first", credits: 0, free: 0, call: recorded.asleep }, "asleep"],
	["4 over 6, a debt although a read is hidden", "brightdata", {
		name: "first",
		credits: -0.5,
		usage: [undefined, 403],
		call: timedOut,
	}, { line: mayHaveRun("brightdata", "exhausted") }],
	["4, one read rejected and the other empty", "brightdata", {
		name: "first",
		free: 0,
		usage: [401, undefined],
		call: timedOut,
	}, { line: mayHaveRun("brightdata", "exhausted") }],
	["5 over 6", "tavily", { name: "first", credits: 1, call: recorded.tavilySpent }, "nearly empty"],
	["6 over 7", "tavily", { name: "first", usage: 403, call: rateLimit }, { line: inDoubt("tavily", HIDDEN) }],
];

test("rows 2 then 6: after an asleep key, a key in doubt is left too", async () => {
	const { stand, give, search } = await rig({ service: "brightdata", settings: { watchMs: undefined } });
	give([{ name: "first", call: recorded.asleep }, { name: "second", call: documented.brightdataLimit }, {
		name: "third",
	}]);

	expect((await search()).at(-1)).toBe(
		`[Hub] brightdata key L2 is in doubt: ${LIMIT}. Now on L3. Retry once if that is safe.`,
	);
	expect(await search()).toEqual(["answer from third"]);
	expect(stand.calls()).toEqual(["first", "second", "third"]);
});

for (const [rows, service, first, outcome] of cases) {
	test(`rows ${rows}, ${service}`, async () => {
		const { stand, give, search, written } = await rig({ service });
		give([first, { name: "second" }]);

		const texts = await search();

		if (typeof outcome === "object") {
			expect(texts.at(-1)).toBe(outcome.line);
			expect(stand.calls()).toEqual(["first"]);
			return;
		}
		expect(texts).toEqual(
			outcome === "invalid" ? ["answer from second", invalid(service)] : ["answer from second"],
		);
		expect(stand.calls()).toEqual(["first", "second"]);
		if (outcome === "asleep") expect(written()).not.toContain("marked");
		else expect(written()).toContain(`L1 marked ${outcome}`);
	});
}

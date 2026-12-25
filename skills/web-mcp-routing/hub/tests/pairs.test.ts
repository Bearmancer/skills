// Each pair of rows that could both fit: the first one wins. On plain and streamed MCP replies.
import { describe, expect, test } from "bun:test";
import { rig } from "./harness";
import { HIDDEN, inDoubt, invalid, LIMIT, mayHaveRun } from "./lines";
import { type Account, documented, recorded, type Reply, toolError } from "./stand-in";

const rateLimit: Reply = { status: 429, body: "slow down" };
const timedOut = toolError("Search timed out");
const limit: Record<string, Reply> = {
	tavily: recorded.tavilySpent,
	zenrows: documented.zenrowsSpent,
	apify: documented.apifyLimit,
	brightdata: documented.brightdataLimit,
};

/** What a case leads to: the answer of the next key with the invalid one named, or unmarked; or the Hub's line. */
type Outcome = "invalid" | "asleep" | "exhausted" | { line: string };
const cases: [string, string, Account, Outcome][] = [
	["1 over 2", "brightdata", { name: "first", usage: 401, call: recorded.asleep }, "invalid"],
	["1 over 3", "firecrawl", { name: "first", usage: 401, call: recorded.firecrawlDirectSpent }, "invalid"],
	["1 over 3", "exa", { name: "first", call: { status: 402, body: "{\"tag\":\"INVALID_API_KEY\"}" } }, "invalid"],
	...Object.keys(limit).map((service): [string, string, Account, Outcome] => [
		"1 over 4",
		service,
		{ name: "first", usage: 401, call: limit[service]! },
		"invalid",
	]),
	...["tavily", "zenrows", "apify", "brightdata", "firecrawl"].map((service): [string, string, Account, Outcome] => [
		"1 over 7",
		service,
		{ name: "first", usage: 401, call: rateLimit },
		"invalid",
	]),
	["2 over 4", "brightdata", { name: "first", credits: 0, free: 0, call: recorded.asleep }, "asleep"],
	["2 over 5", "brightdata", { name: "first", credits: 0, free: 4, call: recorded.asleep }, "asleep"],
	["2 over 6", "brightdata", { name: "first", credits: 0, usage: [undefined, 403], call: recorded.asleep }, "asleep"],
	["3 over 7", "firecrawl", {
		name: "first",
		call: { status: 429, body: recorded.firecrawlDirectSpent.body as string },
	}, "exhausted"],
	["4 over 5", "tavily", { name: "first", credits: 0, call: timedOut }, {
		line: mayHaveRun("tavily", "exhausted"),
	}],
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
	...Object.keys(limit).map((service): [string, string, Account, Outcome] => [
		"5 over 6",
		service,
		{
			name: "first",
			credits: { apify: 0.01, brightdata: 0.005 }[service] ?? 1,
			free: 1,
			call: limit[service]!,
		},
		"exhausted",
	]),
	["6 over 7", "tavily", { name: "first", usage: 403, call: rateLimit }, { line: inDoubt("tavily", HIDDEN) }],
];

/** A key asleep and then one in doubt: the calls move on past both. */
for (const stream of [false, true]) {
	test(`rows 2 then 6, ${stream ? "streamed" : "plain"}: after an asleep key, a key in doubt is left too`, async () => {
		const { stand, give, search } = await rig({ service: "brightdata", settings: { watchMs: undefined } });
		stand.state.stream = stream;
		give([{ name: "first", call: recorded.asleep }, { name: "second", call: documented.brightdataLimit }, {
			name: "third",
		}]);

		expect((await search()).at(-1)).toBe(
			`[Hub] brightdata key L2 is in doubt: ${LIMIT}. Now on L3. Retry once if that is safe.`,
		);
		expect(await search()).toEqual(["answer from third"]);
		expect(stand.calls()).toEqual(["first", "second", "third"]);
	});
}

for (const stream of [false, true]) {
	// A key met with a bare HTTP reply is answered before anything streams: the plain case covers it.
	const bare = ({ door, call }: Account) => !!door || (!!call && "status" in call);
	describe(stream ? "streamed" : "plain", () => {
		for (const [rows, service, first, outcome] of cases.filter(([, , account]) => !stream || !bare(account))) {
			test(`rows ${rows}, ${service}`, async () => {
				const { stand, give, search, written } = await rig({ service });
				stand.state.stream = stream;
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
				// A key below its minimum is nearly empty, not merely refused.
				if (rows === "5 over 6") expect(written()).toContain("L1 marked nearly empty");
				if (rows === "3 over 7") expect(written()).toContain("L1 marked exhausted");
			});
		}
	});
}

// The verdict table, row by row, for what each service's settings add to it: its wordings, its balance and its minimum.
// The rows themselves are tested on Tavily in verdict.test.ts, and the plain path, which only Exa has, in plain.test.ts.
import { expect, test } from "bun:test";
import { rig } from "./harness";
import { HIDDEN, inDoubt, invalid, LIMIT, mayHaveRun } from "./lines";
import { type Account, documented, madeUp, recorded, type Reply, toolError } from "./stand-in";

/** The services whose credit the balance decides: a low key, one at the minimum, and the wording that names a limit. */
const BY_BALANCE: Record<string, { low: object; enough: object; limit: Reply }> = {
	tavily: { low: { credits: 1 }, enough: { credits: 2 }, limit: recorded.tavilySpent },
	zenrows: { low: { credits: 24 }, enough: { credits: 25 }, limit: documented.zenrowsSpent },
	apify: { low: { credits: 0.04 }, enough: { credits: 0.05 }, limit: documented.apifyLimit },
	brightdata: {
		low: { credits: 0.009, free: 4 },
		enough: { credits: 0, free: 5 },
		limit: documented.brightdataLimit,
	},
};
const textOf = (reply: Reply): string => (reply as any).result.content[0].text;
const timedOut = toolError("Search timed out");

/** A Hub for one service with these keys. */
async function hub(service: string, ...accounts: Account[]) {
	const it = await rig({ service });
	it.give(accounts);
	return it;
}

// Told by the wording, by the balance read, and by both of two balance reads.
for (const service of ["exa", "firecrawl", "brightdata"]) {
	test(`row 1, ${service}: an invalid key is repeated on the next one and named`, async () => {
		const { search, stand, written } = await hub(service, madeUp(service), { name: "second" });

		expect(await search()).toEqual(["answer from second", invalid(service)]);
		expect(await search()).toEqual(["answer from second"]);
		expect(stand.calls()).toEqual(["first", "second", "second"]);
		expect(written()).toContain(`${service} key L1 marked invalid`);
	});
}

test("row 2, brightdata: an account asleep is not marked, and the key that answers becomes the one in use", async () => {
	const { search, stand, written } = await hub("brightdata", { name: "first", call: recorded.asleep }, {
		name: "second",
	});

	expect(await search()).toEqual(["answer from second"]);
	expect(await search()).toEqual(["answer from second"]);
	expect(stand.calls()).toEqual(["first", "second", "second"]);
	expect(written()).not.toContain("marked");
});

test("row 2, brightdata: when every key is asleep the agent gets the error, and the key in use stays", async () => {
	const asleep = { call: recorded.asleep };
	const { call, stand, written } = await hub("brightdata", { name: "first", ...asleep }, {
		name: "second",
		...asleep,
	});

	const { result } = await call();
	await call();

	expect(result).toEqual((recorded.asleep as { result: object }).result);
	expect(stand.calls()).toEqual(["first", "second", "first", "second"]);
	expect(written()).not.toContain("marked");
});

for (
	const [service, what, refusal] of [
		["firecrawl", "its hosted refusal, in documented words", documented.firecrawlSpent],
		["firecrawl", "its recorded jobs_search reply", recorded.firecrawlJobsSpent],
		["firecrawl", "HTTP 402", recorded.firecrawlDirectSpent],
		["exa", "its documented tool error", documented.exaSpent],
	] as const
) {
	test(`row 3, ${service}: ${what} marks the key, although its balance shows credit`, async () => {
		const { search, stand, written } = await hub(service, { name: "first", call: refusal }, { name: "second" });

		expect(await search()).toEqual(["answer from second"]);
		expect(stand.calls()).toEqual(["first", "second"]);
		expect(written()).toContain(`${service} key L1 marked exhausted`);
	});
}

for (const [service, has] of Object.entries(BY_BALANCE)) {
	test(`row 5, ${service}: below its minimum a key is nearly empty`, async () => {
		const first = { name: "first", ...has.low, call: timedOut };
		const { search } = await hub(service, first, { name: "second" });

		expect(await search()).toEqual(["Search timed out", mayHaveRun(service, "nearly empty")]);
		expect(await search()).toEqual(["answer from second"]);
	});

	test(`row 5, ${service}: at its minimum a key is not nearly empty`, async () => {
		const first = { name: "first", ...has.enough, call: timedOut };
		const { search, written } = await hub(service, first, { name: "second" });

		expect(await search()).toEqual(["Search timed out"]);
		expect(written()).not.toContain("marked");
	});

	test(`row 6, ${service}: a limit named while credit shows is in doubt: no mark, no repeat, next key`, async () => {
		const first = { name: "first", call: has.limit };
		const { call, search, stand, written } = await hub(service, first, { name: "second" });

		const { result } = await call();

		expect(result.isError).toBe(true);
		expect(result.content.map((c: { text: string }) => c.text)).toEqual([
			textOf(has.limit),
			inDoubt(service, LIMIT),
		]);
		expect(await search()).toEqual(["answer from second"]);
		expect(stand.calls()).toEqual(["first", "second"]);
		expect(written()).not.toContain("marked");
	});
}

test("row 6, brightdata: no dollars and its free credits hidden is in doubt", async () => {
	const first = { name: "first", credits: 0, usage: [undefined, 403], call: timedOut };
	const { search, written } = await hub("brightdata", first, { name: "second" });

	expect(await search()).toEqual(["Search timed out", inDoubt("brightdata", HIDDEN)]);
	expect(await search()).toEqual(["answer from second"]);
	expect(written()).not.toContain("marked");
});

test("row 6 with no other key to move to says so", async () => {
	const { search } = await hub("tavily", { name: "first", call: recorded.tavilySpent });

	expect((await search())[1]).toBe(inDoubt("tavily", LIMIT, "No other key has more"));
});

test("row 7, firecrawl: a timeout passes unchanged, on the same key, whatever its balance shows", async () => {
	const { search, stand, written } = await hub("firecrawl", { name: "first", credits: 0, call: timedOut }, {
		name: "second",
	});

	expect(await search()).toEqual(["Search timed out"]);
	expect(await search()).toEqual(["Search timed out"]);
	expect(stand.calls()).toEqual(["first", "first"]);
	expect(written()).not.toContain("marked");
});

test("a streamed failure on an empty key gets the Hub's line, and the next call moves on", async () => {
	const { search, stand } = await hub("tavily", { name: "first", credits: 0, call: timedOut }, { name: "second" });
	stand.state.stream = true;

	expect(await search()).toEqual(["Search timed out", mayHaveRun("tavily", "exhausted")]);
	expect(await search()).toEqual(["answer from second"]);
	expect(stand.calls()).toEqual(["first", "second"]);
});

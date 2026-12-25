// The verdict table, row by row, for each service it names, on plain and streamed MCP replies. The plain path, which
// only Exa has, is in plain.test.ts.
import { describe, expect, test } from "bun:test";
import { rig } from "./harness";
import { HIDDEN, inDoubt, invalid, LIMIT, mayHaveRun } from "./lines";
import { type Account, documented, madeUp, ok, recorded, type Reply, toolError } from "./stand-in";

/** The services whose credit the balance decides: an empty key, a low one, one at the minimum, the wording that names a
 *  limit, and the balance reads of a key whose credit is partly hidden. */
const BY_BALANCE: Record<string, { empty: object; low: object; enough: object; limit: Reply; hidden: object }> = {
	tavily: {
		empty: { credits: 0 },
		low: { credits: 1 },
		enough: { credits: 2 },
		limit: recorded.tavilySpent,
		hidden: { usage: 403 },
	},
	zenrows: {
		empty: { credits: 0 },
		low: { credits: 24 },
		enough: { credits: 25 },
		limit: documented.zenrowsSpent,
		hidden: { usage: 403 },
	},
	apify: {
		empty: { credits: 0 },
		low: { credits: 0.04 },
		enough: { credits: 0.05 },
		limit: documented.apifyLimit,
		hidden: { usage: 403 },
	},
	brightdata: {
		empty: { credits: 0, free: 0 },
		low: { credits: 0.009, free: 4 },
		enough: { credits: 0, free: 5 },
		limit: documented.brightdataLimit,
		hidden: { credits: 0, usage: [undefined, 403] },
	},
};
const BY_REFUSAL: Record<string, [string, Reply][]> = {
	firecrawl: [
		["its hosted refusal, in documented words", documented.firecrawlSpent],
		["its recorded jobs_search reply", recorded.firecrawlJobsSpent],
		["HTTP 402", recorded.firecrawlDirectSpent],
	],
	exa: [
		["its documented tool error", documented.exaSpent],
		["HTTP 402", documented.exaApiSpent],
	],
};
const ALL = [...Object.keys(BY_BALANCE), ...Object.keys(BY_REFUSAL)];
const textOf = (reply: Reply): string => (reply as any).result?.content[0].text ?? (reply as any).body;
const timedOut = toolError("Search timed out");
/** Each service's known wordings, as a page may quote them. */
const QUOTED: Record<string, string[]> = {
	tavily: ["This request exceeds your plan's set usage limit."],
	exa: [textOf(documented.exaSpent), textOf(recorded.exaMadeUp)],
	firecrawl: [textOf(documented.firecrawlSpent), "insufficient_credits"],
	brightdata: [textOf(recorded.asleep), textOf(documented.brightdataLimit)],
	apify: [textOf(documented.apifyLimit)],
	zenrows: [textOf(documented.zenrowsSpent), "Zenrows error 402: AUTH005"],
};

for (const stream of [false, true]) {
	/** A Hub for one service with these keys, whose replies are streamed or plain. */
	async function hub(service: string, ...accounts: Account[]) {
		const it = await rig({ service });
		it.stand.state.stream = stream;
		it.give(accounts);
		return it;
	}

	describe(stream ? "streamed" : "plain", () => {
		for (const service of ALL) {
			// A key refused at the door is answered before anything streams: the plain case covers it.
			if (!stream || !madeUp(service).door) {
				test(`row 1, ${service}: an invalid key is repeated on the next one and named`, async () => {
					const { search, stand, written } = await hub(service, madeUp(service), { name: "second" });

					expect(await search()).toEqual(["answer from second", invalid(service)]);
					expect(await search()).toEqual(["answer from second"]);
					expect(stand.calls()).toEqual(["first", "second", "second"]);
					expect(written()).toContain(`${service} key L1 marked invalid`);
				});
			}

			test(`${service}: a page that quotes a known wording changes nothing`, async () => {
				const first: Account = { name: "first" };
				const { search, stand, written } = await hub(service, first, { name: "second" });

				for (const wording of QUOTED[service]!) {
					for (const page of [wording, JSON.stringify({ results: [{ content: wording }] })]) {
						first.call = ok(page);
						expect(await search()).toEqual([page]);
					}
				}
				expect(new Set(stand.calls())).toEqual(new Set(["first"]));
				expect(written()).not.toContain("marked");
			});

			test(`row 7, ${service}: a timeout passes unchanged, on the same key, with no mark`, async () => {
				const { search, stand, written } = await hub(service, { name: "first", call: timedOut }, {
					name: "second",
				});

				expect(await search()).toEqual(["Search timed out"]);
				expect(await search()).toEqual(["Search timed out"]);
				expect(stand.calls()).toEqual(["first", "first"]);
				expect(written()).not.toContain("marked");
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

		for (const [service, refusals] of Object.entries(BY_REFUSAL)) {
			// An HTTP refusal is answered before anything streams: the plain case covers it.
			for (const [what, refusal] of refusals.filter(([, reply]) => !stream || !("status" in reply))) {
				test(`row 3, ${service}: ${what} marks the key, although its balance shows credit`, async () => {
					const { search, stand, written } = await hub(service, { name: "first", call: refusal }, {
						name: "second",
					});

					expect(await search()).toEqual(["answer from second"]);
					expect(stand.calls()).toEqual(["first", "second"]);
					expect(written()).toContain(`${service} key L1 marked exhausted`);
				});
			}
		}

		for (const [service, has] of Object.entries(BY_BALANCE)) {
			test(`row 4, ${service}: a refused call on an empty key is repeated`, async () => {
				const first = { name: "first", ...has.empty, call: has.limit };
				const { search, written } = await hub(service, first, { name: "second" });

				expect(await search()).toEqual(["answer from second"]);
				expect(written()).toContain(`${service} key L1 marked exhausted`);
			});

			test(`row 4, ${service}: a failed call on an empty key that was not refused may have run`, async () => {
				const first = { name: "first", ...has.empty, call: timedOut };
				const { search, stand } = await hub(service, first, { name: "second" });

				expect(await search()).toEqual(["Search timed out", mayHaveRun(service, "exhausted")]);
				expect(stand.calls()).toEqual(["first"]);
				expect(await search()).toEqual(["answer from second"]);
			});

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

			test(`row 6, ${service}: no credit shown and a balance read hidden is in doubt`, async () => {
				const first = { name: "first", ...has.hidden, call: timedOut };
				const { search, written } = await hub(service, first, { name: "second" });

				expect(await search()).toEqual(["Search timed out", inDoubt(service, HIDDEN)]);
				expect(await search()).toEqual(["answer from second"]);
				expect(written()).not.toContain("marked");
			});
		}

		test("row 6 with no other key to move to says so", async () => {
			const { search } = await hub("tavily", { name: "first", call: recorded.tavilySpent });

			expect((await search())[1]).toBe(inDoubt("tavily", LIMIT, "No other key has more"));
		});
	});
}

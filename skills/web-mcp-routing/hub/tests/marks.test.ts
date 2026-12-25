// Results beside a refusal, how long each kind of mark lasts and how it ends, every key invalid at once, and the balance
// read in the background for a service that runs into debt.
import { expect, test } from "bun:test";
import { dirname, join } from "node:path";
import { HUB, rig, sandbox, throwawayHome } from "./harness";
import { HIDDEN, inDoubt, invalid, noUsable } from "./lines";
import { documented, madeUp, recorded, type Reply, toolError } from "./stand-in";

const block = (body: object | string) => ({
	type: "text",
	text: typeof body === "string" ? body : JSON.stringify(body),
});
const refusal = { error: "insufficient_credits", stopped: "team_quota" };
const records = [{ url: "https://example.com" }];
const results: [string, string, object][] = [
	["a success with records beside the error", "firecrawl", {
		content: [block({ ...refusal, data: records })],
	}],
	["a success with one call refused among others", "firecrawl", {
		content: [block({ success: true, data: [{ records }, refusal] })],
	}],
	["a success with a second block", "firecrawl", { content: [block(refusal), block("a result")] }],
	["an error reply with records beside the error", "firecrawl", {
		isError: true,
		content: [block({ ...refusal, results: records })],
	}],
	["an error reply that is a list of results, one of them refused", "brightdata", {
		isError: true,
		content: [block([{ content: "a page" }, { error: "Usage limit reached" }])],
	}],
	["an error reply with an image beside the refusal", "brightdata", {
		isError: true,
		content: [{ type: "image", data: "aaaa", mimeType: "image/png" }, block("Usage limit reached")],
	}],
];
for (const [what, service, result] of results) {
	test(`${what} neither marks nor repeats`, async () => {
		const { stand, give, call, written } = await rig({ service, settings: { watchMs: undefined } });
		give([{ name: "first", credits: 0, free: 0, call: { result } }, { name: "second" }]);

		expect((await call()).result).toEqual(result);
		expect(stand.calls()).toEqual(["first"]);
		expect(stand.reads).toEqual([]);
		expect(written()).not.toContain("marked");
	});
}

const details: [string, object][] = [
	["an object of details", { details: { required: 1 } }],
	["an empty list and a count", { errors: [], count: { required: 1 } }],
];
for (const [what, more] of details) {
	test(`a refusal in an error reply with ${what} beside it is no result: the call is repeated`, async () => {
		const { give, search } = await rig({ service: "firecrawl" });
		const call = toolError(JSON.stringify({ error: "Insufficient credits to perform this request", ...more }));
		give([{ name: "first", call }, { name: "second" }]);

		expect(await search()).toEqual(["answer from second"]);
	});
}

const named: [string, object][] = [
	["a named result field", { data: { markdown: "a page" } }],
	["a list", { pages: [{ url: "https://example.com" }] }],
];
for (const [what, more] of named) {
	test(`an error reply with ${what} beside the refusal holds a result`, async () => {
		const { stand, give, call } = await rig({ service: "firecrawl" });
		const result = { isError: true, content: [block({ ...refusal, ...more })] };
		give([{ name: "first", call: { result } }, { name: "second" }]);

		expect((await call()).result).toEqual(result);
		expect(stand.calls()).toEqual(["first"]);
	});
}

test("an error explained over several blocks, with no result, is judged", async () => {
	const { give, search } = await rig({ service: "apify" });
	const call = {
		result: { isError: true, content: [block("Failed to call the Actor."), block("Check its input.")] },
	};
	give([{ name: "first", credits: 0, call }, { name: "second" }]);

	expect(await search()).toEqual([
		"Failed to call the Actor.",
		"Check its input.",
		"[Hub] apify key L1 is exhausted; now on L2. This call may already have run: repeat it only if that is safe.",
	]);
});

const DAY = 864e5;
/** How long from now the no usable key line says the only key is tried again. */
const untilIn = (line: string) => Date.parse(line.match(/tried again (\S+Z)/)![1]!) - Date.now();
const near = (ms: number, days: number) => expect(Math.abs(ms - days * DAY)).toBeLessThan(60_000);
const inDays = (days: number) => new Date(Date.now() + days * DAY).toISOString();
const emptied: Record<string, Reply> = { apify: documented.apifyLimit, zenrows: documented.zenrowsSpent };

for (const [service, limit] of Object.entries(emptied)) {
	for (const [what, days, lasts] of [["within 32 days", 20, 20], ["further off than 32 days", 40, 7]] as const) {
		test(`${service}: a reset date ${what} makes the mark last ${lasts} days`, async () => {
			const { give, search } = await rig({ service });
			give([{ name: "first", credits: 0, resets: inDays(days), call: limit }]);

			near(untilIn((await search()).at(-1)!), lasts);
		});
	}
}

test("a reset date that is already past counts as no answer: the balance is read again in an hour", async () => {
	const { give, search } = await rig({ service: "apify" });
	give([{ name: "first", credits: 0, resets: inDays(-1), call: documented.apifyLimit }]);

	near(untilIn((await search()).at(-1)!), 1 / 24);
});

test("a nearly empty key too is marked until the reset date", async () => {
	const { give, search } = await rig({ service: "apify" });
	give([{ name: "first", credits: 0.01, resets: inDays(20), call: documented.apifyLimit }]);

	near(untilIn((await search()).at(-1)!), 20);
});

test("an invalid key is marked for a week, whatever the reset date", async () => {
	const { give, search, markedUntil } = await rig({ service: "apify" });
	give([madeUp("apify")]);
	await search();

	near((await markedUntil("L1")) - Date.now(), 7);
});

test("Firecrawl's mark lasts 24 hours from the refusal, whatever date its balance names", async () => {
	const { give, search } = await rig({ service: "firecrawl" });
	give([{ name: "first", resets: inDays(20), call: documented.firecrawlSpent }]);

	near(untilIn((await search()).at(-1)!), 1);
});

for (const [service, spentReply] of [["firecrawl", documented.firecrawlSpent], ["exa", documented.exaSpent]] as const) {
	test(`${service}: a mark ends by the clock, and the next real call decides`, async () => {
		const env = { HUB_MARK_MS: "300" };
		const settings = service === "firecrawl" ? { markMs: 300 } : {};
		const { stand, give, search, written } = await rig({ service, env, settings });
		const [first] = give([{ name: "first", call: spentReply }, { name: "second", call: toolError("bad url") }]);
		await search();
		stand.accounts.set(first!, { name: "first" });
		await Bun.sleep(350);
		const read = stand.reads.length;

		await search();

		expect(written()).toContain(`${service} key L1 unmarked`);
		expect(stand.reads.slice(read)).not.toContain("first");
	});
}

for (const service of ["tavily", "brightdata"]) {
	test(`${service}: with every key invalid at once, the Hub checks again at the next call, at most once a minute`, async () => {
		const env = { HUB_RECHECK_MS: "1000" };
		const { stand, give, search } = await rig({ service, env, settings: { holdMs: 0, watchMs: undefined } });
		const keys = give([madeUp(service, "first"), madeUp(service, "second")]);
		const none = noUsable(service, "L1 invalid", "L2 invalid");
		await search();
		const read = () => stand.reads.length;

		// The first call after that checks at once, and finds the fault still there.
		let before = read();
		expect(await search()).toEqual([none]);
		expect(read()).toBeGreaterThan(before);
		// The service recovers; within the minute the Hub does not look.
		stand.accounts.set(keys[0]!, { name: "first" });
		stand.accounts.set(keys[1]!, { name: "second" });
		before = read();
		expect(await search()).toEqual([none]);
		expect(read()).toBe(before);
		await Bun.sleep(1100);

		// The key last in use is still the key in use.
		expect(await search()).toEqual(["answer from second"]);
	});
}

test("exa: with every key invalid at once, the next call tries them again", async () => {
	const { stand, give, search } = await rig({ service: "exa", env: { HUB_RECHECK_MS: "1000" } });
	const keys = give([madeUp("exa", "first"), madeUp("exa", "second")]);
	const texts = await search();
	stand.accounts.set(keys[0]!, { name: "first" });

	expect(texts.at(-1)).toBe(
		[invalid("exa"), invalid("exa", "L2"), noUsable("exa", "L1 invalid", "L2 invalid")].join("\n"),
	);
	expect(await search()).toEqual(["answer from first", invalid("exa", "L2")]);
});

test("the only key of a service stays invalid until its mark ends", async () => {
	const { stand, give, search } = await rig({ env: { HUB_RECHECK_MS: "0" }, settings: { holdMs: 0 } });
	const [key] = give([madeUp("tavily")]);
	await search();
	stand.accounts.set(key!, { name: "first" });

	expect(await search()).toEqual([noUsable("tavily", "L1 invalid")]);
});

/** Poll until the Hub has done something of its own accord. */
async function until(seen: () => boolean) {
	for (let i = 0; i < 300 && !seen(); i++) await Bun.sleep(10);
	expect(seen()).toBe(true);
}

for (
	const [what, first, mark] of [
		["in debt", { credits: -0.5, free: 0 }, "exhausted"],
		["nearly empty", { credits: 0, free: 4 }, "nearly empty"],
	] as const
) {
	test(`Bright Data's balance is read after a call: a key ${what} is marked, and the next call moves on`, async () => {
		const { stand, give, search, written } = await rig({ service: "brightdata" });
		give([{ name: "first", ...first }, { name: "second" }]);

		expect(await search()).toEqual(["answer from first"]);

		await until(() => written().includes(`brightdata key L1 marked ${mark}`));
		expect(await search()).toEqual(["answer from second"]);
		expect(stand.calls()).toEqual(["first", "second"]);
	});
}

test("Bright Data's balance is read after a call with no credit shown and a read hidden: next key, no mark", async () => {
	const { give, search, written } = await rig({ service: "brightdata" });
	give([{ name: "first", credits: 0, usage: [undefined, 403] }, { name: "second" }]);

	expect(await search()).toEqual(["answer from first"]);

	await until(() => written().includes("brightdata now on key L2"));
	expect(await search()).toEqual(["answer from second"]);
	expect(written()).not.toContain("marked");
});

test("Bright Data's background read is at most one a minute for a key", async () => {
	const { stand, give, search } = await rig({ service: "brightdata", settings: { watchMs: 1000, holdMs: 0 } });
	give([{ name: "first" }]);
	for (let i = 0; i < 4; i++) await search();
	await until(() => stand.reads.length >= 2);
	await Bun.sleep(100);
	expect(stand.reads).toHaveLength(2);

	await Bun.sleep(1000);
	await search();

	await until(() => stand.reads.length === 4);
});

test("the shipped settings read Bright Data's balance in the background once a minute", async () => {
	const { stand, give, search } = await rig({ service: "brightdata" });
	give([{ name: "first" }]);
	for (let i = 0; i < 4; i++) await search();
	await until(() => stand.reads.length >= 2);
	await Bun.sleep(100);

	expect(stand.reads).toHaveLength(2);
});

test("no other service has its balance read after a call that worked", async () => {
	for (const service of ["tavily", "firecrawl"]) {
		const { stand, give, search } = await rig({ service });
		give([{ name: "first" }]);
		await search();
		await Bun.sleep(100);

		expect(stand.reads).toEqual([]);
	}
});

test("a row 6 reply on a key that is already left does not move the calls again", async () => {
	const { stand, give, search } = await rig();
	give([{ name: "first", usage: 403, call: toolError("Search timed out"), slow: 300 }, { name: "second" }, {
		name: "third",
	}]);

	const lines = await Promise.all([search(), search(), search()]);

	const line = ["Search timed out", inDoubt("tavily", HIDDEN)];
	expect(lines).toEqual([line, line, line]);
	expect(await search()).toEqual(["answer from second"]);
	expect(stand.calls()).not.toContain("third");
});

test("the recorded asleep reply on calls that fail together moves the key once", async () => {
	const { stand, give, search } = await rig({ service: "brightdata" });
	give([{ name: "first", call: recorded.asleep, slow: 300 }, { name: "second" }, { name: "third" }]);

	const answers = await Promise.all([search(), search(), search()]);

	const answer = ["answer from second"];
	expect(answers).toEqual([answer, answer, answer]);
	expect(await search()).toEqual(answer);
	expect(stand.calls()).not.toContain("third");
});

test("Bright Data's read after a call passes over a balance read that is only held", async () => {
	const { stand, give, search, written } = await rig({ service: "brightdata", settings: { watchMs: 0 } });
	const [key] = give([{ name: "first" }]);
	await search();
	await until(() => stand.reads.length === 2);
	await Bun.sleep(50);
	stand.accounts.set(key!, { name: "first", credits: -0.5, free: 0 });

	await search();

	await until(() => written().includes("brightdata key L1 marked exhausted"));
});

test("an invalid key that no reply has named is still named after a restart", async () => {
	const { give, search, restart, http } = await rig();
	give([madeUp("tavily"), { name: "second" }]);
	await http("/check/tavily", { method: "POST" });

	await restart();

	expect(await search()).toEqual(["answer from second", invalid("tavily")]);
});

test("by default a mark without an answer stays an hour, and keys all invalid are checked a minute apart", async () => {
	const home = throwawayHome();
	const settings = JSON.stringify(join(dirname(HUB), "settings.ts"));
	const script = `const { config } = await import(${settings}); console.log(config.graceMs, config.recheckMs);`;

	const proc = Bun.spawn([process.execPath, "-e", script], {
		env: sandbox(home, { HUB_HOME: home }),
		stdout: "pipe",
		stderr: "pipe",
	});

	expect((await new Response(proc.stdout).text()).trim()).toBe(`${60 * 60_000} ${60_000}`);
});

// A job is work a service carries on with after it has replied. The Hub remembers which key started one, and sends
// every later call for it with that key.
import { expect, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync, rmdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { rig } from "./harness";
import { HIDDEN, inDoubt, mayHaveRun } from "./lines";
import { type Account, documented, type Http, ok, recorded, type Reply, streamed, toolError } from "./stand-in";

const spentDoor = { status: 402, body: "no credit left" };
/** Bright Data's balance is read beside the work: a change to an account waits for that read to end. */
const settled = () => Bun.sleep(100);
const id = "made-up-job-4f1c";

/** A Hub on one service whose first key has started a job, the calls then moved to the second. */
async function started(service: string, tool: string, reply: Reply, env?: Record<string, string>) {
	const it = await rig({ service, settings: { holdMs: 0 }, env });
	const first: Account = { name: "first", call: reply };
	const second: Account = { name: "second" };
	const keys = it.give([first, second]);
	const call = async (name: string, args: object = {}) => it.rpc("tools/call", { name, arguments: args }, service);
	await call(tool);
	await settled();
	// The first key runs out: the next call moves to the second, and only then does the first answer again.
	Object.assign(first, { door: spentDoor, credits: 0, free: 0 });
	await call("search");
	delete first.door;
	delete first.call;
	const asked = async (name: string, args: object) => {
		const before = it.stand.calls().length;
		const answer = await call(name, args);
		return { answer, by: it.stand.calls().slice(before) };
	};
	return { ...it, keys, first, call, asked };
}

const jobs: [service: string, start: string, reply: object, later: string, args: object][] = [
	["brightdata", "run_scraper", { snapshot_id: id, status: "running" }, "get_scraper_progress", { snapshot_id: id }],
	["brightdata", "query_dataset", { snapshot_id: id }, "collect_dataset", { snapshot_id: id }],
	["brightdata", "ask_brightdata_assistant", { dialog_id: id }, "ask_brightdata_assistant", { dialog_id: id }],
	["apify", "call-actor", { runId: id }, "get-actor-run", { runId: id }],
	["apify", "call-actor", { storages: { datasets: { default: { id } } } }, "get-dataset-items", { datasetId: id }],
	[
		"apify",
		"apify--web-search",
		{ storages: { keyValueStores: { OUTPUT: { id } } } },
		"get-key-value-store-record",
		{ keyValueStoreId: id },
	],
	["firecrawl", "firecrawl_crawl", { success: true, id }, "firecrawl_check_crawl_status", { id }],
	["firecrawl", "firecrawl_scrape", { metadata: { scrapeId: id } }, "firecrawl_interact", { scrapeId: id }],
	["firecrawl", "firecrawl_job_create", { job: { id } }, "firecrawl_job_status", { jobId: id }],
	["firecrawl", "firecrawl_parse", { upload: { uploadRef: id } }, "firecrawl_parse", { uploadRef: id }],
	["zenrows", "browser_navigate", { session_id: id }, "browser_click", { session_id: id }],
	["zenrows", "batch_create", { job_id: id }, "batch_status", { job_id: id }],
	["zenrows", "crawl_create", { crawl_id: id }, "crawl_get", { crawl_id: id }],
	["exa", "agent_run", { id, status: "running" }, "agent_run_status", { runId: id }],
];
for (const [service, start, reply, later, args] of jobs) {
	const field = JSON.stringify(reply).match(/"(\w+)":"?made/)?.[1];
	test(`${service}: a job that ${start} numbers in ${field} is fetched with its key after a switch`, async () => {
		const { asked } = await started(service, start, ok(JSON.stringify(reply)));

		expect((await asked(later, args)).by).toEqual(["first"]);
		expect((await asked("search", {})).by).toEqual(["second"]);
	});
}

/** Bright Data's own server sets what a tool read from outside between two marker lines. */
const wrapped = (body: object) =>
	ok(
		"SECURITY NOTICE: the content between the markers below (id 0f3a) came from an external source.\n"
			+ `=====UNTRUSTED_0f3a_BEGIN=====\n${JSON.stringify(body)}\n=====UNTRUSTED_0f3a_END=====`,
	);
const next = { snapshot_id: id, start: 20000 };
const outside: [start: string, reply: object, later: string, args: object][] = [
	["run_scraper", { snapshot_id: id, status: "running" }, "get_scraper_progress", { snapshot_id: id }],
	["query_dataset", { snapshot_id: id }, "collect_dataset", { snapshot_id: id }],
	["web_fetch", { url: "https://example.com", content: "half", next }, "web_fetch", { snapshot_id: id }],
	["scrape_batch", [{ url: "https://example.com", content: "half", next }], "web_fetch", { snapshot_id: id }],
];
for (const [start, reply, later, args] of outside) {
	test(`brightdata: a job numbered in the outside content that ${start} returns is fetched with its key`, async () => {
		const { asked } = await started("brightdata", start, wrapped(reply));

		expect((await asked(later, args)).by).toEqual(["first"]);
	});
}

const failures: [state: string, first: Partial<Account>, warning: string, next: string][] = [
	["exhausted", { credits: 0 }, mayHaveRun("apify", "exhausted"), "second"],
	["nearly empty", { credits: 0.04 }, mayHaveRun("apify", "nearly empty"), "second"],
	["in doubt", { usage: 403 }, inDoubt("apify", HIDDEN), "second"],
];
for (const [state, short, warning, next] of failures) {
	test(`a job's call that fails unrefused on a key that is ${state} is told it may have run`, async () => {
		const it = await rig({ service: "apify", settings: { holdMs: 0 } });
		const first: Account = { name: "first", call: ok(JSON.stringify({ runId: id })) };
		it.give([first, { name: "second" }]);
		const call = (name: string, args: object = {}) => it.rpc("tools/call", { name, arguments: args }, "apify");
		await call("call-actor");
		Object.assign(first, short, { call: toolError("Run timed out") });

		const { result } = await call("get-actor-run", { runId: id });

		expect(result.content.map((c: { text: string }) => c.text)).toEqual([
			"Run timed out",
			`[Hub] this apify job belongs to key L1, which is ${state}.\n${warning}`,
		]);
		expect(it.stand.calls()).toEqual(["first", "first"]);
		await call("search");
		expect(it.stand.calls().at(-1)).toBe(next);
	});
}

const crawl = ok(JSON.stringify({ success: true, id }));
const fired = (env?: Record<string, string>) => started("firecrawl", "firecrawl_crawl", crawl, env);
const status = "firecrawl_check_crawl_status";

test("a job number given beside the text counts too", async () => {
	const reply = { result: { content: [{ type: "text", text: "started" }], structuredContent: { id } } };
	const { asked } = await started("firecrawl", "firecrawl_crawl", reply);

	expect((await asked(status, { id })).by).toEqual(["first"]);
});

test("a job number nested deeper than the stack goes is read, and the reply passed on", async () => {
	const deep = `${"[".repeat(100_000)}"${id}"${"]".repeat(100_000)}`;
	const reply = `{"success":true,"id":${deep}}`;
	const it = await rig({ service: "firecrawl", settings: { holdMs: 0 } });
	const first: Account = { name: "first", call: ok(reply) };
	it.give([first, { name: "second" }]);
	const call = (name: string, args: object = {}) => it.rpc("tools/call", { name, arguments: args }, "firecrawl");

	expect((await call("firecrawl_crawl")).result.content).toEqual([{ type: "text", text: reply }]);

	Object.assign(first, { door: spentDoor, credits: 0 });
	await call("firecrawl_search");
	delete first.door;
	await call(status, { id });
	expect(it.stand.calls().at(-1)).toBe("first");
});

test("a job is fetched with its key after a restart", async () => {
	const { asked, restart } = await fired();
	await restart();

	expect((await asked(status, { id })).by).toEqual(["first"]);
});

test("a job is fetched with its key while that key is marked, and the calls stay where they are", async () => {
	const { asked, written } = await fired();

	const { answer, by } = await asked(status, { id });

	expect(by).toEqual(["first"]);
	expect(answer.result.content).toEqual([{ type: "text", text: "answer from first" }]);
	expect(written()).toContain("firecrawl key L1 marked exhausted");
	expect((await asked("search", {})).by).toEqual(["second"]);
});

test("a job's call that fails is not repeated on another key", async () => {
	const { asked, first, stand } = await fired();
	first.door = spentDoor;

	const { answer } = await asked(status, { id });

	expect(answer.result.isError).toBe(true);
	expect(answer.result.content.at(-1).text).toBe("[Hub] this firecrawl job belongs to key L1, which is exhausted.");
	expect(stand.requests.filter((r) => r.method === "tools/call" && r.body!.includes(status))).toHaveLength(1);
});

test("a job whose key is gone says which key it needs", async () => {
	const { asked, keys, keysFile } = await fired();
	writeFileSync(keysFile(), `L2=${keys[1]}\n`);

	const { answer, by } = await asked(status, { id });

	expect(by).toEqual([]);
	expect(answer.result.content).toEqual([
		{ type: "text", text: "[Hub] this firecrawl job belongs to key L1, which is not in the keys file." },
	]);
});

test("a job number inside unrelated text does not steer a call", async () => {
	const { asked } = await fired();

	expect((await asked("firecrawl_search", { query: `what is ${id} about` })).by).toEqual(["second"]);
	expect((await asked("firecrawl_search", { query: `"${id}"` })).by).toEqual(["second"]);
});

test("a job number that is one part of an address in the request steers it", async () => {
	const { asked } = await fired();
	const address = (rest: string) => ({ url: `https://api.example.com${rest}` });

	expect((await asked("firecrawl_scrape", address(`/v2/crawl/${id}/errors`))).by).toEqual(["first"]);
	expect((await asked("firecrawl_scrape", address(`/v2/crawl?id=${id}`))).by).toEqual(["first"]);
	expect((await asked("firecrawl_scrape", address(`/v2/crawl/x${id}`))).by).toEqual(["second"]);
});

test("a job record ends a week after its last use, and each use starts the week again", async () => {
	const { asked, home, restart } = await fired();
	const file = join(home, ".rigor", "hub", "jobs.json");
	/** Sets the last use of each record this many days back, as days going by would, for a Hub that reads them anew. */
	const pass = async (days: number) => {
		const saved = JSON.parse(readFileSync(file, "utf8")) as Record<string, { used: number }>;
		for (const record of Object.values(saved)) record.used -= days * 864e5;
		writeFileSync(file, JSON.stringify(saved));
		await restart();
	};

	await pass(6);
	expect((await asked(status, { id })).by).toEqual(["first"]);
	await pass(6); // twelve days after the job started, and six after its last use
	expect((await asked(status, { id })).by).toEqual(["first"]);
	await pass(7.1);

	expect((await asked(status, { id })).by).toEqual(["second"]);
});

test("the job records hold no key", async () => {
	const { written, keys } = await fired();

	for (const key of keys) expect(written()).not.toContain(key);
});

test("a job started on the plain route is fetched there and by a tool with its key", async () => {
	const { give, stand, http, restart } = await rig({ service: "exa" });
	const run = "agent_run_made-up";
	const first: Account = {
		name: "first",
		api: { status: 200, body: JSON.stringify({ id: run }), headers: { "content-type": "application/json" } },
	};
	const second: Account = { name: "second" };
	give([first, second]);
	await http("/exa/api/agent/runs", { method: "POST", body: "{}" });
	first.api = spentDoor;
	await http("/exa/api/search", { method: "POST", body: "{}" });
	delete first.api;
	await restart();

	const before = stand.calls().length;
	await http(`/exa/api/agent/runs/${run}`);
	await http(`/exa/api/agent/runs?runId=${run}`);
	await http("/exa/api/search", { method: "POST", body: JSON.stringify({ previousRunId: run }) });
	await http("/exa/api/search", { method: "POST", body: JSON.stringify({ query: `about ${run}` }) });

	expect(stand.calls().slice(before)).toEqual(["first", "first", "first", "second"]);
});

test("a job on the plain route whose key is gone answers 503 and says which key it needs", async () => {
	const { give, http, keysFile } = await rig({ service: "exa" });
	const run = "agent_run_made-up";
	const api = { status: 200, body: JSON.stringify({ id: run }), headers: { "content-type": "application/json" } };
	const [, other] = give([{ name: "first", api }, { name: "second" }]);
	await http("/exa/api/agent/runs", { method: "POST", body: "{}" });
	writeFileSync(keysFile(), `L2=${other}\n`);

	const r = await http(`/exa/api/agent/runs/${run}`);

	expect(r.status).toBe(503);
	expect(r.body).toContain("[Hub] this exa job belongs to key L1, which is not in the keys file.");
});

const browser = "scraping_browser_navigate";
const ended = "[Hub] the brightdata browser session ended with key L1. Open a new one.";

/** The texts of a tool call on Bright Data. */
async function browsing() {
	const it = await rig({ service: "brightdata", settings: { holdMs: 0 } });
	const first: Account = { name: "first" };
	it.give([first, { name: "second" }]);
	const call = async (name: string): Promise<string[]> =>
		(await it.rpc("tools/call", { name, arguments: {} }, "brightdata")).result.content.map((c: any) => c.text);
	const switchAway = async () => {
		await settled();
		Object.assign(first, { door: spentDoor, credits: 0, free: 0 });
		return call("search_engine");
	};
	return { ...it, first, call, switchAway };
}

test("the first browser call after a switch says that the browser session ended", async () => {
	const { call, switchAway, restart } = await browsing();
	expect(await call(browser)).toEqual(["answer from first"]);
	expect(await switchAway()).toEqual(["answer from second"]);
	await restart();

	expect(await call(browser)).toEqual(["answer from second", ended]);
	expect(await call(browser)).toEqual(["answer from second"]);
});

test("the browser line names the key by the label it has now", async () => {
	const { call, switchAway, keysFile } = await browsing();
	await call(browser);
	await switchAway();
	writeFileSync(keysFile("brightdata"), readFileSync(keysFile("brightdata"), "utf8").replace("L1=", "main="));

	expect(await call(browser)).toEqual(["answer from second", ended.replace("key L1", "key main")]);
});

test("a browser call that is itself repeated on the next key says it too", async () => {
	const { call, stand } = await browsing();
	await call(browser);
	await settled();
	Object.assign(stand.accounts.values().next().value!, { door: spentDoor, credits: 0, free: 0 });

	expect(await call(browser)).toEqual(["answer from second", ended]);
});

test("nothing is said of a browser when no browser tool ran on the old key", async () => {
	const { call, switchAway } = await browsing();
	await call("search_engine");
	await switchAway();

	expect(await call(browser)).toEqual(["answer from second"]);
});

test("a long browser call that ends after the switch says nothing, and leaves the record alone", async () => {
	const { call, switchAway, first, stand } = await browsing();
	await call(browser);
	let release = () => {};
	first.hold = new Promise<void>((done) => release = done);
	const long = call(browser);
	while (stand.calls().length < 2) await Bun.sleep(10);
	await switchAway();
	expect(await call(browser)).toEqual(["answer from second", ended]);

	release();

	expect(await long).toEqual(["answer from first"]);
	expect(await call(browser)).toEqual(["answer from second"]);
});

const failedCalls: [how: string, reply: Reply][] = [
	["a tool error", toolError("Navigation timed out")],
	["HTTP 500", { status: 500, body: "boom" }],
	["a dropped connection", { status: 200, body: [""], drop: true }],
];
for (const [how, reply] of failedCalls) {
	test(`a first browser call that fails with ${how} counts as run on its key`, async () => {
		const { call, first } = await browsing();
		Object.assign(first, { call: reply, credits: 0, free: 0 });

		expect((await call(browser)).join()).toContain("may already have run");

		expect(await call(browser)).toEqual(["answer from second", ended]);
	});
}

test("a browser call that fails on the new key, through no fault of the key, still says it", async () => {
	const { call, switchAway, stand } = await browsing();
	await call(browser);
	await switchAway();
	[...stand.accounts.values()][1]!.call = toolError("Navigation timed out");

	expect(await call(browser)).toEqual(["Navigation timed out", ended]);
});

const refusals: [how: string, account: Partial<Account>][] = [
	["a usage limit while credit shows", { call: documented.brightdataLimit }],
	["a usage limit while no balance is read", { call: documented.brightdataLimit, usage: 500 }],
	["HTTP 429", { call: { status: 429, body: "slow down" } }],
];
for (const [how, account] of refusals) {
	test(`a first browser call refused with ${how} never ran, so nothing is said of it later`, async () => {
		const { call, send, first, switchAway } = await browsing();
		Object.assign(first, account);
		// Sent raw: a refusal over HTTP comes back as the service worded it.
		await send("tools/call", { name: browser, arguments: {} }, "brightdata");
		delete first.call;
		delete first.usage;
		await switchAway();

		expect(await call(browser)).toEqual(["answer from second"]);
	});
}

test("a browser call that finds every key asleep never ran, so nothing is said of it later", async () => {
	const { call, stand } = await browsing();
	for (const account of stand.accounts.values()) account.call = recorded.asleep;
	await call(browser);
	for (const account of stand.accounts.values()) delete account.call;

	expect(await call(browser)).toEqual(["answer from first"]);
});

test("a browser call that every key refused never ran, so nothing is said of it later", async () => {
	const { call, stand, give } = await browsing();
	for (const account of stand.accounts.values()) Object.assign(account, { door: spentDoor, credits: 0, free: 0 });
	await call(browser);
	give([{ name: "third" }]);

	expect(await call(browser)).toEqual(["answer from third"]);
});

const json = { "content-type": "application/json" };

/** Exa's plain API, whose first key has answered one request and is then used up. */
async function plainStarted(path: string, reply: Http) {
	const it = await rig({ service: "exa" });
	const first: Account = { name: "first", api: reply };
	it.give([first, { name: "second" }]);
	await it.http(`/exa/api${path}`, { method: "POST", body: "{}" });
	first.api = spentDoor;
	await it.http("/exa/api/search", { method: "POST", body: "{}" });
	delete first.api;
	/** Which key a later request goes to. */
	const by = async (path: string) => {
		const before = it.stand.calls().length;
		await it.http(`/exa/api${path}`);
		return it.stand.calls().slice(before);
	};
	return { ...it, by };
}

test("a webset is fetched with its key", async () => {
	const webset = "webset_made-up";
	const reply = { status: 201, body: JSON.stringify({ id: webset }), headers: json };
	const { by } = await plainStarted("/websets/v0/websets", reply);

	expect(await by(`/websets/v0/websets/${webset}/items`)).toEqual(["first"]);
});

test("an agent run told in a stream of events is fetched with its key, and an event's own number steers nothing", async () => {
	const event = (number: string, name: string, data: object) =>
		`id: ${number}\ndata: ${JSON.stringify({ id: number, event: name, data, createdAt: "2026-01-01" })}\n\n`;
	const run = "agent_run_made-up";
	const reply = streamed([event("1", "agent_run.created", { id: run }), event("2", "agent_run.started", {})]);
	const { by } = await plainStarted("/agent/runs", reply);

	expect(await by(`/agent/runs/${run}`)).toEqual(["first"]);
	expect(await by("/agent/runs?limit=1")).toEqual(["second"]);
});

test("a job record that could not be written is written once it can be", async () => {
	const it = await rig({ service: "firecrawl" });
	const first: Account = { name: "first", call: crawl };
	it.give([first, { name: "second" }]);
	const own = join(it.home, ".rigor", "hub");
	mkdirSync(join(own, "jobs.json.tmp"), { recursive: true });
	await it.rpc("tools/call", { name: "firecrawl_crawl" }, "firecrawl");
	rmdirSync(join(own, "jobs.json.tmp"));
	for (let i = 0; i < 300 && !existsSync(join(own, "jobs.json")); i++) await Bun.sleep(10);
	await it.restart();
	Object.assign(first, { door: spentDoor, credits: 0 });
	delete first.call;
	await it.rpc("tools/call", { name: "firecrawl_search" }, "firecrawl");
	delete first.door;

	const before = it.stand.calls().length;
	await it.rpc("tools/call", { name: status, arguments: { id } }, "firecrawl");

	expect(it.stand.calls().slice(before)).toEqual(["first"]);
});

test("a job file that is cut short is set aside, and the Hub carries on", async () => {
	const { home, restart, asked, written } = await fired();
	writeFileSync(join(home, ".rigor", "hub", "jobs.json"), "{\"firecrawl ");
	await restart();

	expect((await asked(status, { id })).by).toEqual(["second"]);
	expect(written()).toContain("could not be read");
});

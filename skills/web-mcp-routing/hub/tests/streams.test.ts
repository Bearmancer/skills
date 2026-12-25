// The two kinds of GET: a stream to listen on, and the rest of a stream that was cut.
import { expect, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync, rmdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { lastMessage, rig } from "./harness";
import { mayHaveRun } from "./lines";
import { type Account, type Http, progress, recorded, streamed, untied } from "./stand-in";

/** The start of a stream that can be resumed: progress under the event number 7. */
const begun = `id: 7\n${progress}`;
const cut = streamed([begun], true);
const event = (id: number, body: object) =>
	`id: ${id}\nevent: message\ndata: ${JSON.stringify({ jsonrpc: "2.0", id: 7, ...body })}\n\n`;
const rest = streamed(event(8, { result: { content: [{ type: "text", text: "the paid result" }] } }));

/** A Hub whose first key's call was cut off, with the calls then moved to the second key. */
async function cutOff(first: Partial<Account> = {}) {
	const it = await rig({ settings: { holdMs: 0 } });
	const account = { name: "first", credits: 0, call: cut, listen: rest, ...first };
	const keys = it.give([account, { name: "second" }]);
	const sent = await it.send("tools/call", { name: "tavily_search" });
	const resume = (headers: Record<string, string> = {}) =>
		it.http("/tavily", { method: "GET", headers: { "last-event-id": "7", ...headers } });
	return { ...it, keys, sent, resume, account };
}

test("a cut stream that the app can resume gets no answer in its place, and the key is judged", async () => {
	const { sent, search, stand, written } = await cutOff();

	expect(sent.body).toBe(begun);
	expect(written()).toContain("tavily key L1 marked exhausted");
	expect(await search()).toEqual(["answer from second"]);
	expect(stand.calls()).toEqual(["first", "second"]);
});

test("the rest of a cut stream is fetched with the key it began on, also after a switch and a restart", async () => {
	const { resume, search, restart, stand } = await cutOff();
	await search();
	await restart();

	const reply = await resume();

	expect(lastMessage(reply.body).result.content).toEqual([{ type: "text", text: "the paid result" }]);
	expect(stand.requests.at(-1)!.account).toBe("first");
});

test("an event the app has been given can be resumed, however soon after its stream the Hub is ended", async () => {
	const { resume, restart } = await cutOff();
	await restart();

	expect(lastMessage((await resume()).body).result.content[0].text).toBe("the paid result");
});

/** A stream that has given event 7, and whose app goes while the Hub judges the answer that follows. The calls have
 *  then moved to the second key. */
async function goneWhileJudged(answer: string, credits?: number) {
	const it = await rig({ settings: { holdMs: 0 } });
	const account: Account = { name: "first", credits, readMs: 300, call: streamed([begun, answer]), listen: rest };
	it.give([account, { name: "second" }]);
	const app = new AbortController();
	const reply = await it.open("tools/call", { name: "tavily_search" }, app.signal);
	const reader = reply.body!.getReader();
	await reader.read();
	while (!it.stand.reads.length) await Bun.sleep(10);
	app.abort();
	// Held until here: a reader that is dropped may be collected, and its connection closed with it.
	await reader.read().catch(() => {});
	await Bun.sleep(500);
	Object.assign(account, { credits: 0, call: recorded.tavilySpent });
	await it.search();
	const resume = () => it.http("/tavily", { method: "GET", headers: { "last-event-id": "7" } });
	return { ...it, resume };
}

const failed = { result: { isError: true, content: [{ type: "text", text: "boom" }] } };
const unnumbered = (body: object) => event(8, body).replace("id: 8\n", "");
const judgedAnswers: [what: string, answer: string, credits?: number][] = [
	["a numbered answer", event(8, failed)],
	["an answer without a number", unnumbered(failed)],
	["a refusal that would be repeated", event(8, recorded.tavilySpent), 0],
];
for (const [what, answer, credits] of judgedAnswers) {
	test(`an app that goes while ${what} is judged can still resume from the event it has`, async () => {
		const { resume, stand } = await goneWhileJudged(answer, credits);

		const reply = await resume();

		expect(stand.requests.at(-1)!.account).toBe("first");
		expect(lastMessage(reply.body).result.content[0].text).toBe("the paid result");
	});
}

/** The starts of further events of a stream, numbered from 8 up. */
const further = (count: number) => Array.from({ length: count }, (_, at) => `id: ${at + 8}\n${progress}`);

test("the last several numbers of a stream stay known, a number given twice counting once", async () => {
	const call = streamed([begun, begun, ...further(7)], true);
	const { resume, search, restart, stand } = await cutOff({ call });
	await search();
	await restart();

	const reply = await resume();

	expect(stand.requests.at(-1)!.account).toBe("first");
	expect(lastMessage(reply.body).result.content[0].text).toBe("the paid result");
});

/** The stream records on disk; none before the file is first written. */
function onDisk(home: string): object {
	const file = join(home, ".rigor", "hub", "streams.json");
	return existsSync(file) ? JSON.parse(readFileSync(file, "utf8")) : {};
}

test("the number of an event in a running stream is on disk while the stream runs", async () => {
	const { give, open, home } = await rig();
	give([{ name: "first", call: streamed([begun, ...Array<string>(100).fill(": still running\n\n")]) }]);
	const reply = await open("tools/call", { name: "tavily_search" });
	const reader = reply.body!.getReader();
	await reader.read();

	for (let i = 0; i < 100 && !Object.keys(onDisk(home)).length; i++) await Bun.sleep(10);

	expect(Object.keys(onDisk(home))).toEqual(["tavily  7"]);
	await reader.cancel();
});

test("thousands of numbered events are carried about as fast as unnumbered ones, with thousands of records kept", async () => {
	const note = { method: "notifications/progress", params: { progress: 1 } };
	const answer = { result: { content: [] } };
	const { give, send, home, restart } = await rig();
	const record = { key: "tavily/000000000000", label: "L1", request: 1, method: "tools/call", used: Date.now() };
	const kept = Object.fromEntries(Array.from({ length: 8000 }, (_, at) => [`tavily other ${at}`, record]));
	const old = { ...record, used: 0 };
	writeFileSync(join(home, ".rigor", "hub", "streams.json"), JSON.stringify({ ...kept, "tavily old": old }));
	await restart();
	/** How long a call takes whose stream holds 3,000 events before its answer. */
	async function carried(numbered: boolean) {
		const events = [...Array.from({ length: 3000 }, (_, at) => event(at, note)), event(3000, answer)].join("");
		give([{ name: "first", call: streamed(numbered ? events : events.replace(/^id: .*\n/gm, "")) }]);
		const from = performance.now();
		await send("tools/call", { name: "tavily_search" });
		return performance.now() - from;
	}

	const unnumbered = await carried(false);

	// A file written for each event, or every record looked at, would add some seconds.
	expect(await carried(true)).toBeLessThan(unnumbered + 1500);
	// What has aged out is dropped all the same.
	expect(Object.keys(onDisk(home))).not.toContain("tavily old");
});

test("a record whose write failed is written as its stream ends, without waiting for the retry", async () => {
	const { give, open, home, written } = await rig();
	const file = join(home, ".rigor", "hub", "streams.json");
	// A folder where the new file goes makes the write fail.
	mkdirSync(`${file}.tmp`, { recursive: true });
	give([{ name: "first", call: streamed([begun, ...Array<string>(200).fill(": still running\n\n")]) }]);
	const app = new AbortController();
	const reply = await open("tools/call", { name: "tavily_search" }, app.signal);
	const reader = reply.body!.getReader();
	await reader.read();
	for (let i = 0; i < 100 && !written().includes("cannot write its streams"); i++) await Bun.sleep(10);
	rmdirSync(`${file}.tmp`);

	app.abort();
	await reader.read().catch(() => {});

	// The retry comes a second after the write that failed: the end of the stream does not wait for it.
	for (let i = 0; i < 40 && !existsSync(file); i++) await Bun.sleep(10);
	expect(Object.keys(onDisk(home))).toEqual(["tavily  7"]);
});

test("no more than eight numbers of a stream are kept", async () => {
	const { give, send, home } = await rig();
	give([{ name: "first", call: streamed([begun, ...further(20)], true) }]);

	await send("tools/call", { name: "tavily_search" });

	expect(Object.keys(onDisk(home))).toEqual(Array.from({ length: 8 }, (_, at) => `tavily  ${at + 20}`));
});

test("a stream that has been answered is forgotten a moment later, not at once", async () => {
	const note = { method: "notifications/progress", params: { progress: 1 } };
	const call = streamed([event(1, note) + event(2, note) + event(3, { result: { content: [] } })]);
	const { give, send, home } = await rig({ env: { HUB_FORGET_MS: "500" } });
	give([{ name: "first", call }]);

	await send("tools/call", { name: "tavily_search" });

	expect(Object.keys(onDisk(home))).toEqual(["tavily  1", "tavily  2", "tavily  3"]);
	for (let i = 0; i < 200 && Object.keys(onDisk(home)).length; i++) await Bun.sleep(10);
	expect(onDisk(home)).toEqual({});
});

test("the number a stream is resumed from is not forgotten while the resumed stream runs", async () => {
	const call = streamed([event(7, { result: { content: [] } })]);
	const listen = streamed(Array<string>(25).fill(": still running\n\n"), true);
	const { give, send, http, home } = await rig({ env: { HUB_FORGET_MS: "300" } });
	give([{ name: "first", call, listen }]);
	await send("tools/call", { name: "tavily_search" });

	await http("/tavily", { method: "GET", headers: { "last-event-id": "7" } });

	expect(Object.keys(onDisk(home))).toEqual(["tavily  7"]);
});

test("an event numbered after the answer leaves no record", async () => {
	const note = { method: "notifications/progress", params: { progress: 1 } };
	const call = streamed([event(1, note) + event(2, { result: { content: [] } }) + event(3, note)]);
	const { give, send, home } = await rig({ env: { HUB_FORGET_MS: "100" } });
	give([{ name: "first", call }]);

	await send("tools/call", { name: "tavily_search" });

	for (let i = 0; i < 100 && Object.keys(onDisk(home)).length; i++) await Bun.sleep(10);
	expect(onDisk(home)).toEqual({});
});

test("a number used again is not forgotten by the timer its earlier use set", async () => {
	const { give, send, home } = await rig({ env: { HUB_FORGET_MS: "300" }, settings: { holdMs: 0 } });
	const again = streamed([begun, ...Array<string>(25).fill(": still running\n\n")], true);
	const first = { name: "first", credits: 0, call: streamed([begun, event(8, recorded.tavilySpent)]) };
	give([first, { name: "second", call: again }]);

	await send("tools/call", { name: "tavily_search" });

	expect(onDisk(home)).toMatchObject({ "tavily  7": { label: "L2" } });
});

test("the rest of a stream whose key is gone says which key it needs", async () => {
	const { resume, keys, keysFile } = await cutOff();
	writeFileSync(keysFile(), `L2=${keys[1]}\n`);

	const reply = await resume();

	expect(lastMessage(reply.body)).toEqual({
		jsonrpc: "2.0",
		id: 7,
		result: {
			isError: true,
			content: [{
				type: "text",
				text: "[Hub] this tavily job belongs to key L1, which is not in the keys file.",
			}],
		},
	});
});

test("a refusal in the rest of a stream is not repeated on another key", async () => {
	const spent = streamed(event(8, recorded.tavilySpent));
	const { resume, stand } = await cutOff({ listen: spent });

	const reply = await resume();

	expect(lastMessage(reply.body).result.content.at(-1).text).toBe(
		"[Hub] this tavily job belongs to key L1, which is exhausted.",
	);
	expect(stand.calls()).toEqual(["first"]);
});

test("the rest of a stream that is cut again is still left for the app to fetch", async () => {
	const again = streamed([`id: 8\n${progress}`], true);
	const { resume, stand, account, keys } = await cutOff({ listen: again });

	expect((await resume()).body).toBe(`id: 8\n${progress}`);
	stand.accounts.set(keys[0]!, { ...account, listen: rest });
	const reply = await resume({ "last-event-id": "8" });

	expect(lastMessage(reply.body).result.content[0].text).toBe("the paid result");
});

test("under a protocol revision with nothing to resume, a cut numbered stream is answered", async () => {
	const { give, send } = await rig();
	give([{ name: "first", credits: 0, call: cut }, { name: "second" }]);

	const { body } = await send("tools/call", { name: "tavily_search" }, "tavily", {
		"mcp-protocol-version": "2026-07-28",
	});

	expect(lastMessage(body).result.content.at(-1).text).toBe(mayHaveRun("tavily", "exhausted"));
});

test("a stream to listen on passes through", async () => {
	const { give, http } = await rig();
	const listen = streamed("event: message\ndata: {\"jsonrpc\":\"2.0\",\"method\":\"notifications/message\"}\n\n");
	give([{ name: "first", listen }]);

	const reply = await http("/tavily", { method: "GET" });

	expect([reply.status, reply.body]).toEqual([200, listen.body as string]);
});

const refusals: [string, Http][] = [
	["HTTP 401", { status: 401, body: "who" }],
	["HTTP 403", { status: 403, body: "no" }],
	["HTTP 500", { status: 500, body: "boom" }],
];
for (const [what, door] of refusals) {
	test(`a stream to listen on that the service fails with ${what} is answered 405`, async () => {
		const { give, http } = await rig();
		give([{ name: "first", door }]);

		expect((await http("/tavily", { method: "GET" })).status).toBe(405);
	});
}

test("a stream to listen on with no keys file is answered 405", async () => {
	const { give, keysFile, http } = await rig();
	give([{ name: "first" }]);
	rmSync(keysFile());

	expect((await http("/tavily", { method: "GET" })).status).toBe(405);
});

const rate = "Rate limit of 100 a minute";
const wording = "This request exceeds your plan's set usage limit.";
const stray = (message: string, id?: number) => `event: message\ndata: ${untied(message, id)}\n\n`;

for (
	const [how, call] of [
		["ends", streamed([progress, stray(rate)])],
		["is cut", streamed([progress, stray(rate)], true)],
		["ends, though the app could have resumed it,", streamed([begun, stray(rate)])],
	] as const
) {
	test(`a call's stream that ${how} with only an error that names no request has that for its answer`, async () => {
		const { give, send, written } = await rig();
		give([{ name: "first", call }]);

		const { body } = await send("tools/call", { name: "tavily_search" });

		expect(lastMessage(body)).toEqual({ jsonrpc: "2.0", id: 7, error: { code: -32029, message: rate } });
		expect(written()).not.toContain("marked");
	});
}

for (
	const [when, later] of [
		["and nothing more", []],
		["and then more progress", [`id: 8\n${progress}`]],
	] as const
) {
	test(`a cut stream that the app can resume, with an error that names no request ${when}, gets no answer`, async () => {
		const call = streamed([begun, stray(rate), ...later], true);
		const { give, send, http } = await rig();
		give([{ name: "first", call, listen: rest }]);

		const { body } = await send("tools/call", { name: "tavily_search" });

		expect(body).toBe([begun, ...later].join(""));
		const resumed = await http("/tavily", { method: "GET", headers: { "last-event-id": "7" } });
		expect(lastMessage(resumed.body).result.content[0].text).toBe("the paid result");
	});
}

test("of two errors that name no request the first is the answer, and each is logged without a key", async () => {
	const { give, send, written } = await rig();
	const [key] = give([{ name: "first", call: streamed([progress, stray(`${rate} {key}`), stray("and again")]) }]);

	const { body } = await send("tools/call", { name: "tavily_search" });

	expect(lastMessage(body).error.message).toBe(`${rate} [key]`);
	expect(written()).toContain(
		`tavily: held back an error that names no request: {"code":-32029,"message":"${rate} [key]"}`,
	);
	expect(written()).toContain(
		"tavily: held back an error that names no request: {\"code\":-32029,\"message\":\"and again\"}",
	);
	expect(written()).not.toContain(key);
});

test("a long error held back is cut short in the log, after the key in it is taken out", async () => {
	const { give, send, written } = await rig();
	// The key stands where the line is cut: cut first, its start would be left in the log.
	const message = `${"x".repeat(470)}{key}${"y".repeat(2000)}`;
	give([{ name: "first", call: streamed([progress, stray(message)]) }]);

	const { body } = await send("tools/call", { name: "tavily_search" });

	const [line] = written().match(/held back an error .*/)!;
	expect(line.length).toBeLessThan(600);
	expect(line).not.toContain("tvly");
	expect(lastMessage(body).error.message).toEndWith("y".repeat(2000));
});

test("an error in a call's stream that names another request passes as it came, and is not the answer", async () => {
	const { give, send, written } = await rig();
	give([{ name: "first", call: streamed([progress, stray(wording, 3)]) }]);

	const { body } = await send("tools/call", { name: "tavily_search" });

	expect(body).toStartWith(progress + stray(wording, 3));
	expect(lastMessage(body)).toMatchObject({ id: 7, result: { isError: true } });
	expect(body).not.toContain("in doubt");
	expect(written()).not.toContain("marked");
});

test("a refusal wording in such an error of a stream is read, and the call repeated", async () => {
	const { give, send } = await rig();
	give([{ name: "first", credits: 0, call: streamed([progress, stray(wording)]) }, { name: "second" }]);

	const { body } = await send("tools/call", { name: "tavily_search" });

	expect(lastMessage(body).result.content).toEqual([{ type: "text", text: "answer from second" }]);
	expect(body).not.toContain(wording);
});

test("an answer with the request's number wins over an error that names no request", async () => {
	const answer = event(8, { result: { content: [] } });
	const { give, send, written } = await rig();
	give([{ name: "first", credits: 0, call: streamed([stray(wording), answer]) }]);

	const { body } = await send("tools/call", { name: "tavily_search" });

	expect(body).toBe(answer);
	expect(written()).not.toContain("marked");
});

test("a stream to listen on is never touched by an error that names another request", async () => {
	const listen = [
		stray(rate, 3),
		"event: message\ndata: {\"jsonrpc\":\"2.0\",\"method\":\"notifications/message\"}\n\n",
	];
	const { give, http } = await rig();
	give([{ name: "first", listen: streamed(listen) }]);

	const reply = await http("/tavily", { method: "GET" });

	expect([reply.status, reply.body]).toEqual([200, listen.join("")]);
});

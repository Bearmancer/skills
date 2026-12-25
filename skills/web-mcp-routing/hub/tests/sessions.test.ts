// The sessions an app holds with a service: the Hub opens them itself for another key, or anew when one is lost.
import { expect, test } from "bun:test";
import { writeFileSync } from "node:fs";
import { lastMessage, rig } from "./harness";
import { LIMIT } from "./lines";
import { type Account, type Http, progress, recorded, streamed, untied } from "./stand-in";

const search = { name: "tavily_search" };

/** A connected app on the first of two keys. */
async function connected(accounts: Account[] = [{ name: "first", credits: 0 }, { name: "second" }], stream = false) {
	const it = await rig({ settings: { holdMs: 0 } });
	it.stand.state.sessions = true;
	it.stand.state.stream = stream;
	const keys = it.give(accounts);
	const app = await it.connect();
	/** What one account was sent from now on. */
	const mark = it.stand.requests.length;
	const since = (account?: string) =>
		it.stand.requests.slice(mark).filter((request) => !account || request.account === account);
	const methods = (account?: string) => since(account).map((request) => request.method);
	const text = async () => {
		const { body } = await app.send("tools/call", search);
		const reply = body.startsWith("event:") ? lastMessage(body) : JSON.parse(body);
		return reply.result.content.map((block: { text: string }) => block.text);
	};
	return { ...it, keys, app, since, methods, text, accounts };
}
/** The next call finds the first key used up, so the calls move to the second. */
const spend = (accounts: Account[]) => accounts[0]!.call = recorded.tavilySpent;

for (const stream of [false, true]) {
	const how = stream ? "streamed" : "plain";

	test(`after a switch the Hub opens the session itself, with the app's own handshake, ${how}`, async () => {
		const { accounts, app, stand, since, methods, text } = await connected(undefined, stream);
		spend(accounts);

		expect(await text()).toEqual(["answer from second"]);

		expect(methods("second")).toEqual(["initialize", "notifications/initialized", "tools/call"]);
		const [opened, ready, called] = since("second");
		expect(opened!.body).toBe(stand.requests[0]!.body!);
		expect(ready!.headers.get("mcp-protocol-version")).toBe("2025-11-25");
		expect(called!.headers.get("mcp-session-id")).not.toBe(app.session);

		expect(await text()).toEqual(["answer from second"]);
		expect(methods("second").slice(3)).toEqual(["tools/call"]);
		expect(since("second").at(-1)!.headers.get("mcp-session-id")).toBe(called!.headers.get("mcp-session-id"));
	});

	test(`a lost session is opened anew and the call sent once more, ${how}`, async () => {
		const { stand, methods, text } = await connected(undefined, stream);
		stand.sessions.clear();

		expect(await text()).toEqual(["answer from first"]);
		expect(methods()).toEqual(["tools/call", "initialize", "notifications/initialized", "tools/call"]);
	});
}

test("the rest of a stream whose session is lost is not asked of a new one", async () => {
	const call = streamed([`id: 7\n${progress}`], true);
	const { stand, app, methods, http } = await connected([{ name: "first", call }]);
	await app.send("tools/call", search);
	stand.sessions.clear();

	const r = await http("/tavily", {
		method: "GET",
		headers: { "mcp-session-id": app.session, "last-event-id": "7" },
	});

	expect(lastMessage(r.body).result.content[0].text).toContain("Session not found");
	expect(methods()).toEqual(["tools/call", "GET"]);
});

test("a stream to listen on whose session stays lost is answered 405", async () => {
	const { stand, accounts, app, methods, http } = await connected();
	stand.sessions.clear();
	accounts[0]!.forgets = true;

	const r = await http("/tavily", { method: "GET", headers: { "mcp-session-id": app.session } });

	expect(r.status).toBe(405);
	expect(methods()).toEqual(["GET", "initialize", "notifications/initialized", "GET"]);
});

/** The reply to every request of a key that turns each away with an error that names none. */
const turnsAway = (message: string): Http => ({
	status: 200,
	body: untied(message),
	headers: { "content-type": "application/json" },
});
const streamedAway = (message: string, drop?: boolean) =>
	streamed([`event: message\ndata: ${untied(message)}\n\n`], drop);

const rate = "Rate limit of 100 a minute";
for (
	const [how, door] of [
		["a whole reply", turnsAway(rate)],
		["a stream", streamedAway(rate)],
		["a stream that is cut", streamedAway(rate, true)],
	] as const
) {
	test(`an error that names no request, in ${how} to the session the Hub opens, is its answer`, async () => {
		const { accounts, app } = await connected([{ name: "first", credits: 0 }, { name: "second", door }]);
		spend(accounts);

		const reply = JSON.parse((await app.send("tools/call", search)).body);

		expect(reply.id).toBe(7);
		expect(reply.result.content[0].text).toContain(rate);
	});
}

const another = "This request exceeds your plan's set usage limit. Sent {key}";
for (
	const [how, door] of [
		["a whole reply", { ...turnsAway(another), body: untied(another, 3) }],
		["a stream", streamed([`event: message\ndata: ${untied(another, 3)}\n\n`])],
	] as const
) {
	test(`an error that names another request, in ${how} to the session the Hub opens, is told and not its answer`, async () => {
		const { accounts, text, seen, keys } = await connected([
			{ name: "first", credits: 0 },
			{ name: "second", door },
		]);
		spend(accounts);

		const said = another.replace("{key}", "[key]");
		expect(await text()).toEqual([`the service did not open a session: ${said}`]);
		for (const key of keys) expect(seen.join("")).not.toContain(key);
	});
}

test("an error held back where the Hub opens a session is logged without a key", async () => {
	const door = streamedAway("no room for {key}");
	const { accounts, text, written, keys } = await connected([
		{ name: "first", credits: 0 },
		{ name: "second", door },
	]);
	spend(accounts);
	await text();

	expect(written()).toContain(
		"tavily: held back an error that names no request: {\"code\":-32029,\"message\":\"no room for [key]\"}",
	);
	for (const key of keys) expect(written()).not.toContain(key);
});

test("a refusal wording in such an error is read where the Hub opens a session", async () => {
	const door = turnsAway("This request exceeds your plan's set usage limit.");
	const { accounts, text } = await connected([{ name: "first", credits: 0 }, { name: "second", door }, {
		name: "third",
	}]);
	spend(accounts);

	expect((await text())[1]).toBe(
		`[Hub] tavily key L2 is in doubt: ${LIMIT}. Now on L3. Retry once if that is safe.`,
	);
});

test("a restart followed by a switch keeps the app's session working", async () => {
	const { accounts, restart, methods, text } = await connected();
	spend(accounts);
	await restart();

	expect(await text()).toEqual(["answer from second"]);
	expect(methods("second")).toEqual(["initialize", "notifications/initialized", "tools/call"]);
});

test("the app keeps the one session number it was given", async () => {
	const { accounts, app } = await connected();
	spend(accounts);

	const { headers } = await app.send("tools/call", search);

	expect(headers.get("mcp-session-id")).toBe(app.session);
});

test("a second 404 goes back as a tool error, without a third try", async () => {
	const { stand, accounts, app, methods } = await connected();
	stand.sessions.clear();
	accounts[0]!.forgets = true;

	const { status, body } = await app.send("tools/call", search);

	expect(status).toBe(200);
	expect(JSON.parse(body).result.isError).toBe(true);
	expect(JSON.parse(body).result.content[0].text).toContain("Session not found");
	expect(methods().filter((method) => method === "tools/call")).toHaveLength(2);
});

test("a late 404 for a lost session leaves the session opened since in place", async () => {
	const { stand, app, methods, text, http } = await connected();
	let release = () => {};
	stand.state.late = { id: 8, until: new Promise<void>((done) => release = done) };
	stand.sessions.clear();
	const late = http("/tavily", {
		method: "POST",
		headers: { "mcp-session-id": app.session },
		body: JSON.stringify({ jsonrpc: "2.0", id: 8, method: "tools/call", params: search }),
	});
	while (!methods().length) await Bun.sleep(10);
	expect(await text()).toEqual(["answer from first"]);

	release();

	expect((await late).body).toContain("answer from first");
	expect(methods().filter((method) => method === "initialize")).toHaveLength(1);
});

test("a 404 for a session whose handshake the Hub never saw goes back as it is, so that the app connects again", async () => {
	const { stand, http, methods } = await connected();

	const r = await http("/tavily", {
		method: "POST",
		headers: { "mcp-session-id": "from-elsewhere" },
		body: JSON.stringify({ jsonrpc: "2.0", id: 7, method: "tools/call", params: search }),
	});

	expect(r.status).toBe(404);
	expect(r.body).toContain("Session not found");
	expect(methods()).toEqual(["tools/call"]);
	expect(stand.reads).toEqual([]);
});

test("a listing whose session is lost opens a new one, and is not served from the saved list", async () => {
	const { stand, accounts, app, methods } = await connected();
	await app.send("tools/list");
	stand.sessions.clear();
	accounts[0]!.tools = ["tavily_new"];

	const { body } = await app.send("tools/list");

	expect(JSON.parse(body).result.tools).toEqual([{ name: "tavily_new" }]);
	expect(methods().slice(1)).toEqual(["tools/list", "initialize", "notifications/initialized", "tools/list"]);
});

test("a listing whose session stays lost says so, and is not served from the saved list", async () => {
	const { stand, accounts, app } = await connected();
	await app.send("tools/list");
	stand.sessions.clear();
	accounts[0]!.forgets = true;

	const { body } = await app.send("tools/list");

	expect(JSON.parse(body).error.message).toContain("Session not found");
});

test("a listing that gets a 404 for an unknown session gets the 404, and not the saved list", async () => {
	const { app, http } = await connected();
	await app.send("tools/list");

	const r = await http("/tavily", {
		method: "POST",
		headers: { "mcp-session-id": "from-elsewhere" },
		body: JSON.stringify({ jsonrpc: "2.0", id: 7, method: "tools/list" }),
	});

	expect(r.status).toBe(404);
});

test("a key that cannot open a session is judged like any refusal, and the next one serves", async () => {
	const { accounts, text, stand } = await connected([
		{ name: "first", credits: 0 },
		{ name: "second", door: recorded.madeUpKey, usage: 401 },
		{ name: "third" },
	]);
	spend(accounts);

	expect(await text()).toEqual(["answer from third", "[Hub] tavily key L2 is invalid. Replace it."]);
	expect(stand.calls()).toEqual(["first", "third"]);
});

test("a call whose session cannot be opened was never sent, so nothing says that it may have run", async () => {
	const { accounts, text } = await connected([
		{ name: "first", credits: 0 },
		{ name: "second", door: { status: 500, body: "boom" }, credits: 0 },
		{ name: "third" },
	]);
	spend(accounts);

	expect(await text()).toEqual(["answer from third"]);
});

test("an app that ends its session ends every session the Hub opened for it", async () => {
	const { accounts, app, text, stand, http } = await connected();
	spend(accounts);
	await text();
	expect(stand.sessions.size).toBe(2);

	const r = await http("/tavily", { method: "DELETE", headers: { "mcp-session-id": app.session } });

	expect(r.status).toBe(200);
	for (let i = 0; i < 100 && stand.sessions.size; i++) await Bun.sleep(10);
	expect(stand.sessions.size).toBe(0);
});

test("an app that ends its session while the keys file is at fault is logged as ending nothing", async () => {
	const { app, keysFile, http, written, stand } = await connected();
	writeFileSync(keysFile(), "");

	const r = await http("/tavily", { method: "DELETE", headers: { "mcp-session-id": app.session } });

	expect(r.status).toBe(200);
	expect(written()).toContain(`tavily: session not ended at the service: cannot read ${keysFile()}`);
	expect(stand.sessions.size).toBe(1);
});

test("an app that ends its session after a key has left the file has that key's session logged as not ended", async () => {
	const { accounts, app, text, keys, keysFile, http, written, stand } = await connected();
	spend(accounts);
	await text();
	writeFileSync(keysFile(), `L2=${keys[1]}\n`);

	const r = await http("/tavily", { method: "DELETE", headers: { "mcp-session-id": app.session } });

	expect(r.status).toBe(200);
	const gone = new Bun.CryptoHasher("sha256").update(keys[0]!).digest("hex").slice(0, 12);
	expect(written()).toContain(`tavily: session not ended at the service: key ${gone} is not in the keys file`);
	expect(written()).not.toContain(keys[0]);
	for (let i = 0; i < 100 && stand.sessions.size > 1; i++) await Bun.sleep(10);
	expect([...stand.sessions.values()]).toEqual(["first"]);
});

test("no browser line follows a browser call whose session could not be opened", async () => {
	const { stand, give, connect } = await rig({ service: "brightdata", settings: { holdMs: 0 } });
	stand.state.sessions = true;
	const first: Account = { name: "first", call: recorded.asleep };
	const second: Account = { name: "second", initialized: { error: { code: -32603, message: "no room" } } };
	give([first, second, { name: "third" }]);
	const app = await connect();
	const browse = async () => {
		const { body } = await app.send("tools/call", { name: "scraping_browser_navigate" });
		return JSON.parse(body).result.content.map((block: { text: string }) => block.text);
	};
	expect((await browse()).join()).toContain("no room");
	delete second.initialized;
	second.call = recorded.asleep;

	expect(await browse()).toEqual(["answer from third"]);
});

test("a stream to listen on is opened in the session of the key it is sent with", async () => {
	const listen = streamed("event: message\ndata: {\"jsonrpc\":\"2.0\",\"method\":\"notifications/message\"}\n\n");
	const { accounts, app, text, methods, http } = await connected([
		{ name: "first", credits: 0 },
		{ name: "second", listen },
	]);
	spend(accounts);
	await text();

	const r = await http("/tavily", { method: "GET", headers: { "mcp-session-id": app.session } });

	expect([r.status, r.body]).toEqual([200, listen.body as string]);
	expect(methods("second").at(-1)).toBe("GET");
});

/** A call that the service holds until it is released. */
async function holding(first: Partial<Account> = {}) {
	let release = () => {};
	const held = new Promise<void>((done) => release = done);
	const it = await connected([{ name: "first", credits: 0, hold: held, ...first }, { name: "second" }]);
	const call = it.app.send("tools/call", search);
	while (!it.stand.calls().length) await Bun.sleep(10);
	const cancel = () =>
		it.http("/tavily", {
			method: "POST",
			headers: { "mcp-session-id": it.app.session },
			body: JSON.stringify({ jsonrpc: "2.0", method: "notifications/cancelled", params: { requestId: 7 } }),
		});
	return { ...it, call, cancel, release };
}

test("a cancel goes to the session that holds the request, also after the calls have moved on", async () => {
	const { accounts, app, call, cancel, release, since, http } = await holding();
	Object.assign(accounts[0]!, { door: { status: 402, body: "no credit left" } });
	// Another number than the held request's, as an app gives each of its requests.
	const moved = await http("/tavily", {
		method: "POST",
		headers: { "mcp-session-id": app.session },
		body: JSON.stringify({ jsonrpc: "2.0", id: 8, method: "tools/call", params: search }),
	});
	expect(moved.body).toContain("answer from second");
	delete accounts[0]!.door;

	const r = await cancel();

	expect(r.status).toBe(202);
	expect(since().at(-1)!.account).toBe("first");
	release();
	await call;
});

const endings: [what: string, reply: Http, body: string][] = [
	["ends its stream", streamed([progress]), progress],
	["cuts its stream", streamed([progress], true), progress],
	["answers 202 with nothing", { status: 202, body: "" }, ""],
];
for (const [what, reply, body] of endings) {
	test(`a cancelled call whose service ${what} without an answer marks and switches nothing`, async () => {
		const { call, cancel, release, stand, written } = await holding({ call: reply });
		await cancel();
		release();

		expect((await call).body).toBe(body);
		expect(stand.reads).toEqual([]);
		expect(stand.calls()).toEqual(["first"]);
		expect(written()).not.toMatch(/marked|now on key L2/);
	});
}

for (const stream of [false, true]) {
	const how = stream ? "streamed" : "plain";

	test(`a cancelled call that its key then refuses is not sent on the next, ${how}`, async () => {
		let release = () => {};
		const held = new Promise<void>((done) => release = done);
		const it = await connected([{ name: "first", credits: 0, hold: held }, { name: "second" }], stream);
		it.accounts[0]!.call = recorded.tavilySpent;
		const call = it.app.send("tools/call", search);
		while (!it.stand.calls().length) await Bun.sleep(10);
		await it.http("/tavily", {
			method: "POST",
			headers: { "mcp-session-id": it.app.session },
			body: JSON.stringify({ jsonrpc: "2.0", method: "notifications/cancelled", params: { requestId: 7 } }),
		});
		release();

		expect((await call).body).toBe(stream ? progress : "");
		expect(it.stand.calls()).toEqual(["first"]);
	});
}

/** A call that its key refuses, held where the Hub reads that key's balance to judge the refusal. */
async function judging(stream: boolean, signal?: AbortSignal) {
	const it = await connected([{ name: "first", credits: 0, readMs: 300 }, { name: "second" }], stream);
	spend(it.accounts);
	const headers = { "mcp-session-id": it.app.session };
	const post = (message: object, signal?: AbortSignal) =>
		it.http("/tavily", { method: "POST", headers, body: JSON.stringify({ jsonrpc: "2.0", ...message }), signal });
	const call = post({ id: 7, method: "tools/call", params: search }, signal);
	call.catch(() => {});
	while (!it.stand.reads.length) await Bun.sleep(10);
	/** The mark is made and, a moment later, the other key has still been sent nothing. */
	const leftAlone = async () => {
		for (let i = 0; i < 200 && !it.written().includes("tavily key L1 marked exhausted"); i++) await Bun.sleep(10);
		await Bun.sleep(200);
		expect(it.written()).toContain("tavily key L1 marked exhausted");
		expect(it.since("second")).toEqual([]);
	};
	return { post, call, leftAlone };
}

for (const stream of [false, true]) {
	const how = stream ? "streamed" : "plain";

	test(`a call cancelled while its refusal is judged opens no session on the next key, ${how}`, async () => {
		const { post, call, leftAlone } = await judging(stream);

		await post({ method: "notifications/cancelled", params: { requestId: 7 } });

		expect((await call).body).toBe(stream ? progress : "");
		await leftAlone();
	});

	test(`a call the app drops while its refusal is judged opens no session on the next key, ${how}`, async () => {
		const app = new AbortController();
		const { leftAlone } = await judging(stream, app.signal);

		app.abort();

		await leftAlone();
	});
}

/** A call that waits while the Hub reads a keys file again, since it came without the key in use. */
async function rereading(signal?: AbortSignal) {
	const it = await connected();
	writeFileSync(it.keysFile(), `L2=${it.keys[1]}\n`);
	const headers = { "mcp-session-id": it.app.session };
	const post = (message: object, signal?: AbortSignal) =>
		it.http("/tavily", { method: "POST", headers, body: JSON.stringify({ jsonrpc: "2.0", ...message }), signal });
	const call = post({ id: 7, method: "tools/call", params: search }, signal);
	call.catch(() => {});
	await Bun.sleep(300);
	return { ...it, post, call };
}

test("a call cancelled while the keys file is read again opens no session", async () => {
	const { post, call, since } = await rereading();

	await post({ method: "notifications/cancelled", params: { requestId: 7 } });

	expect((await call).status).toBe(202);
	expect(since()).toEqual([]);
});

test("a call the app drops while the keys file is read again opens no session", async () => {
	const app = new AbortController();
	const { since } = await rereading(app.signal);

	app.abort();
	await Bun.sleep(1200);

	expect(since()).toEqual([]);
});

test("a repeat's stream that nothing waits for any more is closed at the service", async () => {
	let release = () => {};
	const hold = new Promise<void>((done) => release = done);
	const refusal = `data: ${JSON.stringify({ jsonrpc: "2.0", id: 7, ...recorded.tavilySpent })}\n\n`;
	// Some seconds of a stream still running, so that only being closed ends it soon.
	const long = streamed([progress, ...Array<string>(200).fill(": still running\n\n")]);
	const { app, stand, http } = await connected([
		{ name: "first", credits: 0, call: streamed([refusal]) },
		{ name: "second", call: long, hold },
	]);
	const call = app.send("tools/call", search);
	while (!stand.calls().includes("second")) await Bun.sleep(10);
	await http("/tavily", {
		method: "POST",
		headers: { "mcp-session-id": app.session },
		body: JSON.stringify({ jsonrpc: "2.0", method: "notifications/cancelled", params: { requestId: 7 } }),
	});
	release();
	await call;

	// At once: a stream left unread is closed only much later, when its reply is cleared away.
	for (let i = 0; i < 30 && !stand.dropped.includes("second"); i++) await Bun.sleep(10);
	expect(stand.dropped).toContain("second");
});

test("a call cancelled while its session is opened is never sent", async () => {
	let release = () => {};
	const opening = new Promise<void>((done) => release = done);
	const { accounts, app, stand, since, http } = await connected([
		{ name: "first", credits: 0 },
		{ name: "second", opening },
	]);
	spend(accounts);
	const call = app.send("tools/call", search);
	while (!since("second").length) await Bun.sleep(10);
	await http("/tavily", {
		method: "POST",
		headers: { "mcp-session-id": app.session },
		body: JSON.stringify({ jsonrpc: "2.0", method: "notifications/cancelled", params: { requestId: 7 } }),
	});
	release();

	expect((await call).status).toBe(202);
	expect(stand.calls()).toEqual(["first"]);
});

test("a session opened while the app ends its own is ended too", async () => {
	let release = () => {};
	const opening = new Promise<void>((done) => release = done);
	const { accounts, app, stand, since, http } = await connected([
		{ name: "first", credits: 0 },
		{ name: "second", opening },
	]);
	spend(accounts);
	const call = app.send("tools/call", search);
	while (!since("second").length) await Bun.sleep(10);
	await http("/tavily", { method: "DELETE", headers: { "mcp-session-id": app.session } });
	release();
	await call;

	for (let i = 0; i < 100 && stand.sessions.size; i++) await Bun.sleep(10);
	expect([...stand.sessions.values()]).toEqual([]);
});

/** Waits for the service to be told that the second key's session is over. */
async function onlyFirstHeld({ sessions }: { sessions: Map<string, string> }) {
	for (let i = 0; i < 100 && [...sessions.values()].includes("second"); i++) await Bun.sleep(10);
	expect([...sessions.values()]).toEqual(["first"]);
}

const unusable: [what: string, account: Partial<Account>][] = [
	["its initialize answers an error", { initialized: { error: { code: -32603, message: "no room" } } }],
	["its initialize answers no result", { initialized: { result: undefined as unknown as object } }],
	// No reply at all to the word that the session is ready: the connection is closed, as a time limit would end it.
	["the connection drops on the word that it is ready", { ready: { status: 200, body: [], drop: true } }],
];
for (const [what, account] of unusable) {
	test(`a session the Hub opens is ended when ${what}`, async () => {
		const { accounts, app, stand } = await connected([
			{ name: "first", credits: 0 },
			{ name: "second", ...account },
		]);
		spend(accounts);

		await app.send("tools/call", search);

		expect(stand.calls()).toEqual(["first"]);
		await onlyFirstHeld(stand);
	});
}

/** A connected app whose calls move to a key that meets `ready` when its new session is told it is ready. */
async function readying(ready: Http) {
	const it = await connected([
		{ name: "first", credits: 0 },
		{ name: "second", ready, credits: 0 },
		{ name: "third" },
	]);
	spend(it.accounts);
	return it;
}

const notReady: [what: string, ready: Http][] = [
	["HTTP 429", { status: 429, body: "slow down" }],
	["HTTP 404", { status: 404, body: "gone" }],
	["a known wording", { status: 400, body: "This request exceeds your plan's set usage limit." }],
];
for (const [what, ready] of notReady) {
	test(`a key whose session is refused as not ready with ${what} has it ended, and the next key serves`, async () => {
		const { text, stand } = await readying(ready);

		expect(await text()).toEqual(["answer from third"]);
		expect(stand.calls()).toEqual(["first", "third"]);
		const held = () => [...stand.sessions.values()];
		for (let i = 0; i < 100 && held().includes("second"); i++) await Bun.sleep(10);
		expect(held()).toEqual(["first", "third"]);
	});
}

for (const status of [400, 500]) {
	test(`HTTP ${status} on the word that a session is ready refuses nothing, and the session is used`, async () => {
		const { text, stand } = await readying({ status, body: "boom" });

		expect(await text()).toEqual(["answer from second"]);
		expect([...stand.sessions.values()]).toEqual(["first", "second"]);
	});
}

test("a session number that holds a key is neither saved nor passed on", async () => {
	const it = await rig();
	it.stand.state.sessions = true;
	const [key] = it.give([{ name: "first", numbered: "session-{key}" }]);

	const app = await it.connect();

	expect(app.session).toBe("session-[key]");
	expect(it.written()).not.toContain(key);
});

test("a session the Hub opens whose number holds a key is neither saved nor used", async () => {
	const { accounts, text, stand, written, keys } = await connected([
		{ name: "first", credits: 0 },
		{ name: "second", numbered: "session-{key}" },
	]);
	spend(accounts);

	expect(await text()).toEqual(["the session number holds the key"]);
	expect(stand.calls()).toEqual(["first"]);
	for (const key of keys) expect(written()).not.toContain(key);
	await onlyFirstHeld(stand);
});

test("arguments nested without end are carried like any other", async () => {
	const { give, http } = await rig();
	give([{ name: "first" }]);
	const deep = "[".repeat(100_000) + "]".repeat(100_000);
	const body =
		`{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"name":"tavily_search","arguments":{"a":${deep}}}}`;

	const r = await http("/tavily", { method: "POST", body });

	expect(r.body).toContain("answer from first");
});

test("a key whose connection drops while its session is opened was sent nothing, and the next key serves", async () => {
	const { accounts, text, stand } = await connected([
		{ name: "first", credits: 0 },
		{ name: "second", door: { status: 200, body: ["{"], drop: true }, credits: 0 },
		{ name: "third" },
	]);
	spend(accounts);

	expect(await text()).toEqual(["answer from third"]);
	expect(stand.calls()).toEqual(["first", "third"]);
});

test("an app's answer to a request from the service goes to the key that sent the request", async () => {
	const asks = "event: message\ndata: {\"jsonrpc\":\"2.0\",\"id\":\"srv-1\",\"method\":\"elicitation/create\"}\n\n";
	const { accounts, app, text, since, http } = await connected([
		{ name: "first", credits: 0, listen: streamed(asks) },
		{ name: "second" },
	]);
	const headers = { "mcp-session-id": app.session };
	await http("/tavily", { method: "GET", headers });
	spend(accounts);
	await text();

	await http("/tavily", {
		method: "POST",
		headers,
		body: JSON.stringify({ jsonrpc: "2.0", id: "srv-1", result: {} }),
	});

	expect(since().at(-1)!.account).toBe("first");
});

test("a session that the service ended while the Hub was down is opened anew", async () => {
	const { restart, stand, text, methods } = await connected();
	await restart();
	stand.sessions.clear();

	expect(await text()).toEqual(["answer from first"]);
	expect(methods()).toEqual(["tools/call", "initialize", "notifications/initialized", "tools/call"]);
});

test("a session unused for longer than a record is kept is forgotten", async () => {
	const it = await rig({ env: { HUB_KEEP_MS: "300" } });
	it.stand.state.sessions = true;
	it.give([{ name: "first" }]);
	const app = await it.connect();
	await Bun.sleep(400);
	it.stand.sessions.clear();

	const { status } = await app.send("tools/call", search);

	expect(status).toBe(404);
});

test("the saved handshake holds no key", async () => {
	const { accounts, text, written, keys } = await connected();
	spend(accounts);
	await text();

	for (const key of keys) expect(written()).not.toContain(key);
});

test("both revisions of the protocol pass through", async () => {
	const { give, send, stand } = await rig();
	give([{ name: "first" }]);
	const headers = { "mcp-protocol-version": "2026-07-28", "mcp-method": "tools/call", "mcp-name": "tavily_search" };

	const { body } = await send("tools/call", search, "tavily", headers);

	expect(JSON.parse(body).result.content[0].text).toBe("answer from first");
	const sent = stand.requests.at(-1)!.headers;
	expect([sent.get("mcp-protocol-version"), sent.get("mcp-method"), sent.get("mcp-name")]).toEqual(
		Object.values(headers),
	);
});

test("a discovery request of the revision without sessions is judged, and repeated on the next key", async () => {
	const { give, rpc } = await rig();
	give([{ name: "first", door: recorded.madeUpKey, usage: 401 }, { name: "second" }]);

	const reply = await rpc("server/discover");

	expect(reply.error).toBeUndefined();
});

test("the revision without sessions lists tools, and its stream to hear of changes passes through", async () => {
	const { give, send } = await rig();
	const changes = "event: message\ndata: {\"jsonrpc\":\"2.0\",\"method\":\"notifications/tools/list_changed\"}\n\n"
		+ "event: message\ndata: {\"jsonrpc\":\"2.0\",\"id\":7,\"result\":{}}\n\n";
	give([{ name: "first", call: streamed(changes) }]);
	const headers = { "mcp-protocol-version": "2026-07-28" };

	const listed = await send("tools/list", {}, "tavily", headers);
	const heard = await send("subscriptions/listen", {}, "tavily", headers);

	expect(JSON.parse(listed.body).result.tools.length).toBeGreaterThan(0);
	expect(heard.body).toBe(changes);
});

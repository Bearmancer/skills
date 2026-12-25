// Exa's plain route: HTTP to the Hub, HTTPS to Exa, judged by the same verdict. 503 means the Hub has no usable key or
// cannot read the keys file; any other status is Exa's own, and the Hub's lines stand in the field `hub`.
import { expect, test } from "bun:test";
import { rmSync } from "node:fs";
import { rig } from "./harness";
import { invalid, noUsable, timeless } from "./lines";
import { type Account, documented, type Http, madeUp } from "./stand-in";

async function exa(...accounts: Account[]) {
	const it = await rig({ service: "exa" });
	const keys = it.give(accounts);
	const post = async (path = "/answer", body = "{\"query\":\"q\"}") => {
		const r = await it.http(`/exa/api${path}`, { method: "POST", body });
		return { status: r.status, body: JSON.parse(r.body), headers: r.headers };
	};
	return { ...it, keys, post };
}
const answerOf = (name: string) => ({ requestId: "made-up", results: [{ title: `answer from ${name}` }] });
const spent = documented.exaApiSpent;
const spentBody = JSON.parse(spent.body as string);

test("a request reaches Exa's API with the Hub's key, its path, query and body", async () => {
	const { stand, keys, post, http } = await exa({ name: "first" });

	expect(await post()).toMatchObject({ status: 200, body: answerOf("first") });
	await http("/exa/api/batches/b1?x=1", { headers: { "x-api-key": "of-the-caller" } });

	expect(stand.requests.map((r) => [r.method, r.body])).toEqual([
		["POST /answer", "{\"query\":\"q\"}"],
		["GET /batches/b1?x=1", undefined],
	]);
	expect(stand.requests.map((r) => r.headers.get("x-api-key"))).toEqual([keys[0]!, keys[0]!]);
});

test("row 1: an invalid key is repeated on the next one, and named in `hub`", async () => {
	const { stand, post } = await exa(madeUp("exa"), { name: "second" });

	const reply = await post();

	expect(reply).toMatchObject({ status: 200, body: { ...answerOf("second"), hub: invalid("exa") } });
	expect((await post()).body).toEqual(answerOf("second"));
	expect(stand.calls()).toEqual(["first", "second", "second"]);
});

test("row 3: a key with no credit is marked and the request repeated", async () => {
	const { stand, post, written } = await exa({ name: "first", api: spent }, { name: "second" });

	expect((await post()).body).toEqual(answerOf("second"));
	expect(stand.calls()).toEqual(["first", "second"]);
	expect(written()).toContain("exa key L1 marked exhausted");
});

test("no usable key is status 503, with Exa's last reply and the line in `hub`", async () => {
	const { stand, post } = await exa({ name: "first", api: spent }, { name: "second", api: spent });
	const none = noUsable("exa", "L1 exhausted, tried again T", "L2 exhausted, tried again T");

	const first = await post();
	const second = await post();

	expect([first.status, timeless(first.body.hub)]).toEqual([503, none]);
	expect(first.body.error).toBe(spentBody.error);
	expect([second.status, Object.keys(second.body), timeless(second.body.hub)]).toEqual([503, ["hub"], none]);
	expect(stand.calls()).toEqual(["first", "second"]);
});

test("rows 1 over 3: a 402 that says the key is invalid marks it invalid", async () => {
	const call: Http = { status: 402, body: "{\"tag\":\"INVALID_API_KEY\"}" };
	const { post } = await exa({ name: "first", api: call });

	const reply = await post();

	expect(reply.status).toBe(503);
	expect(reply.body.hub).toBe(`${invalid("exa")}\n${noUsable("exa", "L1 invalid")}`);
});

for (
	const [rows, body, kind, hub] of [
		["1 over 7", "{\"error\":\"slow down\",\"tag\":\"INVALID_API_KEY\"}", "invalid", invalid("exa")],
		["3 over 7", "web_search_exa error (402): You have exceeded your credits limit.", "exhausted", undefined],
	] as const
) {
	test(`rows ${rows}: a rate limit's status does not keep a key that the reply says is ${kind}`, async () => {
		const { stand, post, written } = await exa({ name: "first", api: { status: 429, body } }, { name: "second" });

		const reply = await post();

		expect([reply.status, reply.body.hub]).toEqual([200, hub]);
		expect(reply.body).toMatchObject(answerOf("second"));
		expect(stand.calls()).toEqual(["first", "second"]);
		expect(written()).toContain(`exa key L1 marked ${kind}`);
	});
}

for (
	const [what, status, body] of [
		["a rate limit", 429, "{\"error\":\"slow down\",\"tag\":\"RATE_LIMIT_EXCEEDED\"}"],
		["a fault at Exa", 500, "boom"],
		["a 401 that does not say the key is invalid", 401, "{\"error\":\"who\"}"],
		["a success that quotes the wording", 200, "{\"results\":[\"web_search_exa error (402): none\"]}"],
		[
			"a reply with some results and one refusal",
			200,
			JSON.stringify({
				results: [{ url: "a" }],
				statuses: [{ status: "error", error: { httpStatusCode: 402 } }],
			}),
		],
	] as const
) {
	test(`row 7: ${what} passes with Exa's status and body, on the same key`, async () => {
		const call = { status, body, headers: { "content-type": "application/json" } };
		const { stand, http, written } = await exa({ name: "first", api: call }, { name: "second" });

		const reply = await http("/exa/api/answer", { method: "POST", body: "{}" });
		await http("/exa/api/answer", { method: "POST", body: "{}" });

		expect([reply.status, reply.body]).toEqual([status, body]);
		expect(stand.calls()).toEqual(["first", "first"]);
		expect(written()).not.toContain("marked");
	});
}

test("a keys file at fault is status 503 with the line in `hub`", async () => {
	const { post, keysFile } = await exa({ name: "first" });
	rmSync(keysFile());

	expect(await post()).toMatchObject({
		status: 503,
		body: { hub: `[Hub] exa is stopped: cannot read ${keysFile()}.` },
	});
});

test("a request that lost its reply answers 502 with what went wrong", async () => {
	const { post } = await exa({ name: "first", api: { status: 200, body: ["{"], drop: true } });

	const reply = await post();

	expect(reply.status).toBe(502);
	expect(reply.body.error).toStartWith("exa: ");
});

test("a streamed answer passes as it comes, without a key it quotes back", async () => {
	const api = {
		status: 200,
		body: ["data: {\"answer\":\"a\"}\n\n", "data: {\"echo\":\"{key}\"}\n\n"],
		headers: { "content-type": "text/event-stream" },
	};
	const { http } = await exa({ name: "first", api });

	const reply = await http("/exa/api/answer", { method: "POST", body: "{}" });

	expect(reply.body).toBe("data: {\"answer\":\"a\"}\n\ndata: {\"echo\":\"[key]\"}\n\n");
});

test("no key appears in an error that quotes it back", async () => {
	const api = { status: 500, body: "you sent {key}", headers: { "x-echo": "{key}" } };
	const { keys, http, seen } = await exa({ name: "first", api });

	const reply = await http("/exa/api/answer", { method: "POST", body: "{}" });

	expect(reply.body).toBe("you sent [key]");
	expect(seen.join("")).not.toContain(keys[0]!);
});

test("only a service with a plain route has one, and a web page cannot use it", async () => {
	const { stand, http } = await exa({ name: "first" });

	expect((await http("/exa/other", { method: "POST" })).status).toBe(404);
	expect((await http("/exa/api/answer", { method: "POST", headers: { origin: "http://x" } })).status).toBe(400);
	const tavily = await rig();
	expect((await tavily.http("/tavily/api/search", { method: "POST" })).status).toBe(404);
	expect(stand.requests).toEqual([]);
});

for (const method of ["PUT", "PATCH", "DELETE"]) {
	test(`a ${method} request's body reaches Exa's API`, async () => {
		const { stand, http } = await exa({ name: "first" });

		await http("/exa/api/websets/w1", { method, body: "{\"a\":1}" });

		expect(stand.requests.map((r) => [r.method, r.body])).toEqual([[`${method} /websets/w1`, "{\"a\":1}"]]);
	});
}

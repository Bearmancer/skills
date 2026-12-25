import { expect, test } from "bun:test";
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { lastMessage, rig } from "./harness";
import { progress, recorded, spent, streamed } from "./stand-in";

test("Tavily's recorded out-of-credit reply switches the key and the agent sees only the answer", async () => {
	const { stand, give, search, written } = await rig();
	give([spent("first"), { name: "second" }]);

	expect(await search()).toEqual(["answer from second"]);
	expect(await search()).toEqual(["answer from second"]);

	expect(stand.calls()).toEqual(["first", "second", "second"]);
	expect(written()).toContain("tavily key L1 marked exhausted");
	expect(written()).toContain("tavily now on key L2");
});

test("the same on a streamed reply: progress first, then one final answer", async () => {
	const { stand, give, send } = await rig();
	give([spent("first"), { name: "second" }]);
	stand.state.stream = true;

	const { body } = await send("tools/call", { name: "tavily_search" });

	expect(body).toContain("notifications/progress");
	expect(body).toContain("answer from second");
	expect(body).not.toContain("usage limit");
	expect(body.match(/"id":7/g)).toHaveLength(1);
});

test("the marks survive a restart", async () => {
	const { stand, give, search, restart } = await rig();
	const [, second] = give([spent("first"), { name: "second" }]);
	await search();

	await restart();
	// With no other key left, the first would be tried once more were its mark lost.
	stand.accounts.set(second!, spent("second"));

	expect((await search()).join("\n")).toContain("L1 exhausted");
	expect(stand.calls()).toEqual(["first", "second", "second"]);
});

test("the key in use survives a restart, although no mark keeps work off an earlier one", async () => {
	const { give, keysFile, search, restart } = await rig();
	const [first, second] = give([{ name: "first" }, { name: "second" }]);
	await search();
	writeFileSync(keysFile(), `L2=${second}\n`);
	await search();
	writeFileSync(keysFile(), `L1=${first}\nL2=${second}\n`);

	await restart();

	expect(await search()).toEqual(["answer from second"]);
});

test("a key that refills does not pull work back, also when its mark ends", async () => {
	const { stand, give, search, written } = await rig({ env: { HUB_MARK_MS: "300" }, settings: { holdMs: 0 } });
	const [first] = give([spent("first"), { name: "second" }]);
	await search();
	stand.accounts.set(first!, { name: "first", credits: 500 });
	await Bun.sleep(350);

	expect(await search()).toEqual(["answer from second"]);
	expect(written()).toContain("tavily key L1 unmarked");
});

for (const stream of [false, true]) {
	const how = stream ? "streamed" : "plain";
	test(`a ${how} call whose repeat meets a fault at the service gets that fault as a reply to it`, async () => {
		const { stand, give, send } = await rig();
		give([spent("first"), { name: "second", call: { status: 500, body: "boom" } }]);
		stand.state.stream = stream;

		const { status, body } = await send("tools/call", { name: "tavily_search" });

		if (!stream) expect([status, body]).toEqual([500, "boom"]);
		else {
			const last = lastMessage(body);
			expect(last.id).toBe(7);
			expect(last.result).toEqual({
				isError: true,
				content: [{ type: "text", text: "tavily answered HTTP 500: boom" }],
			});
		}
	});
}

test("a stream is read however it is cut: data over several lines, a line that is not JSON, no final blank line", async () => {
	const { give, send } = await rig();
	const message = JSON.stringify({ jsonrpc: "2.0", id: 7, ...recorded.tavilySpent }, null, 1);
	const body = `data: "isError" note\r\n\r\nevent: message\r\n${
		message.split("\n").map((line) => `data: ${line}`).join("\r\n")
	}`;
	give([
		{ name: "first", credits: 0, call: streamed(body) },
		{ name: "second" },
	]);

	const reply = await send("tools/call", { name: "tavily_search" });

	expect(reply.body).toContain("answer from second");
	expect(reply.body).toContain("data: \"isError\" note");
});

test("a call running during a switch finishes on the key it started with, and does not switch back", async () => {
	const { stand, give, search } = await rig();
	const [first] = give([{ name: "first", slow: 500 }, { name: "second" }]);
	const slow = search();
	while (!stand.calls().length) await Bun.sleep(10);
	stand.accounts.set(first!, spent("first"));

	expect(await search()).toEqual(["answer from second"]);
	expect(await slow).toEqual(["answer from first"]);
	expect(await search()).toEqual(["answer from second"]);
});

test("calls that fail together move the key once and share one balance read", async () => {
	const { stand, give, search } = await rig();
	give([{ ...spent("first"), slow: 400 }, { name: "second" }, { name: "third" }]);

	const answers = await Promise.all([search(), search(), search()]);

	const answer = ["answer from second"];
	expect(answers).toEqual([answer, answer, answer]);
	expect(stand.calls().filter((name) => name === "first")).toHaveLength(3);
	expect(stand.calls()).not.toContain("third");
	expect(stand.reads).toEqual(["first"]);
});

test("a repeat behind a stream is streamed too, progress as it comes", async () => {
	const { stand, give, open } = await rig();
	give([spent("first"), { name: "second", slow: 1500 }]);
	stand.state.stream = true;
	const started = Date.now();
	const reader = (await open("tools/call", { name: "tavily_search" })).body!.getReader();
	let seen = "";
	while (seen.split("notifications/progress").length < 3) {
		const part = await reader.read();
		if (part.done) break;
		seen += new TextDecoder().decode(part.value);
	}

	expect(Date.now() - started).toBeLessThan(1400);
	expect(seen).not.toContain("answer from second");
	for (let part = await reader.read(); !part.done; part = await reader.read()) {
		seen += new TextDecoder().decode(part.value);
	}
	expect(seen).toContain("answer from second");
});

test("a repeat behind a stream that is cut off still ends with an answer to the call", async () => {
	const { stand, give, send } = await rig();
	give([spent("first"), { name: "second", call: streamed([progress], true) }]);
	stand.state.stream = true;

	const { body } = await send("tools/call", { name: "tavily_search" });

	const last = lastMessage(body);
	expect([last.id, last.result.isError]).toEqual([7, true]);
	expect(last.result.content[0].text).toStartWith("tavily: ");
});

test("a stream cut anywhere, inside the blank line between events included, is read whole", async () => {
	const { give, send } = await rig();
	const message = JSON.stringify({ jsonrpc: "2.0", id: 7, ...recorded.tavilySpent });
	const body = ["event: message\r\ndata: " + message.slice(0, 40), message.slice(40) + "\r\n\r", "\n"];
	give([{ name: "first", credits: 0, call: streamed(body) }, { name: "second" }]);

	expect((await send("tools/call", { name: "tavily_search" })).body).toContain("answer from second");
});

test("the answer arrives even when the Hub cannot write its state", async () => {
	const { give, home, search, written } = await rig();
	give([spent("first"), { name: "second" }]);
	mkdirSync(join(home, ".rigor", "hub", "state.json.tmp"), { recursive: true });

	expect(await search()).toEqual(["answer from second"]);
	expect(await search()).toEqual(["answer from second"]);
	expect(written()).toContain("cannot write its state");
});

/** One event that answers a request. */
const answered = (id: number, result: object) =>
	`event: message\ndata: ${JSON.stringify({ jsonrpc: "2.0", id, result })}\n\n`;

test("a stream cut after the answer adds no second answer, behind a repeat too", async () => {
	const { stand, give, send } = await rig();
	const call = streamed([answered(7, { content: [] })], true);
	give([spent("first"), { name: "second", call }]);
	stand.state.stream = true;

	const { body } = await send("tools/call", { name: "tavily_search" });

	expect(body.match(/"id":7/g)).toHaveLength(1);
});

test("only the answer to the app's own request is judged", async () => {
	const { give, send, written } = await rig();
	const other = answered(8, recorded.tavilySpent.result);
	const body = other + answered(7, { content: [] });
	give([{ name: "first", credits: 0, call: streamed(body) }, { name: "second" }]);

	expect((await send("tools/call", { name: "tavily_search" })).body).toBe(body);
	expect(written()).not.toContain("marked");
});

test("a key added while a call runs takes that call over when it is refused", async () => {
	const { stand, give, keysFile, search } = await rig();
	const [first] = give([{ ...spent("first"), slow: 300 }]);
	const running = search();
	while (!stand.calls().length) await Bun.sleep(10);

	stand.accounts.set("tvly-made-up-late", { name: "late" });
	writeFileSync(keysFile(), `L1=${first}\nL2=tvly-made-up-late\n`);

	expect(await running).toEqual(["answer from late"]);
});

test("a call refused after the file was changed does not pull work off the new key in use", async () => {
	const { stand, give, keysFile, search } = await rig();
	let release = () => {};
	const hold = new Promise<void>((done) => (release = done));
	const [, second] = give([{ ...spent("first"), hold }, { name: "second" }]);
	const running = search();
	while (!stand.calls().length) await Bun.sleep(10);
	stand.accounts.set("tvly-made-up-third", { name: "third" });
	writeFileSync(keysFile(), `L3=tvly-made-up-third\nL2=${second}\n`);
	expect(await search()).toEqual(["answer from third"]);
	release();

	expect(await running).toEqual(["answer from third"]);
	expect(await search()).toEqual(["answer from third"]);
});

for (
	const [how, call] of [
		["plain", { status: 200, body: ["{"], drop: true }],
		["streamed", streamed([progress], true)],
	] as const
) {
	test(`a ${how} call cut off on an empty key is told it may have run, and the next call moves on`, async () => {
		const { stand, give, call: send } = await rig();
		give([{ name: "first", credits: 0, call }, { name: "second" }]);

		const texts = (await send()).result.content.map((part: { text: string }) => part.text);

		expect(texts[0]).toStartWith("tavily: ");
		expect(texts[1]).toBe(
			"[Hub] tavily key L1 is exhausted; now on L2. This call may already have run: repeat it only if that is safe.",
		);
		expect((await send()).result.content[0].text).toBe("answer from second");
		expect(stand.calls()).toEqual(["first", "second"]);
	});
}

import { expect, test } from "bun:test";
import { rig } from "./harness";
import { recorded } from "./stand-in";

const spent = () => ({ name: "first", credits: 0, call: recorded.tavilySpent });

test("Tavily's recorded out-of-credit reply switches the key and the agent sees only the answer", async () => {
	const { stand, give, search, written } = await rig();
	give([spent(), { name: "second" }]);

	expect(await search()).toEqual(["answer from second"]);
	expect(await search()).toEqual(["answer from second"]);

	expect(stand.calls()).toEqual(["first", "second", "second"]);
	expect(written()).toContain("tavily key L1 marked exhausted");
	expect(written()).toContain("tavily now on key L2");
});

test("the same on a streamed reply: progress first, then one final answer", async () => {
	const { stand, give, send } = await rig();
	give([spent(), { name: "second" }]);
	stand.state.stream = true;

	const { body } = await send("tools/call", { name: "tavily_search" });

	expect(body).toContain("notifications/progress");
	expect(body).toContain("answer from second");
	expect(body).not.toContain("usage limit");
	expect(body.match(/"id":7/g)).toHaveLength(1);
});

test("the key in use and the marks survive a restart", async () => {
	const { stand, give, search, restart } = await rig();
	give([spent(), { name: "second" }]);
	await search();

	await restart();

	expect(await search()).toEqual(["answer from second"]);
	expect(stand.calls()).toEqual(["first", "second", "second"]);
});

test("a key that refills does not pull work back", async () => {
	const { stand, give, search } = await rig();
	const first = spent();
	const [key] = give([first, { name: "second" }]);
	await search();

	stand.accounts.set(key!, { name: "first", credits: 500 });

	expect(await search()).toEqual(["answer from second"]);
});

for (const stream of [false, true]) {
	const how = stream ? "streamed" : "plain";
	test(`a ${how} call whose repeat meets a fault at the service gets that fault as a reply to it`, async () => {
		const { stand, give, send } = await rig();
		give([spent(), { name: "second", call: { status: 500, body: "boom" } }]);
		stand.state.stream = stream;

		const { status, body } = await send("tools/call", { name: "tavily_search" });

		if (!stream) expect([status, body]).toEqual([500, "boom"]);
		else {
			const last = JSON.parse(body.match(/^data: .*$/gm)!.at(-1)!.slice(6));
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
	const message = JSON.stringify({ jsonrpc: "2.0", id: 7, ...(recorded.tavilySpent as { result: object }) }, null, 1);
	const body = `data: "isError" note\r\n\r\nevent: message\r\n${
		message.split("\n").map((line) => `data: ${line}`).join("\r\n")
	}`;
	give([{ name: "first", credits: 0, call: { status: 200, body, type: "text/event-stream" } }, { name: "second" }]);

	const reply = await send("tools/call", { name: "tavily_search" });

	expect(reply.body).toContain("answer from second");
	expect(reply.body).toContain("data: \"isError\" note");
});

test("a call running during a switch finishes on the key it started with, and does not switch back", async () => {
	const { stand, give, search } = await rig();
	const [first] = give([{ name: "first", slow: 500 }, { name: "second" }]);
	const slow = search();
	while (!stand.calls().length) await Bun.sleep(10);
	stand.accounts.set(first!, spent());

	expect(await search()).toEqual(["answer from second"]);
	expect(await slow).toEqual(["answer from first"]);
	expect(await search()).toEqual(["answer from second"]);
});

test("calls that fail together move the key once and share one balance read", async () => {
	const { stand, give, search } = await rig();
	give([{ ...spent(), slow: 400 }, { name: "second" }, { name: "third" }]);

	const answers = await Promise.all([search(), search(), search()]);

	const answer = ["answer from second"];
	expect(answers).toEqual([answer, answer, answer]);
	expect(stand.calls().filter((name) => name === "first")).toHaveLength(3);
	expect(stand.calls()).not.toContain("third");
	expect(stand.reads).toEqual(["first"]);
});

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

test("calls that fail together move the key once and share one balance read", async () => {
	const { stand, give, search } = await rig();
	give([{ ...spent(), slow: 100 }, { name: "second" }, { name: "third" }]);

	const answers = await Promise.all([search(), search(), search()]);

	expect(answers).toEqual(Array(3).fill(["answer from second"]));
	expect(stand.calls().filter((name) => name === "first")).toHaveLength(3);
	expect(stand.calls()).not.toContain("third");
	expect(stand.reads).toEqual(["first"]);
});

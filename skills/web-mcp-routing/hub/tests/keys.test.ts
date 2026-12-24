// The keys file and the marks: what the Hub does when the file is wrong, edited or saved half way, and how a mark ends.
import { expect, test } from "bun:test";
import { readFileSync, rmSync, writeFileSync } from "node:fs";
import { rig } from "./harness";
import { recorded, toolError } from "./stand-in";

const spent = (name: string, credits = 0) => ({ name, credits, call: recorded.tavilySpent });

for (
	const [what, spoil] of [
		["missing", (path: string) => rmSync(path)],
		["not UTF-8", (path: string) => writeFileSync(path, new Uint8Array([0x4c, 0x31, 0x3d, 0xff, 0xfe, 0x00]))],
		["without one LABEL=key line", (path: string) => writeFileSync(path, "# nothing here\nL1=\njunk\n")],
	] as const
) {
	test(`a keys file that is ${what} stops that service only, and the reply names the file`, async () => {
		const { stand, give, keysFile, search, rpc } = await rig({ also: ["other"] });
		give([{ name: "first" }]);
		give([{ name: "elsewhere" }], "other");
		spoil(keysFile());
		const stopped = `[Hub] tavily is stopped: cannot read ${keysFile()}.`;

		expect(await search()).toEqual([stopped]);
		expect((await rpc("tools/list")).error.message).toBe(stopped);
		expect(await search("other")).toEqual(["answer from elsewhere"]);
		expect(stand.calls()).toEqual(["elsewhere"]);
	});
}

test("the file is read afresh for each call, with comments, blank lines and a byte order mark left aside", async () => {
	const { give, keysFile, search } = await rig();
	const [first, second] = give([{ name: "first" }, { name: "second" }]);
	await search();

	writeFileSync(keysFile(), `\uFEFF\r\n# old=${first}\r\n  work = ${second}  \r\n`);

	expect(await search()).toEqual(["answer from second"]);
});

test("a file saved half way is read again after a second before the key in use is left", async () => {
	const { give, keysFile, search } = await rig();
	const [first, second] = give([{ name: "first" }, { name: "second" }]);
	await search();
	writeFileSync(keysFile(), `L2=${second}\nL1=${first!.slice(0, 9)}`);

	const during = search();
	await Bun.sleep(200);
	writeFileSync(keysFile(), `L2=${second}\nL1=${first}\n`);

	expect(await during).toEqual(["answer from first"]);
});

test("a key taken out of the file is left for the next one", async () => {
	const { give, keysFile, search } = await rig();
	const [, second] = give([{ name: "first" }, { name: "second" }]);
	await search();

	writeFileSync(keysFile(), `L2=${second}\n`);

	expect(await search()).toEqual(["answer from second"]);
});

test("when a mark's time is up the balance is read, and a refilled key is usable again", async () => {
	const { stand, give, search, written } = await rig({ env: { HUB_WEEK_MS: "300" }, settings: { hold_ms: 0 } });
	const [first] = give([spent("first"), { name: "second", credits: 500, call: toolError("Search timed out") }]);
	await search();
	stand.accounts.set(first!, { name: "first", credits: 500 });
	await Bun.sleep(350);
	const read = stand.reads.length;

	await search();

	expect(stand.reads.slice(read)).toContain("first");
	expect(written()).toContain("tavily key L1 unmarked");
});

test("when the balance read gives no answer the mark stays for another hour", async () => {
	const { stand, give, search, written } = await rig({
		env: { HUB_WEEK_MS: "300", HUB_HOUR_MS: "1000" },
		settings: { hold_ms: 0 },
	});
	const [first] = give([spent("first"), { name: "second" }]);
	await search();
	stand.accounts.set(first!, { name: "first", usage: 500 });
	await Bun.sleep(350);
	const reads = () => stand.reads.filter((name) => name === "first").length;

	expect(await search()).toEqual(["answer from second"]);
	expect(await search()).toEqual(["answer from second"]);
	expect(reads()).toBe(2);

	await Bun.sleep(1100);
	await search();
	expect(reads()).toBe(3);
	expect(written()).not.toContain("unmarked");
});

test("a mark whose key is still empty is set again", async () => {
	const { stand, give, search, home } = await rig({ env: { HUB_WEEK_MS: "300" }, settings: { hold_ms: 0 } });
	give([spent("first"), { name: "second" }]);
	await search();
	const until = () =>
		Object.values<{ until: number }>(JSON.parse(readFileSync(`${home}/.rigor/hub/state.json`, "utf8")).marks)[0]!
			.until;
	const before = until();
	await Bun.sleep(350);

	expect(await search()).toEqual(["answer from second"]);

	expect(stand.calls()).toEqual(["first", "second", "second"]);
	expect(until()).toBeGreaterThan(before);
});

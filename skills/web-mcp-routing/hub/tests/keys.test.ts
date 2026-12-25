// The keys file and the marks: what the Hub does when the file is wrong, edited or saved half way, and how a mark ends.
import { expect, test } from "bun:test";
import { rmSync, writeFileSync } from "node:fs";
import { rig } from "./harness";
import { recorded, spent, toolError } from "./stand-in";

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
	const { stand, give, search, written } = await rig({ env: { HUB_MARK_MS: "300" }, settings: { holdMs: 0 } });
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
		env: { HUB_MARK_MS: "300", HUB_GRACE_MS: "1000" },
		settings: { holdMs: 0 },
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
	const { stand, give, search, markedUntil } = await rig({ env: { HUB_MARK_MS: "300" }, settings: { holdMs: 0 } });
	give([spent("first"), { name: "second" }]);
	await search();
	const before = await markedUntil("L1");
	await Bun.sleep(350);

	expect(await search()).toEqual(["answer from second"]);

	expect(stand.calls()).toEqual(["first", "second", "second"]);
	expect(await markedUntil("L1")).toBeGreaterThan(before);
});

test("with the key in use gone from a sound file, only the first call waits to read it again", async () => {
	const { give, keysFile, search } = await rig();
	const [first] = give([spent("first"), spent("second")]);
	await search(); // both refuse, and the second stays the key in use
	writeFileSync(keysFile(), `L1=${first}\n`); // sound, without the key in use, and with no usable key
	await search();
	const started = Date.now();

	await search();

	expect(Date.now() - started).toBeLessThan(900);
});

for (
	const [what, content] of [
		["not JSON", "{ half"],
		["JSON of another shape", "{}"],
	] as const
) {
	test(`a state file that is ${what} is started over, not fatal`, async () => {
		const { give, home, search, restart } = await rig();
		give([{ name: "first" }]);
		await search();
		writeFileSync(`${home}/.rigor/hub/state.json`, content);

		await restart();

		expect(await search()).toEqual(["answer from first"]);
	});
}

test("a state file that cannot be read is logged", async () => {
	const { home, restart, written } = await rig();
	writeFileSync(`${home}/.rigor/hub/state.json`, "{ half");

	await restart();

	expect(written()).toContain("state file could not be read");
});

test("a mark lasts a week when the service names no reset date", async () => {
	const { give, search } = await rig();
	give([spent("first")]);

	const line = (await search())[1]!;

	const until = Date.parse(line.match(/tried again (\S+Z)/)![1]!);
	expect(Math.abs(until - Date.now() - 7 * 864e5)).toBeLessThan(60_000);
});

test("the check address drops a keys file fault once the file reads well again, and never shows a key", async () => {
	const { give, keysFile, url } = await rig();
	const [key] = give([{ name: "first" }]);
	const check = async () => (await fetch(`${url()}/check`)).text();
	const faults = async () => JSON.parse(await check()).faults;
	expect(await faults()).toEqual([]);

	writeFileSync(keysFile(), `L1 ${key}\n`);

	expect(await faults()).toEqual([{ service: "tavily", file: keysFile() }]);
	expect(await check()).not.toContain(key);
	writeFileSync(keysFile(), `L1=${key}\n`);
	expect(await faults()).toEqual([]);
});

test("one key under two labels is one key: the move goes past it", async () => {
	const { give, keysFile, search, http } = await rig();
	const [first, second] = give([{ name: "first", call: recorded.tavilySpent }, { name: "second" }]);
	writeFileSync(keysFile(), `L1=${first}\nL2=${first}\nL3=${second}\n`);
	const shown = JSON.parse((await http("/check/tavily", { method: "POST" })).body);
	expect(shown.tavily.keys.map((key: { label: string }) => key.label)).toEqual(["L1", "L3"]);

	expect((await search()).at(-1)).toContain("Now on L3.");
	expect(await search()).toEqual(["answer from second"]);
});

test("a value too short to be a key is passed over, and spoils no reply", async () => {
	const { give, keysFile, send } = await rig();
	const [key] = give([{ name: "first" }]);
	writeFileSync(keysFile(), `L1=t\nL2=short12\nL3=${key}\n`);

	const { body } = await send("tools/call", { name: "tavily_search" });

	expect(JSON.parse(body).result.content).toEqual([{ type: "text", text: "answer from first" }]);
});

test("a line skipped as unusable is logged by its number, never its text, and not again at every call", async () => {
	const { give, keysFile, search, written } = await rig();
	const [key] = give([{ name: "first" }]);
	const half = key!.slice(0, 7);
	writeFileSync(keysFile(), `# a comment\n\nL1=${half}\nL2 ${key}\nL3=${key}\n`);

	await search();
	await search();

	const logged = () => written().match(/tavily keys file: [^\n]*/g);
	expect(logged()).toEqual(["tavily keys file: skipped as unusable: line 3, line 4"]);
	expect(written()).not.toContain(half);

	writeFileSync(keysFile(), `L3=${key}\nL4=\n`);
	await search();

	expect(logged()!.at(-1)).toBe("tavily keys file: skipped as unusable: line 2");
	expect(logged()).toHaveLength(2);
});

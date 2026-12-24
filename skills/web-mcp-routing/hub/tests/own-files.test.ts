// The Hub's own folder: what it logs when a balance cannot be read, and what becomes of its files when they are
// corrupt, locked, or grown old.
import { expect, test } from "bun:test";
import { existsSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { rig } from "./harness";
import { recorded, spent, toolError } from "./stand-in";

const folderOf = (home: string) => join(home, ".rigor", "hub");
const times = (text: string, part: string) => text.split(part).length - 1;

test("a balance that cannot be read is logged once for each change, with why", async () => {
	const { stand, give, search, written } = await rig({ settings: { holdMs: 0 } });
	const report = { account: { plan_usage: 5 } };
	const [key] = give([{ name: "first", report, call: toolError("Search timed out") }]);

	await search();
	await search();
	expect(times(written(), "tavily key L1: balance not read: unreadable amount")).toBe(1);

	stand.accounts.set(key!, { name: "first", usage: 500, call: toolError("Search timed out") });
	await search();
	await search();
	expect(times(written(), "tavily key L1: balance not read: HTTP 500")).toBe(1);

	stand.accounts.set(key!, { name: "first", call: toolError("Search timed out") });
	await search();
	expect(written()).toContain("tavily key L1: balance read again");
});

test("a check of a key that gets no reply is logged", async () => {
	const { give, http, written } = await rig({ service: "exa" });
	give([{ name: "first", api: { status: 200, body: ["{"], drop: true } }]);

	await http("/check/exa", { method: "POST" });

	expect(written()).toContain("exa key L1: not checked: ");
});

test("a corrupt state file is renamed aside", async () => {
	const { give, home, search, restart, written } = await rig();
	give([{ name: "first" }]);
	await search();
	writeFileSync(join(folderOf(home), "state.json"), "{ half");

	await restart();

	const aside = readdirSync(folderOf(home)).filter((file) => file.startsWith("state.json.corrupt"));
	expect(aside.map((file) => readFileSync(join(folderOf(home), file), "utf8"))).toEqual(["{ half"]);
	expect(written()).toContain("state file could not be read");
});

test("a state file that another program holds locked is read once it is free, and kept", async () => {
	const { stand, give, home, search, restart } = await rig();
	give([spent("first"), { name: "second" }]);
	await search();
	const path = join(folderOf(home), "state.json");
	const hold = `$f = [IO.File]::Open('${path}', 'Open', 'ReadWrite', 'None'); 'locked'; `
		+ "Start-Sleep -Milliseconds 1500; $f.Close()";
	const lock = Bun.spawn(["powershell", "-NoProfile", "-NonInteractive", "-Command", hold], { stdout: "pipe" });
	const said = lock.stdout.getReader();
	while (!new TextDecoder().decode((await said.read()).value).includes("locked"));

	await restart();
	await lock.exited;

	expect(await search()).toEqual(["answer from second"]);
	expect(stand.calls()).toEqual(["first", "second", "second"]);
});

test("a log grown past a megabyte is set aside when the Hub starts", async () => {
	const { home, restart } = await rig();
	const path = join(folderOf(home), "hub.log");
	writeFileSync(path, "x".repeat(2 ** 20 + 1));

	await restart();

	expect(statSync(path, { throwIfNoEntry: false })?.size ?? 0).toBeLessThan(2 ** 20);
	expect(existsSync(`${path}.old`)).toBe(true);
});

test("a mark a week past its time is dropped when the Hub starts", async () => {
	const env = { HUB_MARK_MS: "300" };
	const { give, keysFile, search, restart, home } = await rig({ env });
	const [first, second] = give([{ name: "first", call: recorded.tavilySpent, credits: 0 }, { name: "second" }]);
	await search();
	writeFileSync(keysFile(), `L2=${second}\n`);
	const state = () => readFileSync(join(folderOf(home), "state.json"), "utf8");
	const fingerprint = new Bun.CryptoHasher("sha256").update(first!).digest("hex").slice(0, 12);
	expect(state()).toContain(fingerprint);
	await Bun.sleep(700);

	await restart();

	expect(state()).not.toContain(fingerprint);
});

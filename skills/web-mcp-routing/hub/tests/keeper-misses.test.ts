// Checks without an answer that must not get a Hub replaced.
import { expect, onTestFinished, test } from "bun:test";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { isRunning } from "../windows";
import { freeze, keeperRig, MINUTE, T, withRealHub } from "./keeper-harness";
import { standIn } from "./stand-in";

test("after sleep, one miss before it and one after it replace nothing", async () => {
	const { run, hub, home } = keeperRig();
	await run(T);
	const { pid } = await hub();
	freeze(home);

	await run(T + MINUTE);
	await run(T + 4 * MINUTE);

	expect(isRunning(pid)).toBe(true);
});

test("a miss, then an answer, then a miss replace nothing", async () => {
	const { run, hub, home } = keeperRig();
	await run(T);
	const { pid } = await hub();

	freeze(home);
	await run(T + MINUTE);
	writeFileSync(join(home, "stand-hub"), "");
	await run(T + 1.5 * MINUTE);
	freeze(home);
	await run(T + 2 * MINUTE);

	expect(isRunning(pid)).toBe(true);
});

test("a Hub busy with a slow call is not replaced, and the call is answered", async () => {
	const stand = standIn();
	onTestFinished(() => stand.stop());
	const { run, hub, port, keysFile, log } = withRealHub(stand.url);
	stand.accounts.set("tvly-made-up-slow", { name: "slow", slow: 1500 });
	writeFileSync(keysFile, "L1=tvly-made-up-slow\n");
	await run(T);
	await hub();

	let answered = false;
	const call = fetch(`http://127.0.0.1:${port}/tavily`, {
		method: "POST",
		body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: "tavily_search" } }),
	}).then(async (r) => {
		const body = await r.text();
		answered = true;
		return body;
	});
	while (!stand.calls().length) await Bun.sleep(20);
	await run(T + MINUTE);
	await run(T + 2 * MINUTE);

	expect(answered).toBe(false);
	expect(await call).toContain("answer from slow");
	expect(log().match(/started/g)).toHaveLength(1);
});

test("after the clock is set back, a miss from the time before does not count", async () => {
	const { run, hub, home } = keeperRig();
	await run(T);
	const { pid } = await hub();
	freeze(home);

	await run(T + 60 * MINUTE);
	await run(T + MINUTE);

	expect(isRunning(pid)).toBe(true);
});

test("an answer that takes two seconds is well within the ten that a check waits", async () => {
	const { env, run, hub, home, log } = keeperRig();
	await run(T);
	await hub();
	delete env.HUB_CHECK_MS; // as long as the scheduled task's keeper waits
	writeFileSync(join(home, "stand-hub"), "slow");

	await run(T + MINUTE);

	expect(log()).not.toContain("gave no answer");
});

test("a second miss seconds after the first is the same miss", async () => {
	const { run, hub, home } = keeperRig();
	await run(T);
	const { pid } = await hub();
	freeze(home);

	await run(T + MINUTE);
	await run(T + MINUTE + 29_000);
	expect(isRunning(pid)).toBe(true);
	await run(T + MINUTE + 30_000);

	expect(isRunning(pid)).toBe(false);
});

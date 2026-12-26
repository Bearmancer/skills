// Checks without an answer that must not get a Hub replaced.
import { expect, test } from "bun:test";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { isRunning } from "../windows";
import { freeze, keeperRig, MINUTE, T } from "./keeper-harness";

/** How long a check waits for a frozen Hub, which answers none however long it waits. */
const BRIEF = "100";

test("after sleep, one miss before it and one after it replace nothing", async () => {
	const { env, run, hub, home } = keeperRig();
	await run(T);
	const { pid } = await hub();
	freeze(home);
	env.HUB_CHECK_MS = BRIEF;

	await run(T + MINUTE);
	await run(T + 4 * MINUTE);

	expect(isRunning(pid)).toBe(true);
});

test("a miss, then an answer, then a miss replace nothing", async () => {
	const { env, run, hub, home } = keeperRig();
	await run(T);
	const { pid } = await hub();
	const missAt = async (at: number) => {
		const wait = env.HUB_CHECK_MS!;
		freeze(home);
		env.HUB_CHECK_MS = BRIEF;
		await run(at);
		env.HUB_CHECK_MS = wait;
	};

	await missAt(T + MINUTE);
	writeFileSync(join(home, "stand-hub"), "");
	await run(T + 1.5 * MINUTE);
	await missAt(T + 2 * MINUTE);

	expect(isRunning(pid)).toBe(true);
});

test("after the clock is set back, a miss from the time before does not count", async () => {
	const { env, run, hub, home } = keeperRig();
	await run(T);
	const { pid } = await hub();
	freeze(home);
	env.HUB_CHECK_MS = BRIEF;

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

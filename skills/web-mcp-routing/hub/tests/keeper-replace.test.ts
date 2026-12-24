// Which frozen Hub the keeper replaces, and which process it never stops.
import { expect, onTestFinished, test } from "bun:test";
import { readFileSync, writeFileSync } from "node:fs";
import { createServer } from "node:net";
import { join } from "node:path";
import { isRunning } from "../windows";
import { freeze, keeperRig, listening, MINUTE, stateOf, T } from "./keeper-harness";

test("a Hub that misses two checks in a row is replaced", async () => {
	const { run, hub, home, log, notices } = keeperRig();
	await run(T);
	const { pid } = await hub();
	freeze(home);

	await run(T + MINUTE);
	expect(isRunning(pid)).toBe(true);
	await run(T + 2 * MINUTE);

	expect(isRunning(pid)).toBe(false);
	expect(log()).toContain(`replaced the Hub, process ${pid}`);
	expect(log().match(/started/g)).toHaveLength(2);
	expect(notices()).toEqual([]);
});

test("a frozen Hub that the keeper did not start is never stopped", async () => {
	const { run, home, env, port, notices } = keeperRig();
	freeze(home);
	const other = Bun.spawn([process.execPath, join(import.meta.dir, "stand-hub.ts")], { env, stdout: "ignore" });
	onTestFinished(async () => {
		other.kill();
		await other.exited;
	});
	while (!(await listening(port))) await Bun.sleep(20);

	await run(T);
	await run(T + MINUTE);

	expect(isRunning(other.pid)).toBe(true);
	expect(notices()).toEqual([expect.stringContaining(`bun (process ${other.pid})`)]);
});

test("a keeper stopped before it had noted the Hub's start time still replaces that Hub later", async () => {
	const { run, hub, home } = keeperRig();
	await run(T);
	const { pid } = await hub();
	const state = JSON.parse(readFileSync(stateOf(home), "utf8"));
	delete state.hub.started;
	writeFileSync(stateOf(home), JSON.stringify(state));

	await run(T + MINUTE);
	freeze(home);
	await run(T + 2 * MINUTE);
	await run(T + 3 * MINUTE);

	expect(isRunning(pid)).toBe(false);
});

test("another program on every address, beside the Hub, does not keep a frozen Hub from being replaced", async () => {
	const { run, hub, home, port, notices } = keeperRig();
	await run(T);
	const { pid } = await hub();
	const other = createServer();
	await new Promise<void>((done) => other.listen({ host: "0.0.0.0", port }, done));
	onTestFinished(() => void other.close());
	freeze(home);

	await run(T + MINUTE);
	await run(T + 2 * MINUTE);

	expect(isRunning(pid)).toBe(false);
	expect(notices()).toEqual([]);
});

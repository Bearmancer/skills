// Which frozen Hub the keeper replaces, and which process it never stops.
import { expect, onTestFinished, test } from "bun:test";
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { isRunning } from "../windows";
import { freeze, keeperRig, listening, MINUTE, remove, stateOf, T } from "./keeper-harness";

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

test("a Hub on record that cannot be proven does not keep a new one from starting when the port is free", async () => {
	const { run, hub, home } = keeperRig();
	// The Hub has gone and another program has got its number, before the keeper had noted when it started.
	const other = Bun.spawn([process.execPath, "-e", "setTimeout(() => {}, 30_000)"], { stdout: "ignore" });
	onTestFinished(async () => {
		other.kill();
		await other.exited;
	});
	mkdirSync(join(home, ".rigor", "hub"), { recursive: true });
	writeFileSync(stateOf(home), JSON.stringify({ hub: { pid: other.pid, at: T } }));

	await run(T + MINUTE);

	expect((await hub()).pid).not.toBe(other.pid);
	expect(isRunning(other.pid)).toBe(true);
});

test("a Hub that answers and is not on record is taken on record, and replaced when it freezes", async () => {
	const { run, hub, home, log, notices } = keeperRig();
	await run(T);
	const { pid } = await hub();
	rmSync(stateOf(home));

	await run(T + MINUTE);
	freeze(home);
	await run(T + 2 * MINUTE);
	await run(T + 3 * MINUTE);

	expect(isRunning(pid)).toBe(false);
	expect(log()).toContain(`replaced the Hub, process ${pid}`);
	expect(notices()).toEqual([]);
});

test("a program that answers as the Hub and runs another bun is not taken on record, so never stopped", async () => {
	const { run, hub, home, env, notices } = keeperRig();
	// The same program from another place: nothing tells it from the Hub but where it runs from.
	const folder = mkdtempSync(join(tmpdir(), "hub-test-bun-"));
	const elsewhere = join(folder, "bun.exe");
	copyFileSync(process.execPath, elsewhere);
	const other = Bun.spawn([elsewhere, join(import.meta.dir, "stand-hub.ts")], { env, stdout: "ignore" });
	onTestFinished(async () => {
		other.kill();
		await other.exited;
		await remove(folder);
	});
	await hub();

	await run(T);
	freeze(home);
	await run(T + MINUTE);
	await run(T + 2 * MINUTE);

	expect(isRunning(other.pid)).toBe(true);
	expect(notices()).toEqual([expect.stringContaining(`bun (process ${other.pid})`)]);
});

test("a Hub frozen before its start time was noted is not stopped, and the owner is asked once to end it", async () => {
	const { run, hub, home, log, notices } = keeperRig();
	await run(T);
	const { pid } = await hub();
	const state = JSON.parse(readFileSync(stateOf(home), "utf8"));
	delete state.hub.started;
	writeFileSync(stateOf(home), JSON.stringify(state));
	freeze(home);

	for (const minute of [1, 2, 3, 4]) await run(T + minute * MINUTE);

	expect(isRunning(pid)).toBe(true);
	expect(notices()).toEqual([
		`The Hub (process ${pid}) is frozen, and it cannot be proven that the keeper started it. `
		+ "End it by hand: the keeper then starts a new one.",
	]);
	expect(log().match(/cannot be proven/g)).toHaveLength(1);
	expect(log().match(/gave no answer/g)).toHaveLength(1);
	expect(log()).not.toContain("another program");
});

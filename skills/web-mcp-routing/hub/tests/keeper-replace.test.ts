// Which frozen Hub the keeper replaces, and which process it never stops.
import { expect, onTestFinished, test } from "bun:test";
import { copyFileSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { isRunning } from "../windows";
import {
	forgetStartTime,
	freeze,
	keeperRig,
	listening,
	MINUTE,
	refusing,
	remove,
	standHub,
	stateOf,
	T,
} from "./keeper-harness";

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
	const other = standHub(env);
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
	forgetStartTime(home);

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
	const other = bystander();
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
	const other = standHub(env, elsewhere, () => remove(folder));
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
	forgetStartTime(home);
	freeze(home);

	for (const minute of [1, 2, 3]) await run(T + minute * MINUTE);

	expect(isRunning(pid)).toBe(true);
	expect(notices()).toEqual([
		`The Hub (process ${pid}) is frozen, and it cannot be proven that the keeper started it. `
		+ "End it by hand: the keeper then starts a new one.",
	]);
	expect(log().match(/cannot be proven/g)).toHaveLength(1);
	expect(log().match(/gave no answer/g)).toHaveLength(1);
	expect(log()).not.toContain("another program");
});

for (
	const [what, call, answer, reason] of [
		["start time", "OpenProcess", "0n", "the start time of process"],
		["process list", "CreateToolhelp32Snapshot", "-1n", "the processes cannot be listed"],
	] as const
) {
	test(`a frozen Hub stays on record when Windows cannot give the ${what} at one check, and is replaced later`, async () => {
		const { run, hub, home, log, notices } = keeperRig();
		await run(T);
		const { pid } = await hub();
		freeze(home);

		// Windows refuses this one question, as when it is short of memory.
		const refused = `const ffi = require("bun:ffi");
			const { dlopen } = ffi;
			ffi.dlopen = (library, calls) => ({ symbols: { ...dlopen(library, calls).symbols, ${call}: () => ${answer} } });`;
		await expect(run(T + MINUTE, refused)).rejects.toThrow();
		expect(log()).toContain(reason);
		expect(log()).not.toContain("ended");
		await run(T + 2 * MINUTE);
		await run(T + 3 * MINUTE);

		expect(isRunning(pid)).toBe(false);
		expect(log()).toContain(`replaced the Hub, process ${pid}`);
		expect(notices()).toEqual([]);
	});
}

/** A process that is not the Hub, stopped when the test ends. */
function bystander() {
	const other = Bun.spawn([process.execPath, "-e", "setTimeout(() => {}, 30_000)"], { stdout: "ignore" });
	onTestFinished(async () => {
		other.kill();
		await other.exited;
	});
	return other;
}

test("a process that has got the number of the Hub on record is never stopped", async () => {
	const { run, hub, home } = keeperRig();
	const other = bystander();
	mkdirSync(join(home, ".rigor", "hub"), { recursive: true });
	// The Hub on record started at another time than the process that now has its number.
	writeFileSync(stateOf(home), JSON.stringify({ hub: { pid: other.pid, at: T, started: "1" } }));

	for (const minute of [1, 2, 3]) await run(T + minute * MINUTE);

	expect(isRunning(other.pid)).toBe(true);
	expect((await hub()).pid).not.toBe(other.pid);
});

test("a Hub started by hand that has got the number on record is taken on record, and is replaced when it freezes", async () => {
	const { run, hub, home, env, log, notices } = keeperRig();
	const answering = standHub(env);
	await hub();
	mkdirSync(join(home, ".rigor", "hub"), { recursive: true });
	writeFileSync(stateOf(home), JSON.stringify({ hub: { pid: answering.pid, at: T, started: "1" } }));
	await run(T);

	freeze(home);
	await run(T + MINUTE);
	await run(T + 2 * MINUTE);

	expect(isRunning(answering.pid)).toBe(false);
	expect(log()).toContain(`replaced the Hub, process ${answering.pid}`);
	expect(notices()).toEqual([]);
});

test("a Hub that answers beside a reused process number is taken on record in its place", async () => {
	const { run, hub, home, env, log } = keeperRig();
	const other = bystander();
	const answering = standHub(env);
	await hub();
	mkdirSync(join(home, ".rigor", "hub"), { recursive: true });
	writeFileSync(stateOf(home), JSON.stringify({ hub: { pid: other.pid, at: T, started: "1" } }));

	await run(T + MINUTE);
	expect(log()).toContain(`the Hub that answers, process ${answering.pid}, is now on record`);
	freeze(home);
	await run(T + 2 * MINUTE);
	await run(T + 3 * MINUTE);

	expect(isRunning(answering.pid)).toBe(false);
	expect(isRunning(other.pid)).toBe(true);
});

test("a number that has passed to a process that may not be opened does not keep the Hub down", async () => {
	const { run, hub, home } = keeperRig();
	const other = bystander();
	mkdirSync(join(home, ".rigor", "hub"), { recursive: true });
	writeFileSync(stateOf(home), JSON.stringify({ hub: { pid: other.pid, at: T, started: "1" } }));

	await run(T + MINUTE, refusing(other.pid, true));

	expect((await hub()).pid).not.toBe(other.pid);
	expect(isRunning(other.pid)).toBe(true);
});

test("a Hub that runs elevated stays on record", async () => {
	const { run, hub, log } = keeperRig();
	await run(T);
	const { pid } = await hub();

	await run(T + MINUTE, refusing(pid));

	expect(log()).not.toContain("ended");
	expect(log().match(/started/g)).toHaveLength(1);
});

test("a frozen Hub that may not be stopped is left, and the owner is told once", async () => {
	const { run, hub, home, log, notices } = keeperRig();
	await run(T);
	const { pid } = await hub();
	freeze(home);

	await run(T + MINUTE);
	for (const minute of [2, 3]) await run(T + minute * MINUTE, refusing(pid));

	expect(isRunning(pid)).toBe(true);
	expect(notices()).toEqual([
		`The Hub (process ${pid}) cannot be stopped: Windows refuses it, as for one started from an administrator `
		+ "terminal. End it by hand: the keeper then starts a new one.",
	]);
	expect(log()).not.toContain("failed");
});

// The moment of the swap: when the keeper stops the Hub for a new version, and when it leaves it.
import { expect, onTestFinished, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { holderOf, isRunning, processOf } from "../windows";
import { keeperRig, MINUTE, refusing, setState, stateOf, T, updateRig } from "./keeper-harness";

test("while the state cannot be written, the Hub is not swapped", async () => {
	const { install, change, stage, tick, hub, home, log } = updateRig();
	const { version: old } = await install();
	change("says.ts");
	stage();
	mkdirSync(`${stateOf(home)}.tmp`);

	await tick(1);
	await tick(2);

	expect((await hub()).version).toBe(old);
	expect(log()).not.toContain("swapping");
});

test("only no such process says that a process has ended", () => {
	expect(isRunning(4)).toBe(true); // Windows itself, which no program may open
	expect(isRunning(Bun.spawnSync([process.execPath, "-e", ""]).pid)).toBe(false);
});

test("a Hub that listens and seems to have ended is not swapped", async () => {
	const { install, change, stage, checkBy, hub, port, log } = updateRig();
	const { version: old } = await install();
	change("says.ts");
	stage();
	// Running at the check's first look, and gone at the swap's.
	await checkBy(
		1,
		`
		const kill = process.kill.bind(process);
		let looks = 0;
		process.kill = (pid, signal) => {
			if (pid === ${holderOf(port)} && signal === 0 && ++looks > 1) {
				throw Object.assign(new Error("gone"), { code: "ESRCH" });
			}
			return kill(pid, signal);
		};
	`,
	);

	expect((await hub()).version).toBe(old);
	expect(log()).not.toContain("swapping");
});

test("the Hub is stopped right after it has said that no call runs", async () => {
	const { install, change, stage, checkBy, hub, home, port } = updateRig();
	await install();
	change("says.ts");
	const next = stage();
	const events = join(home, "events");

	await checkBy(
		1,
		`
		import { writeFileSync } from "node:fs";
		const events = [];
		const kill = process.kill.bind(process);
		process.kill = (pid, signal) => {
			if (pid === ${holderOf(port)}) events.push(signal === 0 ? "looked" : "stopped");
			return kill(pid, signal);
		};
		const ask = globalThis.fetch;
		globalThis.fetch = (...args) => (events.push("asked"), ask(...args));
		process.on("exit", () => writeFileSync(${JSON.stringify(events)}, events.join()));
	`,
	);

	expect(readFileSync(events, "utf8")).toContain("asked,stopped");
	expect((await hub()).version).toBe(next);
});

test("the Hub is not swapped while another process than the one on record listens", async () => {
	const { install, change, stage, tick, crash, home, port, log } = updateRig();
	await install();
	await crash();
	// It says what the Hub would, with no call running.
	const answer = { name: "web-data-hub", version: "000000000000", calls: 0, faults: [] };
	const other = Bun.serve({ hostname: "127.0.0.1", port, fetch: () => Response.json(answer) });
	onTestFinished(() => other.stop(true));
	// The process on record, which does not listen.
	const bystander = Bun.spawn([process.execPath, "-e", "setTimeout(() => {}, 30_000)"]);
	onTestFinished(async () => {
		bystander.kill();
		await bystander.exited;
	});
	setState(home, (state) => (state.hub = { pid: bystander.pid, at: T, started: processOf(bystander.pid)!.started }));
	change("says.ts");
	stage();

	await tick(1);

	expect(isRunning(bystander.pid)).toBe(true);
	expect(log()).not.toContain("swapping");
});

test("the copies that nothing uses are removed, and the last good one is kept", async () => {
	const { run, home } = keeperRig();
	await run(T);
	const copy = (version: string) => join(home, ".rigor", "hub", "copies", version);
	mkdirSync(copy("000000000000"));
	mkdirSync(copy("aaaaaaaaaaaa"));
	setState(home, (state) => (state.fresh = { since: T, good: "aaaaaaaaaaaa", ends: 0, checks: 0, at: T }));

	await run(T + MINUTE);

	expect(existsSync(copy("aaaaaaaaaaaa"))).toBe(true);
	expect(existsSync(copy("000000000000"))).toBe(false);
});

test("a Hub that may not be stopped is not swapped, and the owner is told once", async () => {
	const { install, change, stage, checkBy, hub, port, log, notices } = updateRig();
	const { version: old } = await install();
	change("says.ts");
	stage();
	const pid = holderOf(port)!;

	await checkBy(1, refusing(pid));
	await checkBy(2, refusing(pid));

	expect((await hub()).version).toBe(old);
	expect(notices()).toEqual([expect.stringContaining(`(process ${pid}) cannot be stopped`)]);
	expect(log()).not.toContain("swapping");
});

test("with keeper.txt lost before the new Hub has proven itself, the last good keeper takes charge", async () => {
	const { install, change, stage, tick, hub, inCharge, home } = updateRig();
	const { version: old } = await install();
	change("says.ts");
	stage();
	await tick(1);
	await hub();
	rmSync(join(home, ".rigor", "hub", "keeper.txt"));

	await tick(2);

	expect(inCharge()).toEqual([old]);
});

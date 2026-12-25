// The moment of the swap: when the keeper stops the Hub for a new version, and when it leaves it.
import { expect, test } from "bun:test";
import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { holderOf, isRunning } from "../windows";
import { stateOf, updateRig } from "./keeper-harness";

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
	await checkBy(1, `
		const kill = process.kill.bind(process);
		let looks = 0;
		process.kill = (pid, signal) => {
			if (pid === ${holderOf(port)} && signal === 0 && ++looks > 1) {
				throw Object.assign(new Error("gone"), { code: "ESRCH" });
			}
			return kill(pid, signal);
		};
	`);

	expect((await hub()).version).toBe(old);
	expect(log()).not.toContain("swapping");
});

test("the Hub is stopped right after it has said that no call runs", async () => {
	const { install, change, stage, checkBy, hub, home, port } = updateRig();
	await install();
	change("says.ts");
	const next = stage();
	const events = join(home, "events");

	await checkBy(1, `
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
	`);

	expect(readFileSync(events, "utf8")).toContain("asked,stopped");
	expect((await hub()).version).toBe(next);
});

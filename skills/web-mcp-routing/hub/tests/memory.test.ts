// The Hub stays small under load. Measured on Windows, where it runs.
import { dlopen, ptr } from "bun:ffi";
import { expect, test } from "bun:test";
import { rig } from "./harness";
import { ok } from "./stand-in";

/** The memory of a process that no other shares, in MB: what it holds in RAM, which is Task Manager's "Memory", and
 *  what Windows has promised it, which is its "Commit size". Bare Bun takes a good part of that.
 *  https://learn.microsoft.com/windows/win32/api/psapi/ns-psapi-process_memory_counters_ex2 */
function privateMemory(pid: number): { held: number; reserved: number } {
	const { symbols } = dlopen("kernel32.dll", {
		OpenProcess: { args: ["u32", "i32", "u32"], returns: "i64" },
		K32GetProcessMemoryInfo: { args: ["i64", "ptr", "u32"], returns: "i32" },
		CloseHandle: { args: ["i64"], returns: "i32" },
	});
	const handle = symbols.OpenProcess(0x1000, 0, pid); // the right to ask for just this
	const counters = Buffer.alloc(96);
	counters.writeUInt32LE(counters.length);
	const read = symbols.K32GetProcessMemoryInfo(handle, ptr(counters), counters.length);
	symbols.CloseHandle(handle);
	if (!read) throw new Error("the memory of the Hub cannot be read");
	const at = (offset: number) => Math.round(Number(counters.readBigUInt64LE(offset)) / 2 ** 20);
	return { held: at(80), reserved: at(72) };
}

// The limit of 100 MB is on the memory held, the measure in which the Hub was compared with the programs it replaces.
// What is reserved levels off near 120 MB under this load, and is held to 150.
test.each([["plain", false], ["streamed", true]] as const)(
	"at most 100 MB after 1,000 calls with 20 KB replies, %s",
	async (_, stream) => {
		const hub = await rig();
		hub.stand.state.stream = stream;
		hub.give([{ name: "first", call: ok("x".repeat(20_000)) }]);
		for (let i = 0; i < 100; i++) await Promise.all(Array.from({ length: 10 }, () => hub.call()));
		const { held, reserved } = privateMemory(hub.pid());
		console.log(`the Hub holds ${held} MB and has ${reserved} MB reserved`);
		expect(hub.stand.calls()).toHaveLength(1000);
		expect(held).toBeGreaterThan(0);
		expect(held).toBeLessThanOrEqual(100);
		expect(reserved).toBeLessThanOrEqual(150);
	},
);

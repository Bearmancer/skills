// What the keeper asks Windows about ports, processes and the logon, and which PowerShell shows a notification. All of
// it is open to a plain user.
import { dlopen, type Pointer, ptr, read } from "bun:ffi";
import { config } from "./settings";

const system32 = `${process.env.SystemRoot}\\System32`;
/** Windows PowerShell, which every Windows has and which can reach the notification service. */
export const powershell = [`${system32}\\WindowsPowerShell\\v1.0\\powershell.exe`, "-NoProfile", "-NonInteractive"];
/** A PowerShell that hangs must not hold up the checks after this one. */
export const COMMAND_MS = 30_000;

function output(command: string[]): string {
	const { exitCode, stdout, stderr } = Bun.spawnSync(command, { windowsHide: true, timeout: COMMAND_MS });
	// Guessing from half an answer could stop the wrong process: give up, and look again at the next check.
	// One that is ended for taking too long says nothing and leaves no exit code.
	if (exitCode !== 0) throw new Error(`${command[0]} failed: ${stderr.toString() || `exit code ${exitCode}`}`);
	return stdout.toString();
}

/** The process that listens on this port where 127.0.0.1 reaches it; nothing when the port is free. */
export function holderOf(port: number): number | undefined {
	const listing = output([`${system32}\\netstat.exe`, "-ano"]);
	// A listener is told by its empty far end: the word for its state depends on the language of Windows.
	const listener = (address: string) =>
		listing.match(new RegExp(`^\\s*TCP\\s+${address}:${port}\\s+0\\.0\\.0\\.0:0\\s.*?(\\d+)\\s*$`, "m"))?.[1];
	// The exact address wins over every address. A listener on every address of both IP versions shows the second.
	const found = listener("127\\.0\\.0\\.1") ?? listener("0\\.0\\.0\\.0");
	return found ? Number(found) : undefined;
}

/** What a signal of 0 finds of the process with this number: none, one that this process may not signal, such as that of
 *  an elevated program or of another user, or one that it may. Only "no such process" says that there is none. */
export function reach(pid: number): "gone" | "refused" | "open" {
	try {
		process.kill(pid, 0);
		return "open";
	} catch (error) {
		return (error as { code?: string }).code === "ESRCH" ? "gone" : "refused";
	}
}

export const isRunning = (pid: number) => reach(pid) !== "gone";

const kernel = () =>
	dlopen("kernel32.dll", {
		CreateToolhelp32Snapshot: { args: ["u32", "u32"], returns: "i64" },
		Process32FirstW: { args: ["i64", "ptr"], returns: "i32" },
		Process32NextW: { args: ["i64", "ptr"], returns: "i32" },
		OpenProcess: { args: ["u32", "i32", "u32"], returns: "i64" },
		GetProcessTimes: { args: ["i64", "ptr", "ptr", "ptr", "ptr"], returns: "i32" },
		QueryFullProcessImageNameW: { args: ["i64", "u32", "ptr", "ptr"], returns: "i32" },
		CloseHandle: { args: ["i64"], returns: "i32" },
	}).symbols;

/** The process with this number; nothing when there is none. `started` with the number tells it from a later one that
 *  gets the same number. `sameProgram` says that it runs the program file that this process runs.
 *  Windows is asked directly, in about a millisecond: a PowerShell takes some 300, and seconds on a busy PC. */
export function processOf(pid: number): { name: string; started?: string; sameProgram: boolean } | undefined {
	const windows = kernel();
	const name = nameOf(windows, pid);
	if (!name) return undefined;
	const { started, path } = detailsOf(windows, pid);
	return { name, started, sameProgram: !!path && path === detailsOf(windows, process.pid).path };
}

/** A process's name, from the list of all of them, which also holds those of other users. Only a number that is not in
 *  the list means that there is no such process: a list that cannot be had fails the check.
 *  https://learn.microsoft.com/windows/win32/api/tlhelp32/ns-tlhelp32-processentry32w */
function nameOf(windows: ReturnType<typeof kernel>, pid: number): string | undefined {
	const list = windows.CreateToolhelp32Snapshot(0x2, 0); // the processes
	if (list === -1n) throw new Error("the processes cannot be listed");
	try {
		// A PROCESSENTRY32W: its size first, the process number at 8, and the program's file name at 44.
		const entry = Buffer.alloc(568);
		entry.writeUInt32LE(entry.length);
		let more = windows.Process32FirstW(list, ptr(entry));
		if (!more) throw new Error("the list of processes cannot be read");
		for (; more; more = windows.Process32NextW(list, ptr(entry))) {
			if (entry.readUInt32LE(8) === pid) return textOf(entry.subarray(44)).replace(/\.exe$/i, "");
		}
		return undefined;
	} finally {
		windows.CloseHandle(list);
	}
}

/** When a process started and which file it runs; neither for a process of another user, which keeps them to itself. */
function detailsOf(windows: ReturnType<typeof kernel>, pid: number): { started?: string; path?: string } {
	const handle = windows.OpenProcess(0x1000, 0, pid); // the right to ask for just this
	if (!handle) return {};
	try {
		const [started, other] = [new BigUint64Array(1), new BigUint64Array(3)];
		const times = windows.GetProcessTimes(handle, ptr(started), ptr(other), ptr(other, 8), ptr(other, 16));
		const path = Buffer.alloc(65_536);
		const size = new Uint32Array([path.length / 2]);
		const named = windows.QueryFullProcessImageNameW(handle, 0, ptr(path), ptr(size));
		return { started: times ? String(started[0]) : undefined, path: named ? textOf(path) : undefined };
	} finally {
		windows.CloseHandle(handle);
	}
}

/** The UTF-16 text up to its closing zero. */
const textOf = (bytes: Buffer) => bytes.toString("utf16le").split("\0", 1)[0]!;

/** When the owner logged on to this session, in milliseconds since 1970; nothing where there is no logon, as in session 0.
 *  Each logon sets it anew. When Explorer started would not do: it can be started again while the owner stays logged on.
 *  https://learn.microsoft.com/windows/win32/api/wtsapi32/ns-wtsapi32-wtsinfow */
export function loggedOnAt(): number | undefined {
	if (config.logonAt !== undefined) return config.logonAt;
	// Asked directly: PowerShell would have to compile the same call, which can take it longer than five seconds.
	const { symbols } = dlopen(`${system32}\\wtsapi32.dll`, {
		WTSQuerySessionInformationW: { args: ["ptr", "i32", "i32", "ptr", "ptr"], returns: "i32" },
		WTSFreeMemory: { args: ["ptr"], returns: "void" },
	});
	const data = new BigUint64Array(1);
	const size = new Uint32Array(1);
	// -1 is this session, and 24 asks for its WTSINFOW, which ends with the logon time and the time now.
	if (!symbols.WTSQuerySessionInformationW(null, -1, 24, ptr(data), ptr(size))) {
		throw new Error("the session cannot be read");
	}
	const info = Number(data[0]) as Pointer;
	const logon = read.i64(info, size[0]! - 16);
	symbols.WTSFreeMemory(info);
	return logon ? fromFileTime(logon) : undefined;
}

/** Windows counts in ten-millionths of a second from 1601; this is the same moment as `Date.now` counts. */
export const fromFileTime = (time: bigint) => Number(time / 10_000n) - 11_644_473_600_000;

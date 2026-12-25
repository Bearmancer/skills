// What the keeper asks Windows about ports, processes and the logon, and how it runs PowerShell. All of it is open to
// a plain user.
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

export function isRunning(pid: number): boolean {
	try {
		return process.kill(pid, 0);
	} catch {
		return false;
	}
}

/** The process with this number; nothing when there is none. `started` with the number tells it from a later one that
 *  gets the same number. `sameProgram` says that it runs the program file that this process runs. */
export function processOf(pid: number): { name: string; started?: string; sameProgram: boolean } | undefined {
	// Plain .NET, not Get-Process, which loads a module first and takes twice as long.
	// No such process is the one failure that means none: any other ends PowerShell, and so fails the check.
	const script = `$ErrorActionPreference = 'Stop'; `
		+ `try { $p = [Diagnostics.Process]::GetProcessById(${pid}) } catch [ArgumentException] { exit 0 }; `
		// A process of another user keeps its start time and its program to itself: what it does tell is kept.
		+ "try { $p.ProcessName; $p.StartTime.ToFileTimeUtc(); "
		// Compared here: a path with other than ASCII letters would not come back whole.
		+ `$p.MainModule.FileName -eq [Diagnostics.Process]::GetProcessById(${process.pid}).MainModule.FileName `
		+ "} catch {}; exit 0";
	const [name, started, same] = output([...powershell, "-Command", script]).split(/\s*\r?\n/);
	return name ? { name, started: started || undefined, sameProgram: same === "True" } : undefined;
}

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

// What the keeper asks Windows about ports and processes. All of it is open to a plain user.
import { config } from "./settings";

const system32 = `${process.env.SystemRoot}\\System32`;
/** Windows PowerShell, which every Windows has and which can reach the notification service. */
export const powershell = [`${system32}\\WindowsPowerShell\\v1.0\\powershell.exe`, "-NoProfile", "-NonInteractive"];
/** A PowerShell that hangs must not hold up the checks after this one. */
export const COMMAND_MS = 30_000;

function output(command: string[]): string {
	const { exitCode, stdout, stderr } = Bun.spawnSync(command, { windowsHide: true, timeout: COMMAND_MS });
	// Guessing from half an answer could stop the wrong process: give up, and look again at the next check.
	if (exitCode !== 0) throw new Error(`${command[0]} failed: ${stderr.toString()}`);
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
	const script = `try { $p = [Diagnostics.Process]::GetProcessById(${pid}); `
		+ "$p.ProcessName; $p.StartTime.ToFileTimeUtc(); "
		// Compared here: a path with other than ASCII letters would not come back whole.
		+ `$p.MainModule.FileName -eq [Diagnostics.Process]::GetProcessById(${process.pid}).MainModule.FileName `
		+ "} catch {}; exit 0";
	const [name, started, same] = output([...powershell, "-Command", script]).split(/\s*\r?\n/);
	return name ? { name, started: started || undefined, sameProgram: same === "True" } : undefined;
}

/** When the shell of this session was started, which each log on starts anew; nothing when none runs. */
export function shellStartedAt(): number | undefined {
	if (config.shellAt !== undefined) return config.shellAt;
	const script = "$session = [Diagnostics.Process]::GetCurrentProcess().SessionId; "
		+ "[Diagnostics.Process]::GetProcessesByName('explorer') | Where-Object { $_.SessionId -eq $session } | "
		+ "ForEach-Object { [DateTimeOffset]::new($_.StartTime).ToUnixTimeMilliseconds() }; exit 0";
	const starts = output([...powershell, "-Command", script]).split(/\s+/).filter(Boolean).map(Number);
	return starts.length ? Math.min(...starts) : undefined;
}

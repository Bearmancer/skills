// What the keeper asks Windows about ports and processes. Both use only what a plain user may see.

const system32 = `${process.env.SystemRoot}\\System32`;
/** Windows PowerShell, which every Windows has and which can reach the notification service. */
export const powershell = [`${system32}\\WindowsPowerShell\\v1.0\\powershell.exe`, "-NoProfile", "-NonInteractive"];

function output(command: string[]): string {
	const { exitCode, stdout, stderr } = Bun.spawnSync(command, { windowsHide: true });
	// Guessing from half an answer could stop the wrong process: give up, and look again at the next check.
	if (exitCode !== 0) throw new Error(`${command[0]} failed: ${stderr.toString()}`);
	return stdout.toString();
}

/** The process that listens on this port where 127.0.0.1 reaches it; nothing when the port is free. */
export function holderOf(port: number): number | undefined {
	// A listener is told by its empty far end: the word for its state depends on the language of Windows.
	const listener = new RegExp(
		`^\\s*TCP\\s+(?:127\\.0\\.0\\.1|0\\.0\\.0\\.0|\\[::\\]):${port}\\s+(?:0\\.0\\.0\\.0|\\[::\\]):0\\s.*?(\\d+)\\s*$`,
		"m",
	);
	const found = output([`${system32}\\netstat.exe`, "-ano"]).match(listener);
	return found ? Number(found[1]) : undefined;
}

/** The process with this number; nothing when there is none. `started` with the number tells it from a later one that
 *  gets the same number. */
export function running(pid: number): { name: string; started?: string } | undefined {
	// Plain .NET, not Get-Process, which loads a module first and takes twice as long.
	const script = `try { $p = [Diagnostics.Process]::GetProcessById(${pid}); `
		+ "$p.ProcessName; $p.StartTime.ToFileTimeUtc() } catch {}; exit 0";
	const [name, started] = output([...powershell, "-Command", script]).split(/\s*\r?\n/);
	return name ? { name, started: started || undefined } : undefined;
}

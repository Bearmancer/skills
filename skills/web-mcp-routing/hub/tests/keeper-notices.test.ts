// The notifications about another program on the port and about keys files.
import { expect, onTestFinished, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { powershell } from "../windows";
import { forgetStartTime, freeze, keeperRig, MINUTE, stateOf, T, withRealHub } from "./keeper-harness";

for (
	const [what, answer] of [
		["answers", () => new Response("not found", { status: 404 })],
		["never answers", () => new Promise<Response>(() => {})],
	] as const
) {
	test(`another program on the port that ${what} is left alone and named in one notification`, async () => {
		const { run, port, log, notices } = keeperRig();
		const other = Bun.serve({ hostname: "127.0.0.1", port, fetch: answer });
		onTestFinished(() => other.stop(true));

		await run(T);
		await run(T + MINUTE);

		expect(notices()).toEqual([
			`Port ${port} is held by another program: bun (process ${process.pid}). `
			+ "The Hub cannot start until that program lets it go.",
		]);
		expect(log()).toContain(`held by another program: bun (process ${process.pid})`);
		expect(log()).not.toContain("started");
	});
}

test("when the port has been free in between, the next program on it is named again", async () => {
	const { run, port, hub, gone, notices } = keeperRig();
	const take = () => Bun.serve({ hostname: "127.0.0.1", port, fetch: () => new Response("other") });
	let other = take();
	onTestFinished(() => other.stop(true));
	await run(T);
	other.stop(true);
	await run(T + MINUTE);
	process.kill((await hub()).pid);
	await gone();

	other = take();
	await run(T + 2 * MINUTE);

	expect(notices()).toHaveLength(2);
});

test("a keys file fault seen at two checks in a row shows one notification, which names the file", async () => {
	const { run, hub, keysFile, notices, log } = withRealHub();
	await run(T);
	await hub();

	await run(T + MINUTE);
	expect(notices()).toEqual([]);
	await run(T + 2 * MINUTE);
	await run(T + 3 * MINUTE);

	expect(notices()).toEqual([`[Hub] tavily is stopped: cannot read ${keysFile}.`]);
	expect(log()).not.toContain("made-up");

	writeFileSync(keysFile, "L1=tvly-made-up-sound\n");
	await run(T + 4 * MINUTE);
	writeFileSync(keysFile, "L1 tvly-made-up-broken\n");
	await run(T + 5 * MINUTE);
	await run(T + 6 * MINUTE);

	expect(notices()).toHaveLength(2);
	expect(notices().join("") + log()).not.toContain("made-up");
});

test("a keys file that is half saved at one check shows no notification", async () => {
	const { run, hub, keysFile, notices } = withRealHub();
	writeFileSync(keysFile, "L1=tvly-made-up-sound\n");
	await run(T);
	await hub();

	for (const [minute, content] of [[1, "L1="], [2, "L1=tvly-made-up-sound\n"], [3, "L1="]] as const) {
		writeFileSync(keysFile, content);
		await run(T + minute * MINUTE);
	}

	expect(notices()).toEqual([]);
});

test("a fault already told is not told again after the Hub has crashed and come back", async () => {
	const { run, hub, gone, notices, log } = withRealHub();
	await run(T);
	await hub();
	await run(T + MINUTE);
	await run(T + 2 * MINUTE);

	process.kill(Number(log().match(/process (\d+)/)![1]));
	await gone();
	await run(T + 3 * MINUTE);
	await hub();
	await run(T + 4 * MINUTE);
	await run(T + 5 * MINUTE);

	expect(notices()).toHaveLength(1);
});

test("a fault whose notification could not be shown is told at the next check", async () => {
	const { env, run, hub, home, notices, log } = withRealHub();
	await run(T);
	await hub();
	await run(T + MINUTE);
	const file = env.HUB_NOTIFY_FILE!;
	mkdirSync(env.HUB_NOTIFY_FILE = join(home, "cannot-be-written"));

	await expect(run(T + 2 * MINUTE)).rejects.toThrow();
	expect(log()).toContain("keeper: failed");
	env.HUB_NOTIFY_FILE = file;
	await run(T + 3 * MINUTE);

	expect(notices()).toHaveLength(1);
});

/** Listens on the port, leaves the socket to a child that lives on, and ends: Windows then still names the ended
 *  process as the port's holder. Returns both numbers. */
async function orphanedListener(port: number, env: Record<string, string>): Promise<{ holder: number; child: number }> {
	const script = `$listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, ${port}); $listener.Start(); `
		+ "$start = [Diagnostics.ProcessStartInfo]::new($env:SystemRoot + '\\System32\\PING.EXE', '-n 30 127.0.0.1'); "
		+ "$start.UseShellExecute = $false; $start.RedirectStandardOutput = $true; "
		+ "[Console]::Out.WriteLine([Diagnostics.Process]::Start($start).Id); "
		// Ended at once: an orderly end of this PowerShell takes two seconds here.
		+ "[Diagnostics.Process]::GetCurrentProcess().Kill()";
	const parent = Bun.spawn([...powershell, "-Command", script], {
		env,
		stdout: "pipe",
	});
	const { value } = await parent.stdout.getReader().read();
	await parent.exited;
	return { holder: parent.pid, child: Number(new TextDecoder().decode(value)) };
}

test("a port whose holder cannot be named is logged once, and told once, at the second check that finds it", async () => {
	// The holder answers nothing, so a check need not wait long for it.
	const { run, port, env, log, notices } = keeperRig({ HUB_CHECK_MS: "100" });
	const { holder, child } = await orphanedListener(port, env);
	expect(child).toBeGreaterThan(0);
	onTestFinished(() => void process.kill(child));

	await run(T);
	expect(notices()).toEqual([]); // it may have ended since the port was read
	await run(T + MINUTE);
	await run(T + 2 * MINUTE);

	expect(log().match(/cannot be named/g)).toHaveLength(1);
	expect(log()).not.toContain("started");
	expect(notices()).toEqual([
		`Port ${port} is held by another program: one that cannot be named (process ${holder}). `
		+ "The Hub cannot start until that program lets it go.",
	]);
});

test("while a notification cannot be shown, its line and the failure are each logged once", async () => {
	const { env, run, port, hub, gone, home, log, notices } = keeperRig();
	const take = () => {
		const other = Bun.serve({ hostname: "127.0.0.1", port, fetch: () => new Response("other") });
		onTestFinished(() => other.stop(true));
		return other;
	};
	const written = env.HUB_NOTIFY_FILE!;
	const unwritable = join(home, "cannot-be-written");
	mkdirSync(unwritable);
	env.HUB_NOTIFY_FILE = unwritable;
	const other = take();

	await expect(run(T)).rejects.toThrow();
	await expect(run(T + MINUTE)).rejects.toThrow();

	expect(log().match(/held by another program/g)).toHaveLength(1);
	expect(log().match(/keeper: failed/g)).toHaveLength(1);
	env.HUB_NOTIFY_FILE = written;
	await run(T + 2 * MINUTE);
	expect(notices()).toHaveLength(1);

	// After a check that went well, the same trouble is news again.
	other.stop(true);
	await run(T + 3 * MINUTE);
	process.kill((await hub()).pid);
	await gone();
	take();
	env.HUB_NOTIFY_FILE = unwritable;
	await expect(run(T + 4 * MINUTE)).rejects.toThrow();
	expect(log().match(/held by another program/g)).toHaveLength(2);
	expect(log().match(/keeper: failed/g)).toHaveLength(2);
});

test("a frozen Hub that cannot be proven is logged once while the notification about it cannot be shown", async () => {
	const { env, run, hub, home, log } = keeperRig();
	await run(T);
	await hub();
	forgetStartTime(home);
	freeze(home);
	env.HUB_CHECK_MS = "100"; // a frozen Hub answers no check, however long one waits
	mkdirSync(env.HUB_NOTIFY_FILE = join(home, "cannot-be-written"));

	await run(T + MINUTE);
	await expect(run(T + 2 * MINUTE)).rejects.toThrow();
	await expect(run(T + 3 * MINUTE)).rejects.toThrow();

	expect(log().match(/cannot be proven/g)).toHaveLength(1);
	expect(log().match(/keeper: failed/g)).toHaveLength(1);
});

/** A keeper whose notifications go to a stand-in for toast.ps1, which shows none, with its port held so that it has
 *  one to send. */
function withToast(script: string) {
	const rig = keeperRig();
	const other = Bun.serve({ hostname: "127.0.0.1", port: rig.port, fetch: () => new Response("other") });
	onTestFinished(() => other.stop(true));
	delete rig.env.HUB_NOTIFY_FILE;
	rig.env.HUB_TOAST_SCRIPT = join(rig.home, "toast.ps1");
	writeFileSync(rig.env.HUB_TOAST_SCRIPT, script);
	return rig;
}

for (const [setting, lines] of [["Enabled", 0], ["DisabledForApplication", 1]] as const) {
	test(`a notification with the setting ${setting} is logged ${lines} times as not shown`, async () => {
		const { run, log } = withToast(`'${setting}'`);

		await run(T);
		await run(T + MINUTE);

		expect(log().match(/Windows is set not to show/g) ?? []).toHaveLength(lines);
		if (lines) expect(log()).toContain(`(${setting}): Port `);
		expect(log()).not.toContain("failed");
	});
}

test("a notification that fails without a word is logged once, with its exit code", async () => {
	const { run, log } = withToast("exit 3");

	await expect(run(T)).rejects.toThrow();
	await expect(run(T + MINUTE)).rejects.toThrow();

	expect(log().match(/was not shown: exit code 3/g)).toHaveLength(1);
});

/** Makes one save of the keeper's state fail, as a scanner that holds the file for a moment does. */
const failingSave = (save: number) => `
import fs from "node:fs";
import { syncBuiltinESMExports } from "node:module";
const rename = fs.renameSync;
let saves = 0;
fs.renameSync = (from, to) => {
	if (String(to).endsWith("keeper.json") && ++saves === ${save}) throw new Error("held by a scanner");
	return rename(from, to);
};
syncBuiltinESMExports();
`;

// The third save is the one just before the notification.
for (const save of [1, 2, 3]) {
	test(`when save ${save} of a check fails, the owner is still told of the other program, once`, async () => {
		const { run, port, notices, log } = keeperRig();
		const other = Bun.serve({ hostname: "127.0.0.1", port, fetch: () => new Response("other") });
		onTestFinished(() => other.stop(true));

		await run(T, failingSave(save));
		await run(T + MINUTE);
		await run(T + 2 * MINUTE);

		expect(log()).toContain("cannot write its state: held by a scanner");
		expect(notices()).toHaveLength(1);
	});
}

test("a check whose notification cannot be shown is still done to the end, with a code of its own", async () => {
	const { env, run, port, hub, gone, home } = keeperRig();
	await run(T);
	process.kill((await hub()).pid);
	await gone();
	const other = Bun.serve({ hostname: "127.0.0.1", port, fetch: () => new Response("other") });
	onTestFinished(() => other.stop(true));
	// A copy that nothing uses, which the end of a check removes.
	const stale = join(home, ".rigor", "hub", "copies", "000000000000");
	mkdirSync(stale);
	mkdirSync(env.HUB_NOTIFY_FILE = join(home, "cannot-be-written"));

	await expect(run(T + MINUTE)).rejects.toThrow("exit code 11");

	expect(existsSync(stale)).toBe(false);
});

test("after a notification that cannot be shown, the rest wait for the next check", async () => {
	const { run, port, home, notices } = keeperRig();
	const other = Bun.serve({ hostname: "127.0.0.1", port, fetch: () => new Response("other") });
	onTestFinished(() => other.stop(true));
	mkdirSync(join(home, ".rigor", "hub"), { recursive: true });
	writeFileSync(stateOf(home), JSON.stringify({ news: "News of an earlier update." }));
	// Every try to show one fails, and is noted.
	const attempts = join(home, "attempts");
	const failing = `
		import fs from "node:fs";
		import { syncBuiltinESMExports } from "node:module";
		const append = fs.appendFileSync;
		fs.appendFileSync = (path, ...rest) => {
			if (!String(path).endsWith("notices")) return append(path, ...rest);
			append(${JSON.stringify(attempts)}, "x");
			throw new Error("cannot show");
		};
		syncBuiltinESMExports();
	`;

	await expect(run(T, failing)).rejects.toThrow("exit code 11:");

	expect(readFileSync(attempts, "utf8")).toBe("x");
	await run(T + MINUTE);
	expect(notices()).toHaveLength(2);
});

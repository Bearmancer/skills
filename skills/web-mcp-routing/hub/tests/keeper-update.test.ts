// The keeper updates the Hub to what is installed, with the real Hub in a throwaway home folder and a stand-in service.
import { expect, onTestFinished, test } from "bun:test";
import { existsSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { versionOf } from "../version";
import { sandbox, throwawayHome } from "./harness";
import { kept, setState, updateRig } from "./keeper-harness";

/** A service whose tool calls wait until the test lets them go, and whose listening stream stays open. */
function heldService() {
	const held = Promise.withResolvers<void>();
	const server = Bun.serve({
		hostname: "127.0.0.1",
		port: 0,
		idleTimeout: 0,
		async fetch(req) {
			if (req.method === "GET") {
				const open = new ReadableStream({
					start: (out) => out.enqueue(new TextEncoder().encode(": open\n\n")),
				});
				return new Response(open, { headers: { "content-type": "text/event-stream" } });
			}
			await held.promise;
			return Response.json({ jsonrpc: "2.0", id: 7, result: { content: [{ type: "text", text: "done" }] } });
		},
	});
	onTestFinished(() => server.stop(true));
	return { url: `http://127.0.0.1:${server.port}`, release: held.resolve };
}

test("the Hub and its keeper run from a copy, never from the installed files", async () => {
	const { install, installed, tick, hub, crash } = updateRig();
	const first = await install();
	expect(first.version).toBe(versionOf(installed));
	rmSync(installed, { recursive: true }); // as an update that removes the folder before it writes the new one
	await crash();

	await tick(1);

	expect((await hub()).version).toBe(first.version);
});

test("an update takes over once the files are the same at two checks in a row", async () => {
	const { install, tick, change, hub, log, notices } = updateRig();
	const { version: old } = await install();

	change("says.ts");
	await tick(1);
	const next = change("plain.ts"); // the install had not finished
	await tick(2);
	expect((await hub()).version).toBe(old);
	expect(log()).not.toContain("trying version");
	await tick(3);

	expect((await hub()).version).toBe(next);
	expect(notices()).toEqual([]);
});

test("an installed folder without its Hub, as in the middle of an install, is left alone", async () => {
	const { install, installed, tick, hub, log, notices } = updateRig();
	const { version: old } = await install();
	rmSync(join(installed, "hub.ts"));

	await tick(1);
	await tick(2);

	expect((await hub()).version).toBe(old);
	expect(log()).not.toContain("trying version");
	expect(notices()).toEqual([]);
	// As a folder that has moved, which no update would ever come from: it is logged, once.
	expect(log().match(/no Hub can be read in/g)).toHaveLength(1);
});

test("an update waits until no call is running", async () => {
	const service = heldService();
	const { install, tick, change, hub, port, log } = updateRig({ url: service.url });
	const { version: old } = await install();
	const call = fetch(`http://127.0.0.1:${port}/tavily`, {
		method: "POST",
		body: JSON.stringify({ jsonrpc: "2.0", id: 7, method: "tools/call", params: { name: "tavily_search" } }),
	});
	while ((await hub()).calls !== 1) await Bun.sleep(20);

	const next = change("says.ts");
	await tick(1);
	await tick(2);
	expect((await hub()).version).toBe(old);
	service.release();
	expect(await (await call).text()).toContain("done");
	await tick(3);

	expect((await hub()).version).toBe(next);
	expect(log().match(/trying version/g)).toHaveLength(1); // its trial is not made again
});

test("an app's open listening stream does not hold up an update", async () => {
	const service = heldService();
	const { install, tick, change, hub, port } = updateRig({ url: service.url });
	await install();
	const stream = await fetch(`http://127.0.0.1:${port}/tavily`, { headers: { accept: "text/event-stream" } });
	expect(stream.status).toBe(200);

	const next = change("says.ts");
	await tick(1);
	await tick(2);

	expect((await hub()).version).toBe(next);
	await stream.body!.cancel().catch(() => {}); // it went with the old Hub
});

test("an update that never answers is not used, the owner is told, and it is not tried again", async () => {
	const { install, tick, change, hub, log, logFile, notices } = updateRig({ HUB_ANSWER_MS: "500" });
	const { version: old } = await install();

	const silent = change("hub.ts", () => "setInterval(() => {}, 1000);\n");
	await tick(1);
	const trial = tick(2);
	while (!log().includes("trying version")) await Bun.sleep(20);
	expect((await hub()).version).toBe(old);
	await trial;
	await tick(3); // the second try
	await tick(4);
	await tick(5);

	expect((await hub()).version).toBe(old);
	expect(log().match(/trying version/g)).toHaveLength(2);
	expect(notices()).toEqual([
		`The Hub's update ${silent} did not answer within 0.5 seconds and is not used. `
		+ `The last good version stays. See ${logFile}.`,
	]);
});

test("a new keeper takes over after ten checks answered by the new Hub, each 45 seconds after the one before", async () => {
	const { install, tick, change, hub, inCharge, home } = updateRig();
	const { version: old } = await install();
	const next = change("says.ts");
	await tick(1);
	await tick(2);
	await hub();

	await tick(600); // one check, however late, is one
	expect(kept(home).fresh.checks).toBe(1);
	setState(home, (state) => (state.fresh.checks = 8));
	await tick(600.7); // 42 seconds after it
	expect(kept(home).fresh.checks).toBe(8);
	await tick(600.75);
	expect(inCharge()).toEqual([old]);
	await tick(601.5);

	expect(inCharge()).toEqual([next, old]);
});

test("after the clock is set back, the next check counts again 45 seconds later", async () => {
	const { install, tick, change, hub, home } = updateRig();
	await install();
	change("says.ts");
	await tick(1);
	await tick(2);
	await hub();
	await tick(60);

	await tick(3);
	expect(kept(home).fresh.checks).toBe(1);
	await tick(4);

	expect(kept(home).fresh.checks).toBe(2);
});

test("files seen again within 30 seconds, or after the clock was set back, are not yet seen twice", async () => {
	const { install, tick, change, hub, log } = updateRig();
	await install();
	const next = change("says.ts");

	await tick(60);
	await tick(1);
	await tick(1.45);
	expect(log()).not.toContain("trying version");
	await tick(1.5);

	expect((await hub()).version).toBe(next);
});

test("a new version has 15 seconds to answer on the spare port", async () => {
	const { install, tick, change, hub, logFile, notices } = updateRig();
	const { version: old } = await install();
	const silent = change("hub.ts", () => ""); // it ends at once, so nothing is waited for

	await tick(1);
	await tick(2);
	expect(notices()).toEqual([]);
	await tick(3);

	expect((await hub()).version).toBe(old);
	expect(notices()).toEqual([
		`The Hub's update ${silent} did not answer within 15 seconds and is not used. `
		+ `The last good version stays. See ${logFile}.`,
	]);
});

test("a version on trial that answers as another version is not used", async () => {
	const { install, tick, change, hub, log } = updateRig();
	const { version: old } = await install();
	change("hub.ts", () =>
		`const answer = { name: "web-data-hub", version: "000000000000", calls: 0, faults: [] };
		const server = Bun.serve({ hostname: "127.0.0.1", port: 0, fetch: () => Response.json(answer) });
		console.log("listening on http://127.0.0.1:" + server.port);`);

	await tick(1);
	await tick(2);

	expect((await hub()).version).toBe(old);
	expect(log()).toContain("did not answer on the spare port");
});

test("files that change while they are copied make no copy", async () => {
	const home = throwawayHome();
	const installed = join(home, "installed");
	mkdirSync(installed);
	writeFileSync(join(installed, "hub.ts"), "");
	// As the version of the files before the change: not that of what is copied.
	const script = `const { copyIn } = await import(${JSON.stringify(join(import.meta.dir, "..", "copies.ts"))});
		console.log(copyIn(${JSON.stringify(installed)}, "000000000000"));`;

	const proc = Bun.spawn([process.execPath, "-e", script], {
		env: sandbox(home, { HUB_HOME: home }),
		stdout: "pipe",
		stderr: "inherit",
	});

	expect(await new Response(proc.stdout).text()).toBe("false\n");
	expect(existsSync(join(home, ".rigor", "hub", "copies", "000000000000"))).toBe(false);
});

test("a field that a newer keeper has given another shape is dropped, and the rest of the state is kept", async () => {
	const { install, tick, change, hub, home, log, notices } = updateRig();
	await install();
	const next = change("says.ts");
	await tick(1);
	setState(home, (state) => {
		state.news = ["two", "notices"];
		state.unheardOf = 7;
	});

	await tick(2);

	expect((await hub()).version).toBe(next);
	expect(log()).toContain("its state's news could not be read, dropped");
	expect(notices()).toEqual([]);
	expect(kept(home).unheardOf).toBe(7);
});

test("a version whose trial is ended from outside is tried once more, and used", async () => {
	const { install, tick, change, hub, home, notices } = updateRig();
	await install();
	const mark = join(home, "trial-ended");
	const next = change("hub.ts", (text) =>
		`const fs = require("node:fs");
		if (process.env.HUB_TRIAL && !fs.existsSync(${JSON.stringify(mark)})) {
			fs.writeFileSync(${JSON.stringify(mark)}, "");
			process.exit(1);
		}
		${text}`);

	await tick(1);
	await tick(2);
	expect(existsSync(mark)).toBe(true);
	await tick(3);

	expect((await hub()).version).toBe(next);
	expect(kept(home).rejected).toBeUndefined();
	expect(notices()).toEqual([]);
});

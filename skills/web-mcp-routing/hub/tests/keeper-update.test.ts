// The keeper updates the Hub to what is installed, with the real Hub in a throwaway home folder and a stand-in service.
import { expect, onTestFinished, test } from "bun:test";
import { rmSync } from "node:fs";
import { join } from "node:path";
import { versionOf } from "../version";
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
				const open = new ReadableStream({ start: (out) => out.enqueue(new TextEncoder().encode(": open\n\n")) });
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
});

test("an update waits until no call is running", async () => {
	const service = heldService();
	const { install, tick, change, hub, port } = updateRig({ url: service.url });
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
	const { install, tick, change, hub, log, logFile, notices } = updateRig({ HUB_ANSWER_MS: "1500" });
	const { version: old } = await install();

	const silent = change("hub.ts", () => "setInterval(() => {}, 1000);\n");
	await tick(1);
	await tick(2);
	await tick(3);
	await tick(4);

	expect((await hub()).version).toBe(old);
	expect(log().match(/trying version/g)).toHaveLength(1);
	expect(notices()).toEqual([
		`The Hub's update ${silent} did not answer within 15 seconds and is not used. `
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

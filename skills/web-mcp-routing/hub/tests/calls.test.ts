// The check address says how many calls are running, which the keeper waits for before it swaps the Hub.
import { expect, test } from "bun:test";
import { join } from "node:path";
import { rig, sandbox, throwawayHome } from "./harness";
import { progress, streamed } from "./stand-in";

type Rig = Awaited<ReturnType<typeof rig>>;

const calls = async ({ url }: Rig) => (await (await fetch(`${url()}/check`)).json()).calls;

/** Waits until the Hub counts this many calls. */
async function counts(hub: Rig, wanted: number) {
	for (let i = 0; i < 100 && (await calls(hub)) !== wanted; i++) await Bun.sleep(20);
	expect(await calls(hub)).toBe(wanted);
}

test("a call runs until its reply has come", async () => {
	const hub = await rig();
	hub.give([{ name: "first", slow: 700 }]);
	expect(await calls(hub)).toBe(0);

	const answer = hub.search();
	await counts(hub, 1);
	await answer;

	await counts(hub, 0);
});

test("a call with a streamed reply runs until the stream has ended", async () => {
	const hub = await rig();
	hub.give([{ name: "first", slow: 700 }]);
	hub.stand.state.stream = true;

	const reply = await hub.open("tools/call", { name: "tavily_search" });
	expect(await calls(hub)).toBe(1); // the reply has begun
	await reply.text();

	await counts(hub, 0);
});

/** A stream that stays open for some seconds and answers nothing. */
const quiet = streamed(Array<string>(100).fill(progress));

test("an app's listening stream is no call, in either revision of the protocol", async () => {
	const hub = await rig();
	hub.give([{ name: "first", door: quiet }]);

	const listening = await fetch(`${hub.url()}/tavily`, { headers: { accept: "text/event-stream" } });
	const changes = await fetch(`${hub.url()}/tavily`, {
		method: "POST",
		headers: { "mcp-protocol-version": "2026-07-28", "mcp-method": "subscriptions/listen" },
		body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "subscriptions/listen" }),
	});

	expect([listening.status, changes.status]).toEqual([200, 200]);
	expect(await calls(hub)).toBe(0);
	await listening.body!.cancel();
	await changes.body!.cancel();
});

test("a call that the app drops runs no longer", async () => {
	const hub = await rig();
	hub.give([{ name: "first", slow: 3000 }]);
	const dropped = new AbortController();
	const plain = fetch(`${hub.url()}/tavily`, {
		method: "POST",
		body: JSON.stringify({ jsonrpc: "2.0", id: 7, method: "tools/call", params: { name: "tavily_search" } }),
		signal: dropped.signal,
	}).catch(() => "dropped");
	await counts(hub, 1);
	dropped.abort();
	await plain;
	await counts(hub, 0);

	hub.stand.state.stream = true;
	const reader = (await hub.open("tools/call", { name: "tavily_search" })).body!.getReader();
	await reader.read();
	await counts(hub, 1);
	await reader.cancel();
	await counts(hub, 0);
});

test("a request on the plain route is a call, a GET too", async () => {
	const hub = await rig({ service: "exa" });
	hub.give([{ name: "first", api: { ...quiet, status: 200 } }]);

	const reply = await fetch(`${hub.url()}/exa/api/research/1`);

	expect(await calls(hub)).toBe(1);
	await reply.body!.cancel();
	await counts(hub, 0);
});

test("a long stream that the app reads slowly and then drops runs no longer", async () => {
	const hub = await rig();
	// Far more than the sockets hold, so that the Hub waits for the app to read on.
	const big = `event: message\ndata: ${"x".repeat(1024 * 1024)}\n\n`;
	hub.give([{ name: "first", door: streamed(Array<string>(64).fill(big)) }]);

	const reader = (await hub.open("tools/call", { name: "tavily_search" })).body!.getReader();
	await reader.read();
	await Bun.sleep(300);
	expect(await calls(hub)).toBe(1);
	await reader.cancel();

	await counts(hub, 0);
});

test("the rest of a cut call runs as a call, and another resumed stream does not", async () => {
	const hub = await rig();
	const cut = streamed([`id: 7\n${progress}`], true);
	hub.give([{ name: "first", call: cut, listen: quiet }]);
	await hub.send("tools/call", { name: "tavily_search" });
	await counts(hub, 0);
	const resume = (event: string) => fetch(`${hub.url()}/tavily`, { headers: { "last-event-id": event } });

	const rest = await resume("7");
	expect(await calls(hub)).toBe(1);
	await rest.body!.cancel();
	await counts(hub, 0);

	const listening = await resume("99"); // the number of no call's event
	expect(await calls(hub)).toBe(0);
	await listening.body!.cancel();
});

const json = (body: string) => ({ status: 200, body, headers: { "content-type": "application/json" } });

test("a reply that is no stream is a call until the app has read it or dropped it", async () => {
	const hub = await rig({ service: "exa" });
	// Far more than the sockets hold.
	hub.give([{ name: "first", api: json(JSON.stringify({ text: "x".repeat(16 * 1024 * 1024) })) }]);

	const reader = (await fetch(`${hub.url()}/exa/api/big`)).body!.getReader();
	await reader.read();
	await Bun.sleep(100);
	expect(await calls(hub)).toBe(1);
	await reader.cancel();

	await counts(hub, 0);
});

test("a reply to a HEAD and one with an empty body leave no call running", async () => {
	const hub = await rig({ service: "exa" });
	hub.give([{ name: "first", api: json("") }]);
	const url = `${hub.url()}/exa/api/nothing`;

	expect((await fetch(url, { method: "HEAD" })).status).toBe(200);
	expect(await (await fetch(url)).text()).toBe("");

	await counts(hub, 0);
});

test("\"check now\" is a call", async () => {
	const hub = await rig();
	hub.give([{ name: "first", readMs: 500 }]);

	const check = fetch(`${hub.url()}/check`, { method: "POST" });

	await counts(hub, 1);
	await (await check).text();
	await counts(hub, 0);
});

test("a dropped reply is a call until what relays it has ended, however that ends", async () => {
	const home = throwawayHome();
	// The relay takes its time to end, and fails: the app's read is under way when it drops the reply.
	const script = `
		const { calls, counted } = await import(${JSON.stringify(join(import.meta.dir, "..", "running.ts"))});
		const relay = Promise.withResolvers();
		const source = new ReadableStream({ pull: () => new Promise(() => {}), cancel: () => relay.promise });
		const reader = (await counted(Promise.resolve(new Response(source)))).body.getReader();
		reader.read();
		await Bun.sleep(20);
		const dropped = reader.cancel();
		await Bun.sleep(20);
		const during = calls();
		relay.reject(new Error("the relay failed"));
		await dropped.catch(() => {});
		console.log(during, calls());
	`;

	const proc = Bun.spawn([process.execPath, "-e", script], {
		env: sandbox(home, { HUB_HOME: home }),
		stdout: "pipe",
		stderr: "inherit",
	});

	expect(await new Response(proc.stdout).text()).toBe("1 0\n");
});

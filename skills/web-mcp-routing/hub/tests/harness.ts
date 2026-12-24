// Runs the real Hub as its own process, on an ephemeral port, in a throwaway home folder, with the shipped settings
// pointed at a stand-in service. Nothing here can reach a real service, a real key or port 8787.
import { onTestFinished } from "bun:test";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, sep } from "node:path";
import { type Account, standIn } from "./stand-in";

export const HUB = join(import.meta.dir, "..", "hub.ts");
export const SHIPPED = join(import.meta.dir, "..", "services.json");

const request = (method: string, params: object) => JSON.stringify({ jsonrpc: "2.0", id: 7, method, params });
/** The last message of a streamed reply. */
export const lastMessage = (body: string): any => JSON.parse(body.match(/^data: .*$/gm)!.at(-1)!.slice(6));

type Options = {
	/** Extra services, each a copy of Tavily's settings under another name. */
	also?: string[];
	/** Overrides for every service's settings. */
	settings?: Record<string, unknown>;
	env?: Record<string, string>;
};

/** A home folder for one test, removed when it ends, after `before` has stopped whatever uses it. */
export function throwawayHome(before?: () => Promise<unknown>): string {
	const home = mkdtempSync(join(tmpdir(), "hub-test-"));
	mkdirSync(join(home, ".secrets"));
	onTestFinished(async () => {
		await before?.();
		rmSync(home, { recursive: true, force: true });
	});
	return home;
}

/** An environment in which every road to a home folder leads to the throwaway one. */
export function sandbox(home: string, extra: Record<string, string> = {}): Record<string, string> {
	if (!home.startsWith(tmpdir() + sep)) throw new Error(`not a throwaway home: ${home}`);
	return { SystemRoot: process.env.SystemRoot ?? "", HOME: home, USERPROFILE: home, ...extra };
}

export async function rig(options: Options = {}) {
	const stand = standIn();
	let proc: ReturnType<typeof start> | undefined;
	async function halt() {
		proc?.kill();
		await proc?.exited;
	}
	const home = throwawayHome(async () => {
		await halt();
		await stand.stop();
	});

	const tavily = JSON.parse(readFileSync(SHIPPED, "utf8")).tavily;
	const services = Object.fromEntries(
		["tavily", ...(options.also ?? [])].map((name) => [
			name,
			{
				...tavily,
				url: `${stand.url}/mcp/${name}`,
				balance: tavily.balance.map((b: object) => ({ ...b, url: `${stand.url}/usage/${name}` })),
				...options.settings,
			},
		]),
	);
	const settings = join(home, "services.json");
	writeFileSync(settings, JSON.stringify(services));

	let url = "";
	let printed = "";
	function start() {
		return Bun.spawn([process.execPath, HUB], {
			env: sandbox(home, { HUB_HOME: home, HUB_PORT: "0", HUB_SETTINGS: settings, ...options.env }),
			stdout: "pipe",
			stderr: "pipe",
		});
	}
	async function gather(stream: ReadableStream<Uint8Array>) {
		for await (const chunk of stream) printed += new TextDecoder().decode(chunk);
	}
	async function launch() {
		proc = start();
		const reader = proc.stdout.getReader();
		let line = "";
		while (!line.includes("\n")) {
			const { value, done } = await reader.read();
			if (done) throw new Error("the Hub ended before it listened");
			line += new TextDecoder().decode(value);
		}
		reader.releaseLock();
		printed += line;
		void gather(proc.stdout);
		void gather(proc.stderr);
		url = line.match(/http:\S+/)![0];
	}
	await launch();

	let made = 0;
	const keysFile = (service = "tavily") => join(home, ".secrets", `${service}.env`);
	/** Give a service one made-up key per account, labelled L1, L2 and so on; returns the keys. */
	function give(accounts: Account[], service = "tavily"): string[] {
		const keys = accounts.map((account) => {
			const key = `tvly-made-up-${++made}-${account.name}`;
			stand.accounts.set(key, account);
			return key;
		});
		writeFileSync(keysFile(service), keys.map((key, i) => `L${i + 1}=${key}\n`).join(""));
		return keys;
	}

	/** Every byte the Hub sent an app. */
	const seen: string[] = [];
	async function send(method: string, params: object = {}, service = "tavily", headers: Record<string, string> = {}) {
		const r = await fetch(`${url}/${service}`, {
			method: "POST",
			headers: { "content-type": "application/json", accept: "application/json, text/event-stream", ...headers },
			body: request(method, params),
			redirect: "manual",
		});
		const body = await r.text();
		seen.push(JSON.stringify([...r.headers]), body);
		return { status: r.status, body, headers: r.headers };
	}
	/** The reply to one request, whether it came plain or streamed. */
	async function rpc(method: string, params: object = {}, service = "tavily"): Promise<any> {
		const { body } = await send(method, params, service);
		return body.startsWith("event:") ? lastMessage(body) : JSON.parse(body);
	}
	const call = (service = "tavily") =>
		rpc("tools/call", { name: "tavily_search", arguments: { query: "q" } }, service);
	/** The texts of a tool call's result. */
	const search = async (service = "tavily"): Promise<string[]> =>
		(await call(service)).result.content.map((c: { text: string }) => c.text);

	return {
		stand,
		home,
		give,
		keysFile,
		send,
		rpc,
		call,
		search,
		seen,
		url: () => url,
		/** One request whose reply is read as it arrives. */
		open: (method: string, params: object = {}) =>
			fetch(`${url}/tavily`, { method: "POST", body: request(method, params) }),
		/** Everything the Hub wrote to disk or printed, apart from the keys files. */
		written: () =>
			printed
			+ ["hub.log", "state.json"]
				.map((name) => join(home, ".rigor", "hub", name))
				.map((path) => (existsSync(path) ? readFileSync(path, "utf8") : ""))
				.join(""),
		restart: async () => {
			await halt();
			await launch();
		},
	};
}

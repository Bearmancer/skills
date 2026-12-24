// A stand-in for a web-data service: its hosted MCP server and its balance read, on one ephemeral loopback port.
// `recorded` holds what the real services answered; where nothing was recorded, the reply follows the service's
// documented shape and says so. Keys are made up, and each has an account that says how the service treats it.
// "{key}" in a reply or body becomes the key that was sent, as a service that quotes it back would.

/** A JSON-RPC result or error, or an HTTP reply written out whole. */
export type Reply = { result: object } | { error: object } | { status: number; body: string; type?: string };

export type Account = {
	name: string;
	/** Credits left on the plan, or the HTTP status the balance read answers instead. */
	credits?: number;
	usage?: number;
	/** The key's own spending limit; the service shows null when a key has none. */
	keyLimit?: { limit: number; used: number };
	/** What every tool call with this key answers. */
	call?: Reply;
	/** The HTTP status and body this key meets on every MCP request, connecting and listing included. */
	door?: { status: number; body: string };
	/** How long a tool call takes, in milliseconds. A streamed one reports progress first and then takes that long. */
	slow?: number;
};

const text = (t: string) => [{ type: "text", text: t }];
export const ok = (t: string): Reply => ({ result: { content: text(t) } });
export const toolError = (t: string): Reply => ({ result: { isError: true, content: text(t) } });

export const recorded = {
	/** Tavily, exhausted key: HTTP 200, marked as a success, the same on all five tools. */
	tavilySpent: {
		result: {
			isError: false,
			content: text(
				JSON.stringify({
					error: "Search failed",
					status: 432,
					detail: {
						error:
							"This request exceeds your plan's set usage limit. Please upgrade your plan or contact support@tavily.com",
					},
					documentation: "https://docs.tavily.com/documentation/api-reference/endpoint/search",
				}),
			),
		},
	} satisfies Reply,
	/** Tavily, a made-up key, on connecting, listing and calling: HTTP 401 `invalid_token`. */
	madeUpKey: { status: 401, body: JSON.stringify({ error: "invalid_token" }) },
};

export const TOOLS = ["tavily_search", "tavily_extract", "tavily_crawl", "tavily_map", "tavily_research"];

export function standIn() {
	const accounts = new Map<string, Account>();
	const requests: { service: string; account: string; method: string; headers: Headers }[] = [];
	const reads: string[] = [];
	const state = { stream: false };

	const server = Bun.serve({
		hostname: "127.0.0.1",
		port: 0,
		idleTimeout: 0,
		async fetch(req) {
			const [, part, service = ""] = new URL(req.url).pathname.split("/");
			const key = req.headers.get("authorization")?.replace(/^Bearer /, "") ?? "";
			const account = accounts.get(key);
			if (part === "usage") {
				reads.push(account?.name ?? "unknown");
				// Tavily's documented 401 body; none was recorded.
				if (!account || account.usage === 401) {
					return Response.json({ detail: { error: "Unauthorized: missing or invalid API key." } }, {
						status: 401,
					});
				}
				if (account.usage) return new Response("balance read unavailable", { status: account.usage });
				// Tavily's documented reply to GET /usage; none was recorded.
				return Response.json({
					key: { usage: account.keyLimit?.used ?? 0, limit: account.keyLimit?.limit ?? null },
					account: {
						current_plan: "Researcher",
						plan_usage: 1000 - (account.credits ?? 1000),
						plan_limit: 1000,
					},
				});
			}

			const msg = req.method === "POST" ? ((await req.json()) as { id?: number; method?: string }) : {};
			requests.push({
				service,
				account: account?.name ?? "unknown",
				method: msg.method ?? req.method,
				headers: req.headers,
			});
			const door = account ? account.door : recorded.madeUpKey;
			const quoted = (body: string) => body.replaceAll("{key}", key);
			if (door) return new Response(quoted(door.body), { status: door.status });
			if (msg.id === undefined) return new Response(null, { status: 202 });
			const answer = (reply: object) => {
				const message = quoted(JSON.stringify({ jsonrpc: "2.0", id: msg.id, ...reply }));
				if (!state.stream) return new Response(message, { headers: { "content-type": "application/json" } });
				const progress = JSON.stringify({
					jsonrpc: "2.0",
					method: "notifications/progress",
					params: { progress: 1 },
				});
				const events = async function*() {
					yield `event: message\ndata: ${progress}\n\n`;
					if (msg.method === "tools/call") await Bun.sleep(account?.slow ?? 0);
					yield `event: message\ndata: ${message}\n\n`;
				};
				return new Response(events as unknown as BodyInit, {
					headers: { "content-type": "text/event-stream" },
				});
			};
			if (msg.method === "initialize") {
				return answer({
					result: {
						protocolVersion: "2025-11-25",
						capabilities: { tools: {} },
						serverInfo: { name: service },
					},
				});
			}
			if (msg.method === "tools/list") return answer({ result: { tools: TOOLS.map((name) => ({ name })) } });
			if (account!.slow && !state.stream) await Bun.sleep(account!.slow);
			const reply = account!.call ?? ok(`answer from ${account!.name}`);
			if (!("status" in reply)) return answer(reply);
			const headers: Record<string, string> = reply.type ? { "content-type": reply.type } : {};
			return new Response(quoted(reply.body), { status: reply.status, headers });
		},
	});

	return {
		url: `http://127.0.0.1:${server.port}`,
		accounts,
		requests,
		reads,
		state,
		/** The accounts whose keys made tool calls, in order. */
		calls: () => requests.filter((r) => r.method === "tools/call").map((r) => r.account),
		stop: () => server.stop(true),
	};
}

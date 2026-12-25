// A stand-in for a web-data service: its hosted MCP server, its balance reads and its plain API, on one ephemeral
// loopback port.
// `recorded` holds what the real services answered; where nothing was recorded, the reply follows the service's
// documented shape and says so. Keys are made up, and each has an account that says how the service treats it.
// "{key}" in a reply or body becomes the key that was sent, as a service that quotes it back would.

/** An HTTP reply written out whole. An array of chunks arrives one by one; `drop` cuts the connection after them. */
export type Http = {
	status: number;
	body: string | readonly string[];
	headers?: Record<string, string>;
	drop?: boolean;
};
/** A JSON-RPC result or error, or an HTTP reply. */
export type Reply = { result: object } | { error: object } | Http;

/** An HTTP reply that is an event stream. */
export const streamed = (body: string | readonly string[], drop?: boolean): Http => ({
	status: 200,
	body,
	headers: { "content-type": "text/event-stream" },
	drop,
});

export type Account = {
	name: string;
	/** What is left, in the unit of the service's balance: credits, or dollars. */
	credits?: number;
	/** Bright Data's free credits left, which it reads apart from its dollars. */
	free?: number;
	/** The HTTP status the balance reads answer instead; one for each read when they differ. */
	usage?: number | (number | undefined)[];
	/** The address the balance reads redirect to. */
	moved?: string;
	/** When the service says the balance renews. */
	resets?: string;
	/** How long a balance read takes, in milliseconds. */
	readMs?: number;
	/** What the balance read answers, in place of the documented shape. */
	report?: object;
	/** The key's own spending limit; the service shows null when a key has none. */
	keyLimit?: { limit: number; used: number };
	/** What every tool call with this key answers. */
	call?: Reply;
	/** The HTTP reply this key meets on every MCP request, connecting and listing included. */
	door?: Http;
	/** The session number this key is given, "{key}" becoming the key. */
	numbered?: string;
	/** A session of this key is opened only once this has settled. */
	opening?: Promise<void>;
	/** What this key's `initialize` answers, in place of a result; the session number goes with it all the same. */
	initialized?: { result: object } | { error: object };
	/** The HTTP reply this key's `notifications/initialized` gets. */
	ready?: Http;
	/** This key's sessions are lost as soon as they are opened. */
	forgets?: boolean;
	/** What a GET with this key answers: a stream to listen on, or the rest of a cut one. */
	listen?: Http;
	/** How long a tool call takes, in milliseconds. A streamed one reports progress first and then takes that long. */
	slow?: number;
	/** A tool call with this key is answered only once this has settled, so that a test can hold it and let it go. */
	hold?: Promise<void>;
	/** The tools this key is shown; all of them unless said. */
	tools?: readonly string[];
	/** What the plain API answers this key. */
	api?: Http;
};

const text = (t: string) => [{ type: "text", text: t }];
export const ok = (t: string): Reply => ({ result: { content: text(t) } });
export const toolError = (t: string): Reply => ({ result: { isError: true, content: text(t) } });
const json = (status: number, body: object): Http => ({ status, body: JSON.stringify(body) });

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
	/** Bright Data, temporary: a tool error, although credits show. */
	asleep: toolError(
		"Account not active: The Bright Data account is not active. Tell the user to check the account status and "
			+ "billing (https://brightdata.com/cp/billing). Don't retry. Details: Customer is not active",
	),
	/** Firecrawl `jobs_search` with no credit: a success that holds these two fields. Its other fields were not kept. */
	firecrawlJobsSpent: ok(JSON.stringify({ error: "insufficient_credits", stopped: "team_quota" })),
	/** Firecrawl's direct API with no credit: HTTP 402. Its hosted refusal of a call was never seen. */
	firecrawlDirectSpent: json(402, {
		success: false,
		code: "insufficient_credits",
		requested_credits: 1,
		remaining_credits: 0,
		error:
			"Insufficient credits to perform this request: it can use up to 1 credits and your team has 0 left, with plan "
			+ "credits resetting at 2027-01-01.",
		resets_at: "2027-01-01",
	}),
	/** A made-up key at the three services that still connect and list, as each words its tool error. */
	exaMadeUp: toolError("web_search_exa error (401): Invalid API key."),
	zenrowsMadeUp: toolError("Zenrows error 401: ... AUTH002 ... Invalid API key."),
	firecrawlMadeUp: toolError("The Firecrawl API key is invalid or revoked."),
};

/** Replies never recorded, in the service's documented wording. */
export const documented = {
	/** Exa, no credit: HTTP 402 `NO_MORE_CREDITS`, which its hosted server words as a tool error. */
	exaSpent: toolError("web_search_exa error (402): You have exceeded your credits limit."),
	exaApiSpent: json(402, {
		requestId: "made-up",
		error: "You have exceeded your credits limit.",
		tag: "NO_MORE_CREDITS",
	}),
	exaApiMadeUp: json(401, { requestId: "made-up", error: "Invalid API key", tag: "INVALID_API_KEY" }),
	/** Firecrawl's hosted refusal of a scrape or search, in its direct API's words. */
	firecrawlSpent: toolError("Insufficient credits to perform this request: your team has 0 left."),
	/** Bright Data's own server, on a reached limit. */
	brightdataLimit: toolError(
		"Usage limit reached: The Bright Data account is out of free credits or funds, or the zone hit a limit set on "
			+ "it. Tell the user to check billing (https://brightdata.com/cp/billing) and zone limits "
			+ "(https://brightdata.com/cp/zones). Don't retry. Details: client_10100",
	),
	/** ZenRows `AUTH004`, HTTP 402. */
	zenrowsSpent: toolError("Zenrows error 402: ... AUTH004 ... Usage Exceeded."),
	/** Apify's hard limit, as its hosted server passes it on. */
	apifyLimit: toolError(
		"You've reached your monthly usage limit of $5.00, so Actor runs and other Apify services are blocked until "
			+ "your monthly usage cycle resets.",
	),
};

/** A made-up key, as each service was recorded to treat one. */
export function madeUp(service: string, name = "first"): Account {
	const door = recorded.madeUpKey;
	const treated: Record<string, Partial<Account>> = {
		exa: { call: recorded.exaMadeUp, api: documented.exaApiMadeUp },
		zenrows: { call: recorded.zenrowsMadeUp, usage: 401 },
		firecrawl: { call: recorded.firecrawlMadeUp, usage: 401, tools: TOOLS.slice(0, 3) },
	};
	return { name, ...(treated[service] ?? { door, usage: 401 }) };
}

/** Each service's documented reply to a balance read; none was recorded. An account says only what differs from a key
 *  with plenty left. */
const balances: Record<string, ((account: Account) => object)[]> = {
	tavily: [({ keyLimit, credits = 1000 }) => ({
		key: { usage: keyLimit?.used ?? 0, limit: keyLimit?.limit ?? null },
		account: { current_plan: "Researcher", plan_usage: 1000 - credits, plan_limit: 1000 },
	})],
	brightdata: [
		({ credits = 10 }) => ({ balance: credits, credit: 0, prepayment: 0, pending_costs: 0 }),
		({ free = 5000 }) => ({
			is_enabled: true,
			included_credits: 5000,
			used_credits: 5000 - free,
			left_credits: free,
		}),
	],
	apify: [({ credits = 5, resets = "2099-01-01T00:00:00.000Z" }) => ({
		data: {
			monthlyUsageCycle: { startAt: "2026-01-01T00:00:00.000Z", endAt: resets },
			limits: { maxMonthlyUsageUsd: 5 },
			current: { monthlyUsageUsd: 5 - credits },
		},
	})],
	zenrows: [({ credits = 5000, resets }) => ({
		status: "ACTIVE",
		period_ends_at: resets,
		usage_credits: 5000 - credits,
		credit_limit: 5000,
	})],
	firecrawl: [({ credits = 500, resets = null }) => ({
		success: true,
		data: { remainingCredits: credits, planCredits: 500, billingPeriodStart: null, billingPeriodEnd: resets },
	})],
};

/** A key whose every call Tavily refuses, with `credits` left at its balance read. */
export const spent = (name: string, credits = 0): Account => ({ name, credits, call: recorded.tavilySpent });
/** An error that names no request of the app's, as a service may give when it turns one away early. */
export const untied = (message: string, id: number | null = null) =>
	JSON.stringify({ jsonrpc: "2.0", id, error: { code: -32029, message } });
export const progress =
	"event: message\ndata: {\"jsonrpc\":\"2.0\",\"method\":\"notifications/progress\",\"params\":{\"progress\":1}}\n\n";

export const TOOLS = ["tavily_search", "tavily_extract", "tavily_crawl", "tavily_map", "tavily_research"];

export function standIn() {
	const accounts = new Map<string, Account>();
	const requests: { service: string; account: string; method: string; headers: Headers; body?: string }[] = [];
	const reads: string[] = [];
	/** The accounts whose requests the Hub dropped before they were done with. */
	const dropped: string[] = [];
	/** `sessions`: an `initialize` opens one, and a request that carries a session its key does not hold is a 404.
	 *  `late`: such a 404 for the request with this number is sent only once `until` has settled. */
	const state = {
		stream: false,
		sessions: false,
		late: undefined as { id: number; until: Promise<void> } | undefined,
	};
	/** The sessions that are open, each with the account that holds it. */
	const sessions = new Map<string, string>();
	let opened = 0;
	/** Balance reads under way, and the most there ever were at once. */
	let reading = 0;
	let mostReads = 0;

	const server = Bun.serve({
		hostname: "127.0.0.1",
		port: 0,
		idleTimeout: 0,
		async fetch(req) {
			const { pathname, search } = new URL(req.url);
			const [, part, service = "", ...rest] = pathname.split("/");
			const key = req.headers.get("authorization")?.replace(/^Bearer /, "") ?? req.headers.get("x-api-key") ?? "";
			const account = accounts.get(key);
			req.signal.addEventListener("abort", () => dropped.push(account?.name ?? "unknown"));
			if (part === "usage") {
				reads.push(account?.name ?? "unknown");
				mostReads = Math.max(mostReads, ++reading);
				await Bun.sleep(account?.readMs ?? 0);
				reading--;
				if (account?.moved) return Response.redirect(account.moved, 302);
				const read = Number(rest[0]);
				const status = !account ? 401 : [account.usage].flat()[Array.isArray(account.usage) ? read : 0];
				// Tavily's documented 401 body; none was recorded.
				if (status === 401) {
					return Response.json({ detail: { error: "Unauthorized: missing or invalid API key." } }, {
						status,
					});
				}
				if (status) return new Response("balance read unavailable", { status });
				return Response.json(account!.report ?? (balances[service] ?? balances.tavily!)[read]!(account!));
			}

			const sent = req.method === "GET" || req.method === "HEAD" ? undefined : await req.text();
			const msg = part === "mcp" && sent ? (JSON.parse(sent) as { id?: number; method?: string }) : {};
			requests.push({
				service,
				account: account?.name ?? "unknown",
				method: part === "api" ? `${req.method} /${rest.join("/")}${search}` : msg.method ?? req.method,
				headers: req.headers,
				body: sent,
			});
			const door = account ? account.door : recorded.madeUpKey;
			const quoted = (body: string) => body.replaceAll("{key}", key);
			const http = ({ status, body, headers = {}, drop }: Http) => {
				const quotedHeaders = Object.fromEntries(
					Object.entries(headers).map(([name, value]) => [name, quoted(value)]),
				);
				if (typeof body === "string" && !drop) {
					return new Response(quoted(body), { status, headers: quotedHeaders });
				}
				const chunks = async function*() {
					for (const chunk of [body].flat()) {
						yield quoted(chunk);
						await Bun.sleep(30);
					}
					if (drop) throw new Error("connection cut");
				};
				return new Response(chunks as unknown as BodyInit, { status, headers: quotedHeaders });
			};
			if (part === "api") {
				const plain = account ? account.api : documented.exaApiMadeUp;
				return http(
					plain ?? {
						status: 200,
						body: JSON.stringify({
							requestId: "made-up",
							results: [{ title: `answer from ${account!.name}` }],
						}),
						headers: { "content-type": "application/json" },
					},
				);
			}
			if (door) return http(door);
			const session = req.headers.get("mcp-session-id");
			const open = state.sessions && msg.method === "initialize"
				? account!.numbered?.replace("{key}", key) ?? `s${++opened}-${account!.name}`
				: undefined;
			if (open && !account!.forgets) sessions.set(open, account!.name);
			const ready = msg.method === "notifications/initialized";
			if (state.sessions && session !== null && !ready && sessions.get(session) !== account!.name) {
				if (state.late && state.late.id === msg.id) await state.late.until;
				// The protocol's 404 for a session the server has ended.
				const lost = {
					jsonrpc: "2.0",
					id: msg.id ?? null,
					error: { code: -32001, message: "Session not found" },
				};
				return Response.json(lost, { status: 404 });
			}
			if (state.sessions && req.method === "DELETE") {
				sessions.delete(session!);
				return new Response(null, { status: 200 });
			}
			if (req.method === "GET" && account!.listen) return http(account!.listen);
			if (open) await account!.opening;
			if (ready && account!.ready) return http(account!.ready);
			if (msg.id === undefined) return new Response(null, { status: 202 });
			const answer = (reply: object) => {
				const message = quoted(JSON.stringify({ jsonrpc: "2.0", id: msg.id, ...reply }));
				const number = open ?? (state.sessions ? session : null);
				const named: Record<string, string> = number ? { "mcp-session-id": number } : {};
				if (!state.stream) {
					return new Response(message, { headers: { "content-type": "application/json", ...named } });
				}
				const events = async function*() {
					yield progress;
					if (msg.method === "tools/call") {
						await account?.hold;
						await Bun.sleep(account?.slow ?? 0);
					}
					yield `event: message\ndata: ${message}\n\n`;
				};
				return new Response(events as unknown as BodyInit, {
					headers: { "content-type": "text/event-stream", ...named },
				});
			};
			if (msg.method === "initialize") {
				if (account!.initialized) return answer(account!.initialized);
				return answer({
					result: {
						protocolVersion: "2025-11-25",
						capabilities: { tools: {} },
						serverInfo: { name: service },
					},
				});
			}
			if (msg.method === "tools/list") {
				return answer({ result: { tools: (account!.tools ?? TOOLS).map((name) => ({ name })) } });
			}
			if (!state.stream) {
				await account!.hold;
				await Bun.sleep(account!.slow ?? 0);
			}
			const reply = account!.call ?? ok(`answer from ${account!.name}`);
			return "status" in reply ? http(reply) : answer(reply);
		},
	});

	return {
		url: `http://127.0.0.1:${server.port}`,
		accounts,
		requests,
		reads,
		dropped,
		sessions,
		state,
		get mostReads() {
			return mostReads;
		},
		/** The accounts whose keys made tool calls, or plain API requests, in order. */
		calls: () => requests.filter((r) => r.method === "tools/call" || r.method.includes(" ")).map((r) => r.account),
		stop: () => server.stop(true),
	};
}

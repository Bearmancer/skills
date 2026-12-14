import { readFileSync } from "node:fs";
import { join } from "node:path";

// Claude Code PreToolUse hook: checks only the session's first Firecrawl call. It is denied until a built-in web tool AND
// another provider have returned (both on the same URL, for a call that names one). Once one has run, no more checks.
// Opt out: `fc-ok` in the latest human prompt, or FC_GATE=off. An unreadable transcript allows the call.
// Source of truth: web-mcp-routing/hooks/; `rotate.py install --ladder` (mcp-key-rotation skill) copies it to ~/.claude/hooks/.
const GATED = /(?:firecrawl_(?:search|scrape|crawl|map|agent|interact)|alexandria_library_(?:search|read))$/;
const OTHER =
	/^mcp__(?:tavily|exa|tinyfish|brightdata|apify|zenrows|scrapegraph|fetch)__.*(?:search|fetch|extract|scrape|crawl|map|navigate)/i;
const OPT_OUT = /\bfc-ok\b/i;

const tier = (name, input) => {
	if (name === "WebSearch" || name === "WebFetch") return "builtin";
	if ((name === "Agent" || name === "Task") && input?.subagent_type === "web-fetch") return "builtin";
	return OTHER.test(name) && !/usage/i.test(name) ? "other" : null;
};

const norm = (url) => url.replace(/^https?:\/\//i, "").replace(/^www\./i, "").replace(/[/.,;:]+$/, "").toLowerCase();
const urls = (value) => {
	if (typeof value === "string") {
		const found = value.match(/https?:\/\/[^\s"'<>)\]]+/gi) ?? [];
		return found.map(norm);
	}
	return value && typeof value === "object" ? Object.values(value).flatMap(urls) : [];
};
const target = (input) => {
	const url = input?.url;
	return typeof url === "string" && url ? norm(url.trim()) : null;
};

const lines = (path) => {
	try {
		return readFileSync(path, "utf8").split("\n").flatMap((line) => {
			try {
				return [JSON.parse(line)];
			} catch {
				return [];
			}
		});
	} catch {
		return null;
	}
};

const textOf = (content) =>
	typeof content === "string"
		? content
		: (content ?? []).filter((b) => b.type === "text").map((b) => b.text).join("\n");

/** Returned cheaper-route calls, Firecrawl calls that ran (a denial is an error result), and the latest opt-out. */
const history = (entries) => {
	const calls = new Map();
	const done = [];
	let optOut = false;
	for (const entry of entries) {
		const content = entry.message?.content;
		if (entry.type === "user" && entry.origin?.kind === "human") optOut = OPT_OUT.test(textOf(content));
		if (!Array.isArray(content)) continue;
		for (const block of content) {
			if (entry.type === "assistant" && block.type === "tool_use") {
				const kind = GATED.test(block.name) ? "firecrawl" : tier(block.name, block.input);
				if (kind) calls.set(block.id, { kind, input: block.input });
			}
			if (entry.type === "user" && block.type === "tool_result") {
				const call = calls.get(block.tool_use_id);
				if (call && !(call.kind === "firecrawl" && block.is_error)) done.push(call);
			}
		}
	}
	return { done, optOut };
};

const decide = (payload) => {
	const { tool_name: name = "", tool_input: input, transcript_path: path, agent_id: agent } = payload;
	if (process.env.FC_GATE === "off" || !GATED.test(name) || !path) return "";
	const main = lines(path);
	if (!main) return "";
	const { done, optOut } = history(main);
	if (optOut) return "";
	if (agent) {
		done.push(
			...history(lines(join(path.replace(/\.jsonl$/, ""), "subagents", `agent-${agent}.jsonl`)) ?? []).done,
		);
	}
	if (done.some((c) => c.kind === "firecrawl")) return "";
	const url = target(input);
	const tried = (kind) => done.some((c) => c.kind === kind && (!url || urls(c.input).includes(url)));
	const missing = [];
	if (!tried("builtin")) missing.push(url ? "WebFetch" : "WebSearch");
	if (!tried("other")) missing.push(`tinyfish/tavily/exa ${url ? "fetch" : "search"}`);
	if (!missing.length) return "";
	return `Use Firecrawl last. Read ~/.claude/CLAUDE.md and the web-mcp-routing skill; try ${missing.join(", then ")}${
		url ? ` on ${input.url}` : ""
	} first. (User override: \`fc-ok\`.)`;
};

let payload = {};
try {
	payload = JSON.parse(readFileSync(0, "utf8"));
} catch {}
const deny = decide(payload);
if (deny) {
	process.stdout.write(
		JSON.stringify({
			hookSpecificOutput: {
				hookEventName: "PreToolUse",
				permissionDecision: "deny",
				permissionDecisionReason: deny,
			},
		}),
	);
}

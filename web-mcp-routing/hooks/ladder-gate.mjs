import { readFileSync } from "node:fs";
import { join } from "node:path";

// Claude Code PreToolUse hook: checks only the session's first Firecrawl call. It is denied until a built-in web tool AND
// another provider have returned (both on the same URL, for a call that names one). Once one has run, no more checks.
// Opt out: `fc-ok` in the latest owner prompt (a non-meta user row, as claude-config's Turn defines it), or FC_GATE=off.
// An unreadable transcript allows the call; a half-written line is skipped.
// Runs from the installed web-mcp-routing skill's hooks/ folder; never copied.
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
				const entry = JSON.parse(line);
				return entry && typeof entry === "object" ? [entry] : [];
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
		: (Array.isArray(content) ? content : []).filter((b) => b.type === "text").map((b) => b.text).join("\n");

const promptOf = (entry) =>
	entry.attachment?.type === "queued_command" ? textOf(entry.attachment.prompt) : textOf(entry.message?.content);
const isOwner = (entry) => {
	if (
		entry.attachment?.type !== "queued_command" && (entry.type !== "user" || entry.isMeta || entry.isCompactSummary)
	) {
		return false;
	}
	const text = promptOf(entry).trim();
	return text !== "" && !/^(<task-notification|<system-reminder|\[Request interrupted)/.test(text);
};

/** Returned cheaper-route calls, Firecrawl calls that ran (a denial is an error result), and the latest opt-out. */
const history = (entries) => {
	const calls = new Map();
	const done = [];
	let optOut = false;
	for (const entry of entries) {
		const content = entry.message?.content;
		if (isOwner(entry)) optOut = OPT_OUT.test(promptOf(entry));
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

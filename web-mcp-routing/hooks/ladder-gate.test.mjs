import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { after, test } from "node:test";
import { fileURLToPath } from "node:url";

const HOOK = join(dirname(fileURLToPath(import.meta.url)), "ladder-gate.mjs");
const TMP = mkdtempSync(join(tmpdir(), "ladder-gate-"));
after(() => rmSync(TMP, { recursive: true, force: true }));

const PAGE = "https://example.com/a";
const human = (text) => ({ type: "user", origin: { kind: "human" }, message: { content: text } });
const use = (id, name, input = {}) => ({
	type: "assistant",
	message: { content: [{ type: "tool_use", id, name, input }] },
});
const result = (id, is_error = false) => ({
	type: "user",
	message: { content: [{ type: "tool_result", tool_use_id: id, content: "ok", is_error }] },
});
const ran = (id, name, input) => [use(id, name, input), result(id)];

let n = 0;
const write = (entries, path = join(TMP, `t${n++}.jsonl`)) => {
	mkdirSync(dirname(path), { recursive: true });
	writeFileSync(path, entries.map((e) => JSON.stringify(e)).join("\n"));
	return path;
};
const gate = (entries, tool = "mcp__firecrawl__firecrawl_search", input = { query: "q" }, extra = {}, env = {}) => {
	const payload = { tool_name: tool, tool_input: input, transcript_path: write(entries), ...extra };
	const run = spawnSync(process.execPath, [HOOK], {
		input: JSON.stringify(payload),
		encoding: "utf8",
		env: { ...process.env, FC_GATE: "", ...env },
	});
	assert.equal(run.status, 0, run.stderr);
	return run.stdout ? JSON.parse(run.stdout).hookSpecificOutput.permissionDecisionReason : "";
};

const BOTH = [...ran("1", "WebSearch", { query: "q" }), ...ran("2", "mcp__tavily__tavily_search", { query: "q" })];

test("a Firecrawl search from the start is denied and names both cheaper routes", () => {
	const reason = gate([human("find x")]);
	assert.match(reason, /^Use Firecrawl last\./);
	assert.match(
		reason,
		/CLAUDE\.md and the web-mcp-routing skill; try WebSearch, then tinyfish\/tavily\/exa search first/,
	);
});

test("one cheaper tier is not enough", () => {
	assert.match(gate([human("x"), ...ran("1", "WebSearch")]), /try tinyfish\/tavily\/exa search/);
	assert.match(gate([human("x"), ...ran("2", "mcp__tinyfish__search")]), /try WebSearch first/);
});

test("both tiers returned: allowed", () => {
	assert.equal(gate([human("x"), ...BOTH]), "");
});

test("a call still in flight (parallel batch) does not count", () => {
	assert.notEqual(gate([human("x"), use("1", "WebSearch"), use("2", "mcp__tavily__tavily_search")]), "");
});

test("a usage read is not an attempt", () => {
	assert.match(
		gate([human("x"), ...ran("1", "WebSearch"), ...ran("2", "mcp__tinyfish__get_search_usage")]),
		/try tinyfish/,
	);
});

test("only the first Firecrawl call is checked: once one has run, the rest pass", () => {
	const first = ran("9", "mcp__firecrawl__firecrawl_search", { query: "q" });
	assert.equal(gate([human("x"), ...first, human("y")], "mcp__firecrawl__firecrawl_scrape", { url: PAGE }), "");
});

test("a denied or in-flight Firecrawl call does not count as the first", () => {
	const fc = use("9", "mcp__firecrawl__firecrawl_search");
	assert.notEqual(gate([human("x"), fc, result("9", true)]), "");
	assert.notEqual(gate([human("x"), fc]), "");
});

test("a scrape needs both tiers on that URL", () => {
	const scrape = (history) => gate([human("x"), ...history], "mcp__firecrawl__firecrawl_scrape", { url: PAGE });
	assert.match(scrape(BOTH), /on https:\/\/example\.com\/a/);
	const agent = ran("3", "Agent", { subagent_type: "web-fetch", prompt: `read ${PAGE}.` });
	assert.equal(
		scrape([...agent, ...ran("4", "mcp__tavily__tavily_extract", { urls: ["http://www.example.com/a/"] })]),
		"",
	);
	assert.notEqual(scrape([...agent, ...ran("4", "mcp__fetch__fetch", { url: `${PAGE}bc` })]), "");
});

test("alexandria, map, crawl and agent are gated; status, paper and feedback tools are not", () => {
	for (
		const t of [
			"alexandria_library_search",
			"alexandria_library_read",
			"firecrawl_map",
			"firecrawl_crawl",
			"firecrawl_agent",
		]
	) {
		assert.notEqual(gate([human("x")], `mcp__firecrawl__${t}`), "", t);
	}
	for (
		const t of [
			"firecrawl_agent_status",
			"firecrawl_search_feedback",
			"firecrawl_research_search_papers",
			"firecrawl_credit_usage",
		]
	) {
		assert.equal(gate([human("x")], `mcp__firecrawl__${t}`), "", t);
	}
});

test("opt-outs: fc-ok from the human, FC_GATE=off; a mere mention of firecrawl is not one", () => {
	assert.equal(gate([human("fc-ok, scrape it")]), "");
	assert.equal(gate([human("x")], undefined, undefined, {}, { FC_GATE: "off" }), "");
	assert.notEqual(gate([human("stop using Firecrawl first")]), "");
	assert.notEqual(gate([human("x"), { type: "user", isMeta: true, message: { content: "fc-ok" } }]), "");
});

test("a subagent's own transcript counts", () => {
	const main = write([human("x")], join(TMP, "s1.jsonl"));
	write(BOTH, join(TMP, "s1", "subagents", "agent-abc.jsonl"));
	const payload = {
		tool_name: "mcp__firecrawl__firecrawl_search",
		tool_input: {},
		transcript_path: main,
		agent_id: "abc",
	};
	const run = spawnSync(process.execPath, [HOOK], {
		input: JSON.stringify(payload),
		encoding: "utf8",
		env: { ...process.env, FC_GATE: "" },
	});
	assert.equal(run.stdout, "");
});

test("an unreadable transcript allows the call", () => {
	assert.equal(gate([], undefined, undefined, { transcript_path: join(TMP, "none.jsonl") }), "");
});

test("the owner is a user row that is not meta, as claude-config's Turn defines it", () => {
	const row = (text, extra = {}) => ({ type: "user", message: { content: text }, ...extra });
	assert.equal(gate([row("fc-ok")]), "");
	assert.equal(gate([row([{ type: "text", text: "fc-ok" }])]), "");
	assert.equal(gate([{ type: "attachment", attachment: { type: "queued_command", prompt: "fc-ok" } }]), "");
	assert.notEqual(gate([row("x"), row("fc-ok", { isMeta: true })]), "");
	assert.notEqual(gate([row("x"), row("fc-ok", { isCompactSummary: true })]), "");
	assert.notEqual(gate([row("x"), row("<system-reminder>fc-ok</system-reminder>")]), "");
	assert.notEqual(gate([row("x"), row("<task-notification>fc-ok</task-notification>")]), "");
	assert.notEqual(gate([row("x"), row("[Request interrupted by user] fc-ok")]), "");
	assert.notEqual(gate([row("fc-ok"), row("go on")]), "");
});

test("a half-written transcript line is skipped, not fatal", () => {
	const path = write([human("x"), ...BOTH]);
	writeFileSync(path, `${readFileSync(path, "utf8")}\n{"type":"assistant","message":{"con\n42\nnull`);
	const run = spawnSync(process.execPath, [HOOK], {
		input: JSON.stringify({ tool_name: "mcp__firecrawl__firecrawl_search", tool_input: {}, transcript_path: path }),
		encoding: "utf8",
		env: { ...process.env, FC_GATE: "" },
	});
	assert.equal(run.status, 0, run.stderr);
	assert.equal(run.stdout, "");
});

test("half-written hook input allows the call and does not throw", () => {
	const run = spawnSync(process.execPath, [HOOK], { input: "{\"tool_name\":\"mcp__firecr", encoding: "utf8" });
	assert.equal(run.status, 0, run.stderr);
	assert.equal(run.stdout, "");
});

import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, utimesSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";

const HOOKS = import.meta.dirname;
const HOOK = join(HOOKS, "key-rotate.mjs");
const PLUGIN = join(HOOKS, "opencode-key-rotate.js");
const ROTATED = "{\"rotated\":true,\"reason\":\"rotated\",\"from\":\"A\",\"to\":\"B\",\"headroom\":null}";
const answer = (reason, extra = {}) => JSON.stringify({ rotated: false, reason, ...extra });

// A stand-in for the rotation command: logs argv, answers `classify` and `handle-failure` from the environment.
const FAKE = `import { appendFileSync, readFileSync, writeFileSync } from "node:fs";
const a = process.argv.slice(2);
const dir = process.env.FAKE_DIR;
appendFileSync(dir + "/calls.log", a.join(" ") + "\\n");
if (a[0] === "classify") {
	appendFileSync(dir + "/classify.log", readFileSync(0, "utf8") + "\\n");
	if (process.env.FAKE_CLASS) process.stdout.write(JSON.stringify({ class: process.env.FAKE_CLASS }));
}
if (a[0] === "handle-failure") {
	if (process.env.FAKE_ONCE) {
		try {
			writeFileSync(dir + "/rotated.flag", "1", { flag: "wx" });
			process.stdout.write(process.env.FAKE_ANSWER);
		} catch {
			process.stdout.write(JSON.stringify({ rotated: false, reason: "already-rotated" }));
		}
	} else process.stdout.write(process.env.FAKE_ANSWER ?? ${JSON.stringify(ROTATED)});
}
`;
// A stand-in rotate.py for the locator tests: tags every call so the test sees which copy was found.
const STUB_PY = `import os, sys
from pathlib import Path
Path(os.environ["FAKE_DIR"], "calls.log").open("a").write(os.environ.get("TAG", "?") + " " + " ".join(sys.argv[1:]) + "\\n")
if sys.argv[1] == "handle-failure":
    print('{"rotated": true, "reason": "rotated", "from": "A", "to": "B", "headroom": null}')
`;

const sandbox = () => mkdtempSync(join(tmpdir(), "key-rotate-"));
const envFor = (dir, extra = {}) => {
	const env = { ...process.env, FAKE_DIR: dir, KEY_ROTATE_DIR: dir, ...extra };
	for (
		const name of [
			"KEY_ROTATE_CMD",
			"MCP_KEY_ROTATION_DIR",
			"ROTATE_PROFILE",
			"KEY_ROTATE_MCP_CONFIG",
			"FAKE_CLASS",
			"FAKE_ANSWER",
			"FAKE_ONCE",
		]
	) if (!(name in extra)) delete env[name];
	return env;
};
const lines = (file) => (existsSync(file) ? readFileSync(file, "utf8").split("\n").filter(Boolean) : []);

function run(payload, { env = {}, args = [], hook = HOOK, dir = sandbox() } = {}) {
	writeFileSync(join(dir, "fake.mjs"), FAKE);
	const full = envFor(dir, {
		MCP_KEY_ROTATION_DIR: POOLS_ROOT,
		KEY_ROTATE_CMD: JSON.stringify([process.execPath, join(dir, "fake.mjs")]),
		...env,
	});
	const call = (p) =>
		spawnSync(process.execPath, [hook, ...args], { input: JSON.stringify(p), env: full, encoding: "utf8" });
	const r = call(payload);
	assert.equal(r.status, 0, r.stderr);
	const out = r.stdout ? JSON.parse(r.stdout).hookSpecificOutput : null;
	return { out, dir, r, call, calls: lines(join(dir, "calls.log")) };
}

const fail = (tool_name, error = "HTTP 402: insufficient credits", extra = {}) => ({
	hook_event_name: "PostToolUseFailure",
	tool_name,
	tool_use_id: "toolu_1",
	error,
	...extra,
});
const bash = (command, stdout, event = "PostToolUse") => ({
	hook_event_name: event,
	tool_name: "Bash",
	tool_input: { command },
	tool_response: { stdout, stderr: "" },
});
const mcpConfig = (dir, argv) => {
	const path = join(dir, "mcp.json");
	writeFileSync(path, JSON.stringify({ mcpServers: { apify: { command: "uv", args: argv } } }));
	return path;
};
const LAUNCH = ["run", "/x/rotate.py", "--service", "apify", "--client", "claude"];

const POOLS = {
	schema: 1,
	services: ["apify", "brightdata", "exa", "firecrawl", "scrapegraph", "tavily", "tinyfish", "zenrows"],
	credit_signal: {
		pattern:
			"insufficient[ _]credits|out of credits|not enough credits|no credits (?:left|remaining)|(?:http|status|code|error)\\W{0,3}402\\b|\\b402 payment|payment required|quota exceeded|exceeded your (?:monthly )?(?:quota|limit|credits)|usage (?:hard )?limit|credit limit reached",
		flags: "i",
	},
	pools: {
		apify: { env: "APIFY_TOKEN", tool_aliases: ["apify"] },
		brightdata: { env: "BRIGHTDATA_API_KEY", tool_aliases: ["brightdata"] },
		exa: { env: "EXA_API_KEY", tool_aliases: ["exa"] },
		firecrawl: {
			env: "FIRECRAWL_API_KEY",
			tool_aliases: ["firecrawl", "alexandria", "people_company", "jobs_search"],
		},
		scrapegraph: { env: "SGAI_API_KEY", tool_aliases: ["scrapegraph", "sgai"] },
		tavily: { env: "TAVILY_API_KEY", tool_aliases: ["tavily"] },
		tinyfish: { env: "TINYFISH_API_KEY", tool_aliases: ["tinyfish"] },
		zenrows: { env: "ZENROWS_API_KEY", tool_aliases: ["zenrows"] },
	},
};
const writePools = (root) => {
	mkdirSync(join(root, "rotation"), { recursive: true });
	writeFileSync(join(root, "rotation", "pools.json"), JSON.stringify(POOLS));
};
const POOLS_ROOT = mkdtempSync(join(tmpdir(), "key-rotate-pools-"));
writePools(POOLS_ROOT);
const SERVICES = POOLS.services;
const TOOLS = {
	apify: "mcp__apify__call-actor",
	brightdata: "mcp__brightdata__scrape_as_markdown",
	exa: "mcp__exa__web_search_exa",
	firecrawl: "mcp__firecrawl__firecrawl_scrape",
	scrapegraph: "mcp__scrapegraph__scrape",
	tavily: "mcp__tavily__tavily_search",
	tinyfish: "mcp__tinyfish__run",
	zenrows: "mcp__zenrows__scrape",
};

for (const svc of SERVICES) {
	test(`${svc}: an MCP failure with credit text rotates with class credit and says what to do`, () => {
		const { out, calls } = run(fail(TOOLS[svc]));
		assert.match(
			calls.at(-1),
			new RegExp(
				`^handle-failure --service ${svc} --client claude --route mcp --class credit --min-interval 10$`,
			),
		);
		assert.match(
			out.additionalContext,
			new RegExp(`^${svc} is out of credits\\. Active key is now B \\(headroom unknown\\)\\.`),
		);
	});
	test(`${svc}: a Bash call to its keyed CLI rotates on credit text even at exit 0`, () => {
		const { out, calls } = run(
			bash(`uv run rotate.py --service ${svc} --run ${svc} get x`, "Error: 402 Payment Required"),
		);
		assert.equal(
			calls.at(-1),
			`handle-failure --service ${svc} --client cli --route bash --class credit --min-interval 10`,
		);
		assert.match(out.additionalContext, /Retry through the key loader: rotate\.py --service/);
		assert.match(out.additionalContext, /Key rotated to the next pool key; retry the call with it\./);
	});
	test(`${svc}: a successful MCP call whose text mentions 402 does nothing`, () => {
		const { out, calls } = run({
			hook_event_name: "PostToolUse",
			tool_name: TOOLS[svc],
			tool_response: { content: "ok, 402 rows, insufficient credits in the sample" },
		});
		assert.equal(out, null);
		assert.deepEqual(calls, []);
	});
}

test("MCP isError on a PostToolUse event rotates; the failure event is the usual path", () => {
	const { calls } = run({
		hook_event_name: "PostToolUse",
		tool_name: TOOLS.apify,
		tool_use_id: "t1",
		tool_response: { isError: true, content: "HTTP 402 payment required" },
	});
	assert.match(calls.at(-1), /--class credit/);
});

test("a tool outside the key pools is ignored", () => {
	const { out, calls } = run(fail("mcp__fibery__query"));
	assert.equal(out, null);
	assert.deepEqual(calls, []);
});

// ---- the Bash regression: arbitrary output text never rotates

test("REGRESSION: a non-keyed Bash command whose stdout holds 402 and insufficient-credits text does not rotate", () => {
	const stdout = "HTTP 402 Payment Required: insufficient credits; quota exceeded";
	for (
		const command of [
			"curl -s https://example.test/api",
			"echo apify 402",
			"tavily search foo",
			"rg \"rotate.py --service tavily --run\" docs",
			"cat notes.md # rotate.py --service tavily --run",
			"echo hi && uv run rotate.py --service tavily --fingerprints",
		]
	) {
		for (const event of ["PostToolUse", "PostToolUseFailure"]) {
			const { out, calls } = run(bash(command, stdout, event));
			assert.equal(out, null, command);
			assert.deepEqual(calls, [], command);
		}
	}
});

test("Bash rotate.py --follow and --client forms are detected, including after a pipe and with env prefixes", () => {
	for (
		const command of [
			"uv run rotate.py --service tavily --follow --run tavily search x",
			"uv run C:/skill/mcp-key-rotation/rotate.py --service tavily --client claude --follow --run tavily search x",
			"cd x && FOO=1 uv run \"C:\\skill\\rotate.py\" --service=tavily --run tavily search x",
			"uv run --quiet rotate.py --client cli --service tavily --run tavily search x | head",
		]
	) {
		const { calls } = run(bash(command, "402 payment required"));
		assert.equal(
			calls.at(-1),
			"handle-failure --service tavily --client cli --route bash --class credit --min-interval 10",
			command,
		);
	}
});

test("a Bash 401 text does not rotate, and the Bash route never asks classify for bad_key", () => {
	const { out, calls } = run(
		bash(
			"uv run rotate.py --service tavily --run tavily search x",
			"HTTP 401 Unauthorized invalid-token",
			"PostToolUseFailure",
		),
		{ env: { FAKE_CLASS: "bad_key" } },
	);
	assert.equal(out, null);
	assert.deepEqual(calls, []);
});

test("a Bash failure passes --route bash --client cli and rotates even with no start marker or MCP child", () => {
	const { calls } = run(bash("uv run rotate.py --service apify --run apify x", "HTTP 402", "PostToolUseFailure"));
	assert.match(calls.at(-1), /--route bash/);
	assert.doesNotMatch(calls.at(-1), /--call-started/);
});

// ---- bad_key delegation: node never reads errors.bad_key

test("classify answering bad_key makes the hook proceed to handle-failure with class bad_key", () => {
	const { calls, out } = run(fail(TOOLS.apify, "invalid-token", { tool_use_id: "t9" }), {
		env: { FAKE_CLASS: "bad_key" },
	});
	assert.match(calls[0], /^classify --service apify --route mcp --text-stdin$/);
	assert.match(calls.at(-1), /^handle-failure --service apify --client claude --route mcp --class bad_key/);
	assert.match(
		out.additionalContext,
		/the API key was rejected \(confirmed by the vendor\); rotated to the next account/,
	);
});

test("classify answering nothing stops the hook; a target-site 401, 403 or unauthorized never rotates", () => {
	for (
		const text of [
			"invalid-token",
			"HTTP 401 Unauthorized",
			"403 Forbidden",
			"Unauthorized",
			"blocked by target: 401",
		]
	) {
		for (const tool of Object.values(TOOLS)) {
			const { out, calls } = run(fail(tool, text));
			assert.equal(out, null, `${tool} ${text}`);
			assert.deepEqual(
				calls.map((c) => c.split(" ")[0]),
				["classify"],
			);
		}
	}
});

test("the hook never reads errors.bad_key itself", () => {
	assert.doesNotMatch(readFileSync(HOOK, "utf8"), /bad_key"?\]?\.text|errors\.bad_key|\.errors\b/);
});

test("credit text is classified in node: classify is not asked, and the class is credit", () => {
	const { calls } = run(fail(TOOLS.apify, "HTTP 402"), { env: { FAKE_CLASS: "bad_key" } });
	assert.equal(calls.filter((c) => c.startsWith("classify")).length, 0);
	assert.match(calls.at(-1), /--class credit/);
});

// ---- message text per reason

const FOLLOW = [...LAUNCH, "--follow", "--run", "node", "x.js"];
const PLAIN = [...LAUNCH, "--run", "node", "x.js"];
const say = (reason, extra, argv, tool = TOOLS.apify, payload = fail(tool)) => {
	const dir = sandbox();
	const env = { FAKE_ANSWER: reason === "rotated" ? ROTATED : answer(reason, extra) };
	if (argv) env.KEY_ROTATE_MCP_CONFIG = mcpConfig(dir, argv);
	return run(payload, { env, dir }).out?.additionalContext ?? null;
};

test("rotated on a --follow server says retry the call", () =>
	assert.match(say("rotated", {}, FOLLOW), /--follow: retry the call/));
test("rotated on a server without --follow says do not retry this MCP call", () =>
	assert.match(
		say("rotated", {}, PLAIN),
		/do not retry this MCP call: the server still holds the old key; use the CLI route or reconnect/i,
	));
test("rotated on a server not launched through rotate.py says so", () =>
	assert.match(
		say("rotated", {}, ["run", "/x/rr.py", "keys", "--service", "apify", "--run", "node"]),
		/was not launched through rotate\.py/,
	));
test("stale-child says retry only if --follow and rotates nothing more", () => {
	const text = say("stale-child", {}, PLAIN);
	assert.match(text, /key already rotated; retry only if the server is --follow, else reconnect/);
	assert.doesNotMatch(text, /key-valid|vendor confirms/);
});
test("MCP already-rotated says retry only if --follow", () =>
	assert.match(
		say("already-rotated", {}, FOLLOW),
		/key already rotated; retry only if the server is --follow, else reconnect/,
	));
test("CLI already-rotated says retry through the key loader, never reconnect", () => {
	const text = say(
		"already-rotated",
		{},
		null,
		"Bash",
		bash("uv run rotate.py --service apify --run apify x", "HTTP 402"),
	);
	assert.match(text, /key already rotated; retry through the key loader: rotate\.py --service apify --run/);
	assert.doesNotMatch(text, /reconnect/);
});
test("exhausted says every account is spent until its reset", () =>
	assert.match(say("exhausted", {}, PLAIN), /every account is spent until its reset/));
test("key-valid says the failure is not a key problem", () =>
	assert.match(
		say("key-valid", {}, PLAIN),
		/vendor confirms the active key is valid; this failure is not a key problem, read the error/,
	));
test("unverifiable says the key was not rotated", () =>
	assert.match(say("unverifiable", {}, PLAIN), /the key could not be verified, so it was not rotated/));
test("a failure for no-signal answers nothing to the model", () => assert.equal(say("no-signal", {}, PLAIN), null));

// ---- parallel calls, markers, spawn timeout

test("two parallel failures with the same --call-started rotate once", async () => {
	const dir = sandbox();
	writeFileSync(join(dir, "fake.mjs"), FAKE);
	const env = envFor(dir, {
		MCP_KEY_ROTATION_DIR: POOLS_ROOT,
		KEY_ROTATE_CMD: JSON.stringify([process.execPath, join(dir, "fake.mjs")]),
		FAKE_ONCE: "1",
		FAKE_ANSWER: ROTATED,
	});
	for (const id of ["tA", "tB"]) {
		spawnSync(process.execPath, [HOOK], {
			input: JSON.stringify({ hook_event_name: "PreToolUse", tool_name: TOOLS.apify, tool_use_id: id }),
			env,
		});
	}
	const starts = ["tA", "tB"].map((id) => readFileSync(join(dir, "starts", id), "utf8"));
	for (const id of ["tA", "tB"]) writeFileSync(join(dir, "starts", id), starts[0]);
	const outputs = await Promise.all(
		["tA", "tB"].map(
			(id) =>
				new Promise((resolve) => {
					const child = spawn(process.execPath, [HOOK], { env });
					let out = "";
					child.stdout.on("data", (d) => (out += d));
					child.on("close", () => resolve(out));
					child.stdin.end(JSON.stringify(fail(TOOLS.apify, "HTTP 402", { tool_use_id: id })));
				}),
		),
	);
	const calls = lines(join(dir, "calls.log")).filter((c) => c.startsWith("handle-failure"));
	assert.equal(calls.length, 2);
	assert.ok(calls.every((c) => c.endsWith(`--call-started ${starts[0]}`)));
	assert.equal(outputs.filter((o) => /Active key is now/.test(o)).length, 1);
	assert.equal(outputs.filter((o) => /key already rotated/.test(o)).length, 1);
});

test("a start marker is written on Pre, passed as --call-started and deleted on Post; markers older than a day are pruned", () => {
	const dir = sandbox();
	const { call } = run({ hook_event_name: "PreToolUse", tool_name: TOOLS.apify, tool_use_id: "toolu_X" }, { dir });
	const marker = join(dir, "starts", "toolu_X");
	assert.ok(existsSync(marker));
	const ts = readFileSync(marker, "utf8");
	mkdirSync(join(dir, "starts"), { recursive: true });
	const old = join(dir, "starts", "toolu_OLD");
	writeFileSync(old, "1");
	utimesSync(old, new Date(Date.now() - 2 * 864e5), new Date(Date.now() - 2 * 864e5));
	call({ hook_event_name: "PreToolUse", tool_name: TOOLS.apify, tool_use_id: "toolu_Y" });
	assert.ok(!existsSync(old));
	const post = call(fail(TOOLS.apify, "HTTP 402", { tool_use_id: "toolu_X" }));
	assert.equal(post.status, 0);
	assert.ok(!existsSync(marker));
	assert.ok(lines(join(dir, "calls.log")).at(-1).endsWith(`--call-started ${ts}`));
	const ok = call({
		hook_event_name: "PostToolUse",
		tool_name: TOOLS.apify,
		tool_use_id: "toolu_Y",
		tool_response: { content: "ok" },
	});
	assert.equal(ok.status, 0);
	assert.ok(!existsSync(join(dir, "starts", "toolu_Y")));
});

test("every rotate.py spawn carries a timeout of at least 25 s", () => {
	const source = readFileSync(HOOK, "utf8");
	assert.ok(Number(source.match(/const TIMEOUT = (\d+)/)[1]) >= 25000);
	assert.equal(source.match(/spawnSync\(/g).length, 1);
	assert.match(source, /spawnSync\([\s\S]*?timeout: TIMEOUT/);
});

test("two rotate.py spawns at most, and their timeouts sum under the 65 s hook timeout", () => {
	const source = readFileSync(HOOK, "utf8");
	assert.ok(2 * Number(source.match(/const TIMEOUT = (\d+)/)[1]) < 65000);
	assert.equal(source.match(/\brun\(loc,/g).length, 2);
});

test("a Bash result that does not launch rotate.py exits before locating or loading anything", () => {
	const dir = sandbox();
	const loose = join(dir, "loose");
	mkdirSync(loose);
	const hook = join(loose, "key-rotate.mjs");
	copyFileSync(HOOK, hook);
	const { out, r, calls } = run(bash("git status", "Error: 402 Payment Required"), {
		dir,
		hook,
		env: { KEY_ROTATE_CMD: "", ...withHome(dir) },
	});
	assert.equal(out, null);
	assert.deepEqual(calls, []);
	assert.equal(r.stderr, "");
	assert.equal(existsSync(join(dir, "hook.log")), false);
});

test("KEY_ROTATE_DIR relocates only the hook's markers and log, never the state root passed to rotate.py", () => {
	const { calls, dir } = run(fail(TOOLS.apify));
	assert.ok(calls.every((c) => !/--state-root|--env-path/.test(c)));
	assert.match(readFileSync(join(dir, "hook.log"), "utf8"), /^PostToolUseFailure apify rotated profile=none$/m);
});

test("a failing rotation command leaves the call alone and never blocks tool use", () => {
	const { out, r } = run(fail(TOOLS.apify), {
		env: { KEY_ROTATE_CMD: JSON.stringify([process.execPath, "-e", "process.exit(3)"]) },
	});
	assert.equal(out, null);
	assert.match(r.stderr, /handle-failure failed/);
});

// ---- connectors (claude.ai accounts: rotation cannot reach them)

const CONNECTOR = "mcp__fc1f3c07-232f-43b3-8bfc-ec05ae365b14__firecrawl_scrape";
test("an exhausted claude.ai connector is marked, not rotated, then blocked before the next call", () => {
	const { out, dir, call, calls } = run(fail(CONNECTOR));
	assert.match(out.additionalContext, /connector bills one claude\.ai account, so retry through the CLI/);
	assert.deepEqual(calls, []);
	assert.ok(existsSync(join(dir, "firecrawl-connector-exhausted")));
	const pre = JSON.parse(call({ hook_event_name: "PreToolUse", tool_name: CONNECTOR }).stdout).hookSpecificOutput;
	assert.equal(pre.permissionDecision, "deny");
	assert.match(pre.permissionDecisionReason, /--service firecrawl --run/);
});

test("a stale connector mark older than a day does not block", () => {
	const { dir, call } = run({ hook_event_name: "PreToolUse", tool_name: CONNECTOR });
	writeFileSync(join(dir, "firecrawl-connector-exhausted"), String(Date.now() - 2 * 864e5));
	assert.equal(call({ hook_event_name: "PreToolUse", tool_name: CONNECTOR }).stdout, "");
});

test("firecrawl aliases (alexandria, people_company, jobs_search) on a connector count as firecrawl", () => {
	for (const t of ["alexandria_library_read", "people_company_search", "jobs_search"]) {
		const { out } = run(fail(`mcp__fc1f3c07-232f-43b3-8bfc-ec05ae365b14__${t}`));
		assert.match(out.additionalContext, /firecrawl connector/);
	}
});

// ---- profile: route text and pool names come from the profile and KEY_ROTATE_MCP_CONFIG, not the real ~/.claude.json

test("a profile pool (zzrot) is a service, and route text reads KEY_ROTATE_MCP_CONFIG", () => {
	const dir = sandbox();
	const profile = join(dir, "profile.json");
	writeFileSync(profile, JSON.stringify({ pools: { zzrot: { env: "ZZROT_API_KEY" } } }));
	const config = join(dir, "mcp.json");
	writeFileSync(
		config,
		JSON.stringify({
			mcpServers: {
				zzrot: {
					command: "uv",
					args: [
						"run",
						"/x/rotate.py",
						"--service",
						"zzrot",
						"--client",
						"claude",
						"--follow",
						"--run",
						"uv",
						"run",
						"stub.py",
					],
				},
			},
		}),
	);
	const { out, calls } = run(fail("mcp__zzrot__zzrot_search"), {
		dir,
		env: { ROTATE_PROFILE: profile, KEY_ROTATE_MCP_CONFIG: config },
	});
	assert.match(calls.at(-1), /--service zzrot /);
	assert.match(out.additionalContext, /--follow: retry the call/);
	assert.match(readFileSync(join(dir, "hook.log"), "utf8"), /PostToolUseFailure zzrot rotated profile=ok/);
});

test("--probe writes the marker only when the profile is readable", () => {
	const dir = sandbox();
	const profile = join(dir, "profile.json");
	writeFileSync(profile, "{}");
	run({ hook_event_name: "SessionStart" }, {
		dir,
		args: ["--probe"],
		env: { ROTATE_PROFILE: join(dir, "missing.json") },
	});
	assert.ok(!existsSync(join(dir, "hook.log")));
	run({ hook_event_name: "SessionStart" }, {
		dir,
		args: ["--probe"],
		env: { ROTATE_PROFILE: profile, KEY_ROTATE_MCP_CONFIG: "x" },
	});
	assert.match(readFileSync(join(dir, "hook.log"), "utf8"), /^profile=ok event=SessionStart mcpconfig=set$/m);
});

// ---- locator (index 1h)

function skillCopy(root, tag) {
	mkdirSync(join(root, "hooks"), { recursive: true });
	mkdirSync(join(root, "rotation"), { recursive: true });
	copyFileSync(HOOK, join(root, "hooks", "key-rotate.mjs"));
	writePools(root);
	writeFileSync(join(root, "rotate.py"), STUB_PY.replace("\"?\"", JSON.stringify(tag)));
	return join(root, "hooks", "key-rotate.mjs");
}
const withHome = (dir, extra = {}) => ({ HOME: dir, USERPROFILE: dir, ...extra });
const tags = (dir) => lines(join(dir, "calls.log")).map((c) => c.split(" ")[0]);

test("locator: KEY_ROTATE_CMD wins over MCP_KEY_ROTATION_DIR and the relative path", () => {
	const dir = sandbox();
	skillCopy(join(dir, "web"), "WEB");
	const { calls } = run(fail(TOOLS.apify), { dir, env: { MCP_KEY_ROTATION_DIR: join(dir, "web") } });
	assert.ok(calls.length > 0 && tags(dir).every((t) => t === "handle-failure"));
});

test("locator: MCP_KEY_ROTATION_DIR wins over the relative path", () => {
	const dir = sandbox();
	const hook = skillCopy(join(dir, "own"), "OWN");
	skillCopy(join(dir, "web"), "WEB");
	const r = run(fail(TOOLS.apify), {
		dir,
		hook,
		env: { KEY_ROTATE_CMD: "", MCP_KEY_ROTATION_DIR: join(dir, "web"), ...withHome(dir) },
	});
	assert.deepEqual([...new Set(tags(dir))], ["WEB"]);
	assert.ok(r.out);
});

test("locator: the path relative to a skill's hooks/ directory", () => {
	const dir = sandbox();
	const hook = skillCopy(join(dir, "own"), "OWN");
	run(fail(TOOLS.apify), { dir, hook, env: { KEY_ROTATE_CMD: "", ...withHome(dir) } });
	assert.deepEqual([...new Set(tags(dir))], ["OWN"]);
});

test("locator: the ~/.claude/skills default, then ~/.agents/skills, for a hook outside any skill", () => {
	for (const home of [".claude/skills/mcp-key-rotation", ".agents/skills/mcp-key-rotation"]) {
		const dir = sandbox();
		skillCopy(join(dir, home), "HOME");
		const loose = join(dir, "loose");
		mkdirSync(loose);
		const hook = join(loose, "key-rotate.mjs");
		copyFileSync(HOOK, hook);
		run(fail(TOOLS.apify), { dir, hook, env: { KEY_ROTATE_CMD: "", ...withHome(dir) } });
		assert.deepEqual([...new Set(tags(dir))], ["HOME"], home);
	}
});

test("locator: nothing found does nothing, blocks nothing and logs the install step", () => {
	const dir = sandbox();
	const loose = join(dir, "loose");
	mkdirSync(loose);
	const hook = join(loose, "key-rotate.mjs");
	copyFileSync(HOOK, hook);
	const { out, r, calls } = run(fail(TOOLS.apify), { dir, hook, env: { KEY_ROTATE_CMD: "", ...withHome(dir) } });
	assert.equal(out, null);
	assert.deepEqual(calls, []);
	assert.match(r.stderr, /install the mcp-key-rotation skill/);
	assert.match(readFileSync(join(dir, "hook.log"), "utf8"), /none-found install=the mcp-key-rotation skill/);
});

test("the OpenCode plugin parses as a module", () => {
	const dir = sandbox();
	const copy = join(dir, "plugin.mjs");
	const plugin = [
		PLUGIN,
		join(homedir(), ".agents/skills/mcp-key-rotation/hooks/opencode-key-rotate.js"),
		join(homedir(), ".claude/skills/mcp-key-rotation/hooks/opencode-key-rotate.js"),
	].find((p) => existsSync(p));
	assert.ok(plugin, "opencode-key-rotate.js not found next to the hook or in an installed mcp-key-rotation skill");
	copyFileSync(plugin, copy);
	const r = spawnSync(process.execPath, ["--check", copy], { encoding: "utf8" });
	assert.equal(r.status, 0, r.stderr);
});

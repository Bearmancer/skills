import { spawnSync } from "node:child_process";
import {
	appendFileSync,
	existsSync,
	mkdirSync,
	readdirSync,
	readFileSync,
	statSync,
	unlinkSync,
	writeFileSync,
} from "node:fs";
import { homedir } from "node:os";
import { delimiter, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

// Claude Code hook: rotates a keyed web-data pool when its MCP server or keyed CLI reports a credit or bad-key failure.
// Runs from the installed mcp-key-rotation skill's hooks/ folder (registered in ~/.claude/settings.json); never copied.
const HERE = dirname(fileURLToPath(import.meta.url));
const DIR = process.env.KEY_ROTATE_DIR ?? join(homedir(), ".rigor");
const DAY = 864e5;
const TIMEOUT = 28000;
const NAME = (path) => path.split(/[\\/]/).pop();

const log = (...parts) => {
	if (!process.env.KEY_ROTATE_DIR) return;
	try {
		mkdirSync(DIR, { recursive: true });
		appendFileSync(join(DIR, "hook.log"), `${parts.join(" ")}\n`);
	} catch {}
};
const profileOk = () => {
	try {
		JSON.parse(readFileSync(process.env.ROTATE_PROFILE ?? "", "utf8"));
		return true;
	} catch {
		return false;
	}
};
const stdin = () => {
	try {
		return JSON.parse(readFileSync(0, "utf8"));
	} catch {
		return {};
	}
};

// ---- locator (index 1h): KEY_ROTATE_CMD, MCP_KEY_ROTATION_DIR, relative to a skill's hooks/ directory, home defaults
const splitCmd = (raw) => {
	const text = raw.trim();
	if (text.startsWith("[")) {
		try {
			const value = JSON.parse(text);
			if (Array.isArray(value) && value.length) return value.map(String);
		} catch {}
	}
	return text.split(/\s+/).filter(Boolean);
};
const skillDirs = () => {
	const dirs = [];
	if (process.env.MCP_KEY_ROTATION_DIR) dirs.push(process.env.MCP_KEY_ROTATION_DIR);
	if (NAME(HERE) === "hooks") dirs.push(join(HERE, ".."));
	dirs.push(join(homedir(), ".claude/skills/mcp-key-rotation"), join(homedir(), ".agents/skills/mcp-key-rotation"));
	return dirs;
};
const locate = () => {
	if (process.env.KEY_ROTATE_CMD) {
		const cmd = splitCmd(process.env.KEY_ROTATE_CMD);
		if (cmd.length) return { cmd, rotate: cmd.find((a) => NAME(a) === "rotate.py") ?? null };
	}
	for (const dir of skillDirs()) {
		const rotate = join(dir, "rotate.py");
		if (existsSync(rotate)) return { cmd: ["uv", "run", rotate], rotate };
	}
	return null;
};
const poolsPath = (loc) => {
	const found = [
		loc.rotate ? join(dirname(loc.rotate), "rotation/pools.json") : null,
		...skillDirs().map((d) => join(d, "rotation/pools.json")),
	];
	return found.find((p) => p && existsSync(p));
};
const escape = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const loadPools = (path) => {
	const base = JSON.parse(readFileSync(path, "utf8"));
	const aliases = {};
	for (const [name, pool] of Object.entries(base.pools)) {
		aliases[name] = pool.tool_aliases?.length
			? pool.tool_aliases
			: [name];
	}
	const services = [...base.services];
	try {
		const profile = JSON.parse(readFileSync(process.env.ROTATE_PROFILE ?? "", "utf8"));
		for (const [name, pool] of Object.entries(profile.pools ?? {})) {
			if (!services.includes(name)) services.push(name);
			if (pool.tool_aliases?.length) aliases[name] = pool.tool_aliases;
			else aliases[name] ??= [name];
		}
	} catch {}
	return { services, aliases, credit: new RegExp(base.credit_signal.pattern, base.credit_signal.flags) };
};

// ---- which pool does this call belong to
const aliasRe = (pools, svc) => new RegExp(`(?<![a-z])(?:${pools.aliases[svc].map(escape).join("|")})(?![a-z])`);
const mcpService = (pools, tool) => {
	const [, server = "", ...rest] = tool.split("__");
	const connector = /^[0-9a-f]{8}-[0-9a-f]{4}-/.test(server);
	const subject = (connector ? rest.join("__") : server).toLowerCase();
	return { svc: pools.services.find((s) => aliasRe(pools, s).test(subject)), connector, server };
};
// Only a command that itself launches `rotate.py --service S ... --run` counts: never arbitrary output text.
const keyedBash = (pools, command) =>
	pools.services.find((s) =>
		new RegExp(
			`(?:^|[;&|(]\\s*)(?:[A-Za-z_]\\w*=\\S*\\s+)*(?:uv\\s+run\\s+(?:-{1,2}\\S+\\s+)*)?["']?(?:\\S*[\\\\/])?rotate\\.py\\b["']?[^;&|]*?\\s--service[ =]${
				escape(s)
			}(?=\\s)[^;&|]*?\\s--run(?=\\s|$)`,
		).test(command)
	);

// ---- start markers (PreToolUse time per tool_use_id)
const markerPath = (id) => join(DIR, "starts", String(id).replace(/[^\w-]/g, "_"));
const writeMarker = (id) => {
	if (!id) return;
	try {
		mkdirSync(join(DIR, "starts"), { recursive: true });
		writeFileSync(markerPath(id), String(Date.now()));
		for (const name of readdirSync(join(DIR, "starts"))) {
			const file = join(DIR, "starts", name);
			if (Date.now() - statSync(file).mtimeMs > DAY) unlinkSync(file);
		}
	} catch {}
};
const takeMarker = (id) => {
	if (!id) return null;
	try {
		const ts = Number(readFileSync(markerPath(id), "utf8"));
		unlinkSync(markerPath(id));
		return Number.isFinite(ts) ? ts : null;
	} catch {
		return null;
	}
};

// ---- how the MCP server was launched (profile-aware: KEY_ROTATE_MCP_CONFIG lists config files)
const launchInfo = (server) => {
	const paths = (process.env.KEY_ROTATE_MCP_CONFIG ?? join(homedir(), ".claude.json")).split(delimiter).filter(
		Boolean,
	);
	for (const path of paths) {
		try {
			const entry = (JSON.parse(readFileSync(path, "utf8")).mcpServers ?? {})[server];
			if (!entry) continue;
			const argv = [entry.command, ...(entry.args ?? [])].filter(Boolean).map(String);
			return {
				launched: argv.some((a) => NAME(a) === "rotate.py") && argv.includes("--run"),
				follow: argv.includes("--follow"),
			};
		} catch {}
	}
	return { launched: false, follow: false };
};

const cliLine = (svc) => `rotate.py --service ${svc} --run <cli>`;
const AUTO =
	"Owner ruling: auto-rotation is approved, so retry with the new key now and keep working; do not switch to another service, stop or ask first.";
const message = (svc, answer, cls, route, info, server) => {
	const now = `${answer.to ?? "the next account"} (${
		answer.headroom == null ? "headroom unknown" : `${answer.headroom} left`
	})`;
	switch (answer.reason) {
		case "rotated": {
			const what = cls === "bad_key"
				? `${svc}: the API key was rejected (confirmed by the vendor); rotated to the next account, now ${now}.`
				: `${svc} is out of credits. Active key is now ${now}.`;
			if (route === "bash") return `${what} Retry through the key loader: ${cliLine(svc)} . ${AUTO}`;
			if (info.follow) return `${what} The ${server} server is --follow: retry the call. ${AUTO}`;
			if (!info.launched) {
				return `${what} The ${server} MCP was not launched through rotate.py, so the rotated key does not reach it: do not retry this MCP call; use the CLI route or restart the client.`;
			}
			return `${what} Do not retry this MCP call: the server still holds the old key; use the CLI route or reconnect.`;
		}
		case "stale-child":
			return `${svc}: key already rotated; retry only if the server is --follow, else reconnect.`;
		case "already-rotated":
			return route === "bash"
				? `${svc}: key already rotated; retry through the key loader: ${cliLine(svc)}`
				: `${svc}: key already rotated; retry only if the server is --follow, else reconnect.`;
		case "exhausted":
			return `${svc}: every account is spent until its reset. Do not retry; use another route.`;
		case "key-valid":
			return `${svc}: the vendor confirms the active key is valid; this failure is not a key problem, read the error.`;
		case "unverifiable":
			return `${svc}: the key could not be verified, so it was not rotated.`;
		default:
			return null;
	}
};

const run = (loc, args, input) => {
	const r = spawnSync(loc.cmd[0], [...loc.cmd.slice(1), ...args], {
		input,
		encoding: "utf8",
		timeout: TIMEOUT,
		windowsHide: true,
	});
	if (r.status !== 0) process.stderr.write(`key-rotate: ${args[0]} failed: ${r.stderr || r.error}\n`);
	return r;
};
const json = (r) => {
	try {
		return JSON.parse(r.stdout ?? "");
	} catch {
		return null;
	}
};

const main = () => {
	const p = stdin();
	const event = p.hook_event_name ?? "";
	if (process.argv.includes("--probe")) {
		if (profileOk()) {
			log(`profile=ok event=${event} mcpconfig=${process.env.KEY_ROTATE_MCP_CONFIG ? "set" : "unset"}`);
		}
		return;
	}
	const tool = p.tool_name ?? "";
	const isMcp = tool.startsWith("mcp__");
	if (!isMcp && tool !== "Bash") return;
	if (!isMcp && !/rotate\.py/.test(p.tool_input?.command ?? "")) return;
	const loc = locate();
	if (!loc) {
		log("none-found install=the mcp-key-rotation skill");
		process.stderr.write(
			"key-rotate: rotate.py not found (set KEY_ROTATE_CMD or MCP_KEY_ROTATION_DIR, or install the mcp-key-rotation skill)\n",
		);
		return;
	}
	const path = poolsPath(loc);
	if (!path) return;
	let pools;
	try {
		pools = loadPools(path);
	} catch (exc) {
		process.stderr.write(`key-rotate: cannot read pools.json: ${exc.message}\n`);
		return;
	}
	const say = (context) =>
		process.stdout.write(
			JSON.stringify({ hookSpecificOutput: { hookEventName: event, additionalContext: context } }),
		);
	const profile = profileOk() ? "ok" : "none";

	let svc;
	let connector = false;
	let server = "";
	if (isMcp) ({ svc, connector, server } = mcpService(pools, tool));
	else svc = keyedBash(pools, p.tool_input?.command ?? "");
	if (!svc) return;
	const mark = join(DIR, `${svc}-connector-exhausted`);

	if (event === "PreToolUse") {
		if (!isMcp) return;
		if (connector && existsSync(mark) && Date.now() - Number(readFileSync(mark, "utf8")) < DAY) {
			process.stdout.write(
				JSON.stringify({
					hookSpecificOutput: {
						hookEventName: event,
						permissionDecision: "deny",
						permissionDecisionReason:
							`The ${svc} connector is out of credits. It bills one claude.ai account, so key rotation cannot reach it. Use the CLI now and keep working; do not stop or ask: ${
								cliLine(svc)
							}`,
					},
				}),
			);
		} else if (!connector) writeMarker(p.tool_use_id);
		return;
	}
	if (event !== "PostToolUse" && event !== "PostToolUseFailure") return;
	const started = isMcp ? takeMarker(p.tool_use_id) : null;

	// Classification: MCP only on a failure event or isError; Bash only for a keyed CLI, on credit text even at exit 0.
	const flagged = event === "PostToolUseFailure" || p.tool_response?.isError === true;
	if (isMcp && !flagged) return;
	const text = JSON.stringify(p.tool_response ?? p.error ?? "").slice(0, 20000);
	let cls = pools.credit.test(text) ? "credit" : null;
	if (!cls && isMcp && !connector) {
		const verdict = json(run(loc, ["classify", "--service", svc, "--route", "mcp", "--text-stdin"], text));
		if (verdict?.class === "bad_key") cls = "bad_key";
	}
	if (!cls) return;

	if (connector) {
		mkdirSync(DIR, { recursive: true });
		writeFileSync(mark, String(Date.now()));
		log(event, svc, "connector");
		say(`The ${svc} connector bills one claude.ai account, so retry through the CLI: ${cliLine(svc)} . ${AUTO}`);
		return;
	}
	const route = isMcp ? "mcp" : "bash";
	const when = started ? ["--call-started", String(started)] : ["--min-interval", "10"];
	const args = [
		"handle-failure",
		"--service",
		svc,
		"--client",
		isMcp ? "claude" : "cli",
		"--route",
		route,
		"--class",
		cls,
		...when,
	];
	const answer = json(run(loc, args));
	if (!answer) {
		log(event, svc, "error", `profile=${profile}`);
		return;
	}
	log(event, svc, answer.reason, `profile=${profile}`);
	const text2 = message(svc, answer, cls, route, isMcp ? launchInfo(server) : {}, server);
	if (text2) say(text2);
};

main();

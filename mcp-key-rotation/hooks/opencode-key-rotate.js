import { Plugin } from "@opencode/plugin/effect";
import { Effect } from "effect";
import { spawn } from "node:child_process";
import { appendFileSync, existsSync, mkdirSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { delimiter, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

// OpenCode plugin: rotates a keyed web-data pool when its MCP tool fails on credit or a vendor-confirmed bad key.
// The one copied client file: OpenCode loads a plugin and its packages only from ~/.config/opencode/plugins/, so
// `rotate.py install --plugin` copies it there and `rotate.py doctor` flags a drifted copy.
// OpenCode evaluates a plugin module twice per run, so handled events are tracked on globalThis.
const HERE = dirname(fileURLToPath(import.meta.url));
const DIR = process.env.KEY_ROTATE_DIR ?? join(homedir(), ".rigor");
const TIMEOUT = 30000;
const NAME = (path) => String(path).split(/[\\/]/).pop();
const SEEN = (globalThis.__mcpKeyRotateSeen ??= new Set());
const STARTS = (globalThis.__mcpKeyRotateStarts ??= new Map());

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
const escape = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const loadPools = (loc) => {
	const path = [
		loc.rotate ? join(dirname(loc.rotate), "rotation/pools.json") : null,
		...skillDirs().map((d) => join(d, "rotation/pools.json")),
	].find((p) => p && existsSync(p));
	if (!path) return null;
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

// With codemode:false the event tool is <server>_<tool>.
const serviceOf = (pools, tool) => {
	const lower = String(tool).toLowerCase();
	for (const svc of pools.services) {
		const alias = pools.aliases[svc].find((a) => lower.startsWith(`${a.toLowerCase()}_`));
		if (alias) return { svc, server: alias };
	}
	return {};
};

const launchInfo = (names) => {
	const paths = (process.env.KEY_ROTATE_MCP_CONFIG
		?? [join(homedir(), ".config/opencode/opencode.json"), join(process.cwd(), "opencode.json")].join(
			delimiter,
		)).split(delimiter).filter(Boolean);
	for (const path of paths) {
		try {
			const servers = JSON.parse(readFileSync(path, "utf8")).mcp?.servers ?? {};
			const entry = names.map((n) => servers[n]).find(Boolean);
			if (!entry || entry.disabled) continue;
			const argv = (Array.isArray(entry.command) ? entry.command : String(entry.command ?? "").split(/\s+/)).map(
				String,
			);
			return {
				launched: argv.some((a) => NAME(a) === "rotate.py") && argv.includes("--run"),
				follow: argv.includes("--follow"),
			};
		} catch {}
	}
	return { launched: false, follow: false };
};

const AUTO =
	"Owner ruling: auto-rotation is approved, so retry with the new key now and keep working; do not switch to another service, stop or ask first.";
const message = (svc, answer, cls, info, server) => {
	const now = `${answer.to ?? "the next account"} (${
		answer.headroom == null ? "headroom unknown" : `${answer.headroom} left`
	})`;
	switch (answer.reason) {
		case "rotated": {
			const what = cls === "bad_key"
				? `${svc}: the API key was rejected (confirmed by the vendor); rotated to the next account, now ${now}.`
				: `${svc} is out of credits. Active key is now ${now}.`;
			if (info.follow) return `${what} The ${server} server is --follow: retry the call. ${AUTO}`;
			if (!info.launched) {
				return `${what} The ${server} MCP was not launched through rotate.py, so the rotated key does not reach it: do not retry this MCP call; use the CLI route or restart the client.`;
			}
			return `${what} Do not retry this MCP call: the server still holds the old key; use the CLI route or reconnect.`;
		}
		case "stale-child":
		case "already-rotated":
			return `${svc}: key already rotated; retry only if the server is --follow, else reconnect.`;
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

const exec = (loc, args, input) =>
	new Promise((resolve) => {
		let out = "";
		let done = false;
		const finish = (code) => {
			if (done) return;
			done = true;
			clearTimeout(timer);
			resolve({ code, out });
		};
		let child;
		try {
			child = spawn(loc.cmd[0], [...loc.cmd.slice(1), ...args], {
				windowsHide: true,
				stdio: ["pipe", "pipe", "ignore"],
			});
		} catch {
			return resolve({ code: 1, out });
		}
		const timer = setTimeout(() => {
			child.kill();
			finish(124);
		}, TIMEOUT);
		child.stdout.on("data", (d) => (out += d));
		child.on("error", () => finish(1));
		child.on("close", (code) => finish(code));
		child.stdin.on("error", () => {});
		child.stdin.end(input ?? "");
	});
const json = (r) => {
	try {
		return JSON.parse(r.out);
	} catch {
		return null;
	}
};

async function handle(event) {
	const loc = locate();
	if (!loc) return log("none-found install=rotate.py install --plugin");
	const pools = loadPools(loc);
	if (!pools) return;
	const { svc, server } = serviceOf(pools, event.tool);
	if (!svc) return;
	const started = STARTS.get(event.id);
	STARTS.delete(event.id);
	const text = String(event.error?.message ?? JSON.stringify(event.result ?? "")).slice(0, 20000);
	let cls = pools.credit.test(text) ? "credit" : null;
	if (!cls) {
		const verdict = json(await exec(loc, ["classify", "--service", svc, "--route", "mcp", "--text-stdin"], text));
		if (verdict?.class === "bad_key") cls = "bad_key";
	}
	if (!cls) return;
	const when = started ? ["--call-started", String(started)] : ["--min-interval", "10"];
	const answer = json(
		await exec(loc, [
			"handle-failure",
			"--service",
			svc,
			"--client",
			"opencode",
			"--route",
			"mcp",
			"--class",
			cls,
			...when,
		]),
	);
	const profile = profileOk() ? "ok" : "none";
	if (!answer) return log("plugin", svc, "error", `profile=${profile}`);
	log("plugin", svc, answer.reason, `profile=${profile}`);
	const line = message(svc, answer, cls, launchInfo([svc, server]), server);
	if (!line) return;
	if (event.error && typeof event.error.message === "string") event.error.message += `\n\n${line}`;
	else if (event.result && Array.isArray(event.result.content)) {
		event.result.content.push({ type: "text", text: line });
	} else if (event.result && typeof event.result.content === "string") event.result.content += `\n\n${line}`;
}

export default Plugin.define({
	id: "mcp-key-rotate",
	effect: (ctx) =>
		Effect.gen(function*() {
			yield* ctx.tool.hook("execute.before", (event) => {
				try {
					STARTS.set(event.id, Date.now());
				} catch {}
				return Effect.void;
			});
			yield* ctx.tool.hook("execute.after", (event) => {
				try {
					log("plugin-after", event.tool, event.status);
					if (event.status !== "error" && event.result?.isError !== true) return Effect.void;
					if (SEEN.has(event.id)) return Effect.void;
					SEEN.add(event.id);
				} catch {
					return Effect.void;
				}
				// An after-hook that throws turns the call into an error the model sees: swallow everything.
				return Effect.promise(() =>
					handle(event).catch((exc) => log("plugin-error", String(exc?.message ?? exc).slice(0, 200)))
				);
			});
		}),
});

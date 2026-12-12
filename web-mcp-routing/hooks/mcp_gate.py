"""Host gate: every keyed MCP server in both clients must be launched through `rotate.py --run`.

Source of truth: web-mcp-routing/hooks/; `rotate.py install --gate` copies it to ~/.mcp-servers/mcp_gate.py.

    mcp_gate.py                  default: a legacy `rr.py keys` entry is a WARN, a rotate.py entry is checked
    mcp_gate.py --only tavily    that server is checked strictly in both clients (repeatable)
    mcp_gate.py --strict         every keyed entry must be a rotate.py --follow launch with a matching --client
    mcp_gate.py --inventory      one masked line per server
    mcp_gate.py --selftest       fixtures proving each rule fires and passes

Exit 0 only when no entry is DRIFT. `--strict` and `--only` also require `--follow` (the stdio proxy that respawns the
server on the new key), so a rotation reaches the next call of the same session.
"""

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

KEYED = ("apify", "brightdata", "exa", "firecrawl", "scrapegraph", "tavily", "tinyfish", "zenrows")
CLIENT_NAME = {"CC": "claude", "OC": "opencode"}
REF = re.compile(r"^(\{env:[A-Za-z0-9_]+\}|\$\{[A-Za-z0-9_]+\})$")
EMBEDDED = re.compile(r"\{env:|\$\{")


def entry_from(argv, server):
    values = [*server.get("headers", {}).values(), *server.get("environment", {}).values(), *server.get("env", {}).values()]
    return {"argv": [str(a) for a in argv], "values": [str(v) for v in values], "text": json.dumps(server)}


def cc_argv(s):
    return [str(a) for a in ([s["command"]] if "command" in s else []) + s.get("args", [])]


def oc_argv(s):
    command = s.get("command", [])
    return command.split() if isinstance(command, str) else [str(a) for a in command]


def cc_entries(path):
    servers = json.loads(path.read_text(encoding="utf-8")).get("mcpServers", {})
    return {name: entry_from(cc_argv(s), s) for name, s in servers.items()}


def oc_entries(path):
    servers = json.loads(path.read_text(encoding="utf-8")).get("mcp", {}).get("servers", {})
    return {name: entry_from(oc_argv(s), s) for name, s in servers.items() if not s.get("disabled")}


def base(token):
    return re.split(r"[\\/]", token)[-1]


def _after(argv, flag):
    return argv[argv.index(flag) + 1] if flag in argv[:-1] else None


def rotate_launch(name, argv):
    """`{client, follow}` when argv launches `rotate.py --service <name> ... --run`, else None."""
    if "--run" not in argv:
        return None
    head = argv[: argv.index("--run")]
    if not any(base(a) == "rotate.py" for a in head) or _after(head, "--service") != name:
        return None
    return {"client": _after(head, "--client"), "follow": "--follow" in head}


def rr_launched(name, argv):
    paired = any(argv[i] == "--service" and argv[i + 1] == name for i in range(len(argv) - 1))
    return paired and "keys" in argv and "--run" in argv


def reasons(name, entry, client="CC", strict=False):
    """(drift reasons, warn reasons) for one server entry."""
    drift, warn = [], []
    if '"headersHelper"' in entry["text"]:
        drift.append("uses headersHelper")
    if EMBEDDED.search(entry["text"]):
        drift.append("contains an {env:} or ${} reference")
    if name not in KEYED:
        return drift, warn
    launch = rotate_launch(name, entry["argv"])
    if launch is not None:
        want = CLIENT_NAME[client]
        problem = None
        if launch["client"] is None:
            problem = "rotate.py launch has no --client"
        elif launch["client"] != want:
            problem = f"--client {launch['client']} does not match the {want} client"
        if problem:
            (drift if strict else warn).append(problem)
        if strict and not launch["follow"]:
            drift.append("rotate.py launch has no --follow")
    elif rr_launched(name, entry["argv"]):
        (drift if strict else warn).append("legacy rr.py keys launch; move it to rotate.py --run")
    else:
        drift.append("not launched through rotate.py --run")
    if any(v and not REF.match(v) for v in entry["values"]):
        drift.append("literal header or env value")
    return drift, warn


def inventory(client, servers, argv_of):
    rows = []
    for name, s in sorted(servers.items()):
        argv = argv_of(s)
        via = f"rotate:{name}" if rotate_launch(name, argv) else f"rr:{name}" if rr_launched(name, argv) else (argv[0] if argv else s.get("url", "-"))
        fields = [f"{k}={'ref' if REF.match(str(v)) else 'literal' if v else 'empty'}" for key in ("headers", "env", "environment") for k, v in s.get(key, {}).items()]
        rows.append(f"{client}\t{name}\t{s.get('type') or ('http' if 'url' in s else 'stdio')}\t{via}\t{','.join(fields) or '-'}")
    return rows


def report(client, entries, strict=False, only=(), out=print):
    drifts = warns = 0
    for name in KEYED:
        if name not in entries:
            out(f"{client} {name}: DRIFT absent from client config")
            drifts += 1
    for name in sorted(entries):
        drift, warn = reasons(name, entries[name], client, strict or name in only)
        drifts += bool(drift)
        warns += bool(warn)
        if name in KEYED or drift or warn:
            parts = [f"DRIFT {'; '.join(drift)}"] if drift else []
            parts += [f"WARN {'; '.join(warn)}"] if warn else []
            out(f"{client} {name}: " + (" | ".join(parts) if parts else "ok"))
    return drifts, warns


def selftest():
    results = []

    def expect(label, ok):
        results.append(ok)
        print(f"selftest {'PASS' if ok else 'FAIL'}: {label}")

    def entry(*argv):
        return entry_from(list(argv), {})

    plain = entry("uv", "run", "rotate.py", "--service", "tavily", "--client", "claude", "--run", "node", "x.js")
    follow = entry("uv", "run", "C:/skill/rotate.py", "--service", "tavily", "--client", "claude", "--follow", "--run", "node", "x.js")
    legacy = entry("uv", "run", "rr.py", "keys", "--service", "tavily", "--run", "node", "x.js")
    no_client = entry("uv", "run", "rotate.py", "--service", "tavily", "--run", "node", "x.js")
    wrong_client = entry("uv", "run", "rotate.py", "--service", "tavily", "--client", "opencode", "--follow", "--run", "node", "x.js")
    other_service = entry("uv", "run", "rotate.py", "--service", "exa", "--client", "claude", "--run", "node", "x.js")
    expect("a --follow rotate.py entry passes default and --strict", reasons("tavily", follow, "CC") == ([], []) and reasons("tavily", follow, "CC", True) == ([], []))
    expect("a plain rotate.py --run entry passes by default and is DRIFT under --strict (no --follow)", reasons("tavily", plain, "CC") == ([], []) and reasons("tavily", plain, "CC", True) == (["rotate.py launch has no --follow"], []))
    expect("a legacy rr.py keys entry is WARN by default", reasons("tavily", legacy, "CC") == ([], ["legacy rr.py keys launch; move it to rotate.py --run"]))
    drift_strict = reasons("tavily", legacy, "CC", True)[0]
    expect("a legacy rr.py keys entry is DRIFT under --strict and --only", bool(drift_strict))
    only_lines = []
    drifts, warns = report("CC", {"tavily": legacy}, only=("tavily",), out=only_lines.append)
    expect("--only makes that one server DRIFT (others stay WARN-free)", any("tavily: DRIFT legacy" in line for line in only_lines) and drifts >= 1)
    expect("an entry without --client is WARN by default and DRIFT under --strict", bool(reasons("tavily", no_client, "CC")[1]) and not reasons("tavily", no_client, "CC")[0] and bool(reasons("tavily", no_client, "CC", True)[0]))
    expect("a --client for the other client is DRIFT under --strict", bool(reasons("tavily", wrong_client, "CC", True)[0]) and reasons("tavily", wrong_client, "OC", True) == ([], []))
    expect("a rotate.py launch for another service does not satisfy this one", "not launched through rotate.py --run" in reasons("tavily", other_service, "CC")[0])
    bad_exa = entry_from([], {"type": "remote", "url": "https://x", "headers": {"X-API-Key": "{env:EXA_API_KEY}"}})
    bad_sg = entry_from(["uvx", "scrapegraph-mcp"], {"headers": {"SGAI-APIKEY": "${SGAI_API_KEY}"}})
    helper = {"type": "http", "url": "https://x", "headersHelper": "uv run rotate.py --service tinyfish --run node key-header.mjs"}
    bad_tf = entry_from(["uv", "run", "rotate.py", "--service", "tinyfish", "--client", "claude", "--run", "node"], helper)
    bad_keyless = entry_from([], {"type": "http", "url": "https://x", "headersHelper": "node h.mjs"})
    literal = entry_from(["uv", "run", "rotate.py", "--service", "tavily", "--client", "claude", "--run", "node"], {"env": {"TAVILY_API_KEY": "literal-value"}})
    fired = [reasons("exa", bad_exa)[0], reasons("scrapegraph", bad_sg)[0], reasons("tinyfish", bad_tf)[0], reasons("fetch", bad_keyless)[0], reasons("tavily", literal)[0]]
    expect("bad fixtures fire: unlaunched exa, scrapegraph, headersHelper (keyed and keyless), a literal value", all(fired) and "uses headersHelper" in fired[2] and "literal header or env value" in fired[4])
    hosted = entry("uv", "run", "C:/skill/rotate.py", "--service", "scrapegraph", "--client", "claude", "--follow", "--run", "uv", "run", "--no-project", "C:/skill/rotation/launchers/scrapegraph_hosted.py")
    ref_argv = ["uv", "run", "rotate.py", "--service", "scrapegraph", "--client", "claude", "--follow", "--run", "npx", "-y", "mcp-remote@0.17.2", "--header", "X-API-Key:${SGAI_API_KEY}"]
    with_ref = entry_from(ref_argv, {"command": "uv", "args": ref_argv[1:]})
    expect("the scrapegraph hosted launcher entry passes --strict, and a ${} header in the config is DRIFT", reasons("scrapegraph", hosted, "CC", True) == ([], []) and "contains an {env:} or ${} reference" in reasons("scrapegraph", with_ref, "CC", True)[0])
    secret = "sk-SELFTEST-SECRET"
    rows = inventory("OC", {"exa": {"type": "remote", "url": "https://x", "headers": {"X-API-Key": secret, "R": "{env:R}"}}}, oc_argv)
    expect(f"inventory masks values: {rows[0]}", secret not in rows[0] and "X-API-Key=literal" in rows[0] and "R=ref" in rows[0])
    opencode = {"mcp": {"servers": {"tavily": {"command": ["uv", "run", "rotate.py", "--service", "tavily", "--client", "opencode", "--run", "node"], "disabled": True}}}}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "opencode.json"
        path.write_text(json.dumps(opencode), encoding="utf-8")
        expect("a disabled OpenCode server is left out of the entries", oc_entries(path) == {})
    return 0 if all(results) else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--inventory", action="store_true")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--only", action="append", default=[], choices=KEYED, metavar="SERVICE")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    home = Path.home()
    cc_path, oc_path = home / ".claude.json", home / ".config" / "opencode" / "opencode.json"
    if args.inventory:
        cc = json.loads(cc_path.read_text(encoding="utf-8")).get("mcpServers", {})
        oc = json.loads(oc_path.read_text(encoding="utf-8")).get("mcp", {}).get("servers", {})
        rows = inventory("CC", cc, cc_argv) + inventory("OC", oc, oc_argv)
        print("client\tserver\ttransport\tlaunch\tfields", *rows, f"inventory: {len(rows)} server(s)", sep="\n")
        return 0
    drift = warn = 0
    for client, entries in (("CC", cc_entries(cc_path)), ("OC", oc_entries(oc_path))):
        d, w = report(client, entries, args.strict, tuple(args.only))
        drift, warn = drift + d, warn + w
    print(f"gate: {drift} drift(s), {warn} warning(s) across MCPs in both clients")
    return 1 if drift else 0


if __name__ == "__main__":
    sys.exit(main())

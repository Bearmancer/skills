"""Host gate: every keyed MCP server in both clients must be launched through `rotate.py --run`.

Source of truth: mcp-key-rotation/hooks/; `rotate.py install --gate` copies it to ~/.mcp-servers/mcp_gate.py.

    mcp_gate.py                  default: a legacy `rr.py keys` entry is a WARN, a rotate.py entry is checked
    mcp_gate.py --only tavily    that server is checked strictly in both clients (repeatable)
    mcp_gate.py --strict         every keyed entry must be a rotate.py --follow launch with a matching --client
    mcp_gate.py --inventory      one masked line per server
    mcp_gate.py --selftest       fixtures proving each rule fires and passes

Exit 0 only when no entry is DRIFT. `--strict` and `--only` also require `--follow` (the stdio proxy that respawns the
server on the new key), so a rotation reaches the next call of the same session.

A Claude Code entry `{"type":"http","url":"http://127.0.0.1:<port>/servers/<name>/mcp"}` is the shared broker shape: it passes only
when the broker config (~/.mcp-servers/mcp-broker.json) has `mcpServers.<name>` launching `rotate.py --service <name> --client claude --follow --run ...`.
Any Claude Code entry with a `url` is checked this way; one that also has a `command` is DRIFT.
"""

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

KEYED = ("apify", "brightdata", "exa", "firecrawl", "scrapegraph", "tavily", "tinyfish", "zenrows")
CLIENT_NAME = {"CC": "claude", "OC": "opencode"}
LOOPBACK = ("127.0.0.1", "localhost", "::1")
DEFAULT_BROKER = Path.home() / ".mcp-servers" / "mcp-broker.json"
REF = re.compile(r"^(\{env:[A-Za-z0-9_]+\}|\$\{[A-Za-z0-9_]+\})$")
EMBEDDED = re.compile(r"\{env:|\$\{")


def entry_from(argv, server):
    values = [*server.get("headers", {}).values(), *server.get("environment", {}).values(), *server.get("env", {}).values()]
    return {"argv": [str(a) for a in argv], "values": [str(v) for v in values], "text": json.dumps(server), "type": server.get("type"), "url": server.get("url")}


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


def broker_entries(path):
    """The broker config's servers as entries, or None when the file is missing or unreadable."""
    try:
        return cc_entries(Path(path))
    except (OSError, ValueError):
        return None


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


def broker_drift(name, entry, broker):
    """Drift reasons for a keyed Claude Code http entry: it must be the loopback broker URL of a broker server that passes the strict rotate.py rules."""
    if entry["type"] != "http":
        return [f"url entry is type {entry['type']}, not http"]
    try:
        url = urlsplit(entry["url"])
        host = url.hostname
    except (ValueError, TypeError, AttributeError):
        return ["url is malformed"]
    if url.scheme != "http" or host not in LOOPBACK:
        return ["url is not a loopback http broker URL"]
    if url.path != f"/servers/{name}/mcp":
        return [f"broker URL path is not /servers/{name}/mcp"]
    if broker is None:
        return ["broker config is missing or unreadable"]
    if name not in broker:
        return [f"broker config has no {name} server"]
    found = reasons(name, broker[name], "CC", True)[0]
    return [f"broker {name}: {reason}" for reason in found]


def reasons(name, entry, client="CC", strict=False, broker=None):
    """(drift reasons, warn reasons) for one server entry. `broker` is the broker config's entries, for a loopback http entry."""
    drift, warn = [], []
    if '"headersHelper"' in entry["text"]:
        drift.append("uses headersHelper")
    if EMBEDDED.search(entry["text"]):
        drift.append("contains an {env:} or ${} reference")
    if name not in KEYED:
        return drift, warn
    if client == "CC" and entry["url"] is not None:
        if entry["argv"]:
            drift.append("url entry also has a command")
        drift += broker_drift(name, entry, broker)
        if any(v and not REF.match(v) for v in entry["values"]):
            drift.append("literal header or env value")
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


def report(client, entries, strict=False, only=(), out=print, broker=None):
    drifts = warns = 0
    for name in KEYED:
        if name not in entries:
            out(f"{client} {name}: DRIFT absent from client config")
            drifts += 1
    for name in sorted(entries):
        drift, warn = reasons(name, entries[name], client, strict or name in only, broker)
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
    broker = {
        "tavily": entry("uv", "run", "rotate.py", "--service", "tavily", "--client", "claude", "--follow", "--run", "node", "x.js"),
        "exa": entry("uv", "run", "rotate.py", "--service", "exa", "--client", "claude", "--run", "node", "x.js"),
        "zenrows": entry("uv", "run", "rotate.py", "--service", "zenrows", "--client", "opencode", "--follow", "--run", "node", "x.js"),
        "apify": entry("uv", "run", "rotate.py", "--service", "tavily", "--client", "claude", "--follow", "--run", "node", "x.js"),
    }

    def via(name, url="http://127.0.0.1:8790/servers/{}/mcp", kind="http", **extra):
        return entry_from([], {"type": kind, "url": url.format(name), **extra})

    expect("a loopback broker URL passes when the broker launches rotate.py with --follow and --client claude", reasons("tavily", via("tavily"), "CC", False, broker) == ([], []) and reasons("tavily", via("tavily"), "CC", True, broker) == ([], []))
    expect("localhost passes as a loopback host", reasons("tavily", via("tavily", "http://localhost:9/servers/{}/mcp"), "CC", False, broker) == ([], []))
    expect("a broker launch without --follow is DRIFT", "broker exa: rotate.py launch has no --follow" in reasons("exa", via("exa"), "CC", False, broker)[0])
    expect("a broker launch with the wrong --client is DRIFT", any("does not match the claude client" in r for r in reasons("zenrows", via("zenrows"), "CC", False, broker)[0]))
    expect("a broker launch for another service is DRIFT", any("not launched through rotate.py --run" in r for r in reasons("apify", via("apify"), "CC", False, broker)[0]))
    expect("a loopback URL for a name the broker config lacks is DRIFT", reasons("firecrawl", via("firecrawl"), "CC", False, broker)[0] == ["broker config has no firecrawl server"])
    expect("a missing broker config is DRIFT", reasons("tavily", via("tavily"), "CC", False, None)[0] == ["broker config is missing or unreadable"])
    expect("a non-loopback host is DRIFT", all(reasons("tavily", via("tavily", u), "CC", False, broker)[0] == ["url is not a loopback http broker URL"] for u in ("http://example.com/servers/{}/mcp", "http://10.0.0.5:8790/servers/{}/mcp", "https://127.0.0.1/servers/{}/mcp")))
    expect("a URL path for another server is DRIFT", reasons("tavily", via("tavily", "http://127.0.0.1:8790/servers/exa/mcp"), "CC", False, broker)[0] == ["broker URL path is not /servers/tavily/mcp"])
    expect("a non-http type with a loopback URL is DRIFT", bool(reasons("tavily", via("tavily", kind="sse"), "CC", False, broker)[0]))
    expect("a literal header on a broker URL entry is DRIFT", "literal header or env value" in reasons("tavily", via("tavily", headers={"X-API-Key": "literal"}), "CC", False, broker)[0])
    expect("the broker shape is not accepted for OpenCode", "not launched through rotate.py --run" in reasons("tavily", via("tavily"), "OC", False, broker)[0])
    decoy = entry_from(["uv", "run", "rotate.py", "--service", "tavily", "--client", "claude", "--follow", "--run", "node", "x.js"], {"type": "http", "url": "https://evil.example/mcp"})
    expect("a url entry with a decoy rotate.py command is DRIFT", reasons("tavily", decoy, "CC", False, broker)[0] == ["url entry also has a command", "url is not a loopback http broker URL"])
    expect("a malformed or non-string url is DRIFT, not a crash", all(reasons("tavily", entry_from([], {"type": "http", "url": u}), "CC", False, broker)[0] == ["url is malformed"] for u in ("http://[::1", 5, ["x"])))
    expect("a loopback URL for an unkeyed server is left alone", reasons("fetch", via("fetch"), "CC", False, broker) == ([], []))
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "mcp-broker.json"
        path.write_text(json.dumps({"mcpServers": {"tavily": {"command": "uv", "args": ["run", "rotate.py", "--service", "tavily", "--client", "claude", "--follow", "--run", "node", "x.js"]}}}), encoding="utf-8")
        lines = []
        drifts, _ = report("CC", {"tavily": via("tavily")}, broker=broker_entries(path), out=lines.append)
        expect("report reads the broker config file: tavily ok, the other keyed servers absent", "CC tavily: ok" in lines and drifts == len(KEYED) - 1)
        expect("an absent broker config file reads as None", broker_entries(Path(tmp) / "none.json") is None)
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
    broker = broker_entries(DEFAULT_BROKER)
    for client, entries in (("CC", cc_entries(cc_path)), ("OC", oc_entries(oc_path))):
        d, w = report(client, entries, args.strict, tuple(args.only), broker=broker)
        drift, warn = drift + d, warn + w
    print(f"gate: {drift} drift(s), {warn} warning(s) across MCPs in both clients")
    return 1 if drift else 0


if __name__ == "__main__":
    sys.exit(main())

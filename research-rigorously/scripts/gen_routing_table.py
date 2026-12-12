import argparse
import sys
from pathlib import Path

from . import registry
from .rotation_client import SKILL

OUT = Path(registry.ROOT / "references" / "routing.md")
COST_ORDER = {"low": 0, "med": 1, "high": 2}
ROUTE_WORDS = {
    "mcp": "MCP tool the host carries",
    "cli": "vendor CLI",
    "post": "POST script",
    "http": "HTTP",
    "local": "a local tool",
}


def route_order_sentence():
    words = [ROUTE_WORDS[k] for k in registry.ROUTE_KINDS]
    return ", then ".join(words[:-1]) + f" or {words[-1]}"


def render(reg):
    surfs = registry.surfaces(reg)
    lines = [
        "# Routing table (generated)",
        "",
        "Generated from `registry/registry.yaml` by `rr gen-routing`.",
        "",
        f"Per surface the route order is: {route_order_sentence()}. A server's key pool rotates",
        'inside the server (SKILL.md, "Key rotation: single home"); a fallback inside a server is never a new surface.',
        "Only agent-answered surfaces carry MCP routes (ADR 0035). A `tools.x.y` route is live only where the",
        "host configures server `x`; `Wired` below means enabled in the registry, not host-reachable — check your tool catalog before trying an MCP route.",
        "",
        "## Rounds",
        "",
        "| Round | Paradigms |",
        "|---|---|",
    ]
    for i, group in enumerate(reg["round_order"], 1):
        parts = [p if registry.discovery_surfaces(reg, p) else f"{p} (fetch ladder only)" for p in group]
        lines.append(f"| R{i} | {', '.join(parts)} |")

    lines += [
        "",
        "## Pick by capability",
        "",
        "| Capability | Surfaces, cheapest first, last-resort servers last |",
        "|---|---|",
    ]
    by_cap = {}
    for s in surfs.values():
        if s.cost not in COST_ORDER:
            raise ValueError(f"{s.id}: unknown cost {s.cost!r}")
        for name in s.routes.get("mcp", []):
            if "." in name and name.split(".", 1)[0] not in reg["servers"]:
                raise ValueError(f"{s.id}: mcp route {name!r} names unknown server")
        by_cap.setdefault(s.capability, []).append(s)
    for cap in sorted(by_cap):
        ordered = sorted(
            by_cap[cap],
            key=lambda s: (registry.last_resort(reg, s), COST_ORDER[s.cost], s.id),
        )
        lines.append(f"| {cap} | " + ", ".join(f"`{s.id}` ({s.cost})" for s in ordered) + " |")

    lines += [
        "",
        "## Bot-block chain",
        "",
        "Walk in order per URL; the first step that returns the target content wins. Bot-blocked means 401, 403, 429, 503, a",
        "challenge page or an empty body. A credit or auth failure rotates that server's key first, then the walk moves on.",
        "Every step exhausted: the URL is blocked; never guess its content.",
        "Never script login POSTs to sites that count failed logins; a captcha is an owner step.",
        "",
    ]
    for i, sid in enumerate(reg["fetch_ladder"], 1):
        s = surfs[sid]
        route = "; ".join(f"{kind}: " + ", ".join(f"`{registry.mcp_tool(s.server, x) if kind == 'mcp' else x}`" for x in names) for kind, names in s.routes.items())
        lines.append(f"{i}. `{sid}` - {route}")

    lines += [
        "",
        "## Key policy",
        "",
        f"Keys, pool state, env vars, resets and vendor error signatures belong to the {SKILL} skill",
        f"(`uv run <{SKILL} dir>/rotate.py ...`, its `references/rotation.md`). Run every keyed CLI route through",
        f"its key loader: `uv run <{SKILL} dir>/rotate.py --service <pool> --client cli --run <cli ...>`, which starts the CLI",
        "with the active key, never printing it. `<pool>` is the Pool column below. A pool marked `(mcp, cli)` is spent by those",
        "routes only: that server's HTTP route uses no key.",
        "POST scripts read the active key themselves and send it only in the vendor auth header.",
        "Zenrows caps concurrent requests: serialize its calls. Parallel calls answer `AUTH006` 429 `Too many concurrent requests`, a cap, not a key fault, so no rotation.",
        "",
        "| Server | Pool | POST auth header | CLI auth | Wired |",
        "|---|---|---|---|---|",
    ]
    for name, srv in reg["servers"].items():
        if not srv.get("keyed"):
            lent = sorted({registry.lender(reg, s) for s in surfs.values() if s.server == name} - {None})
            pool = ", ".join(f"`{reg['servers'][n]['pool']}` (mcp, cli)" for n in lent) or "`-`"
            lines.append(f"| {name} | {pool} | - | {srv.get('auth') or '-'} | {'yes' if srv.get('wired') else 'no'} |")
            continue
        k = srv.get("key") or {}
        header = f"`{k['header']}: {k['prefix']}<key>`" if k.get("header") else "-"
        lines.append(f"| {name} | `{srv.get('pool') or '-'}` | {header} | {srv.get('auth') or '-'} | {'yes' if srv.get('wired') else 'no'} |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Regenerate references/routing.md from registry/registry.yaml.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 1 if routing.md is out of date instead of writing it",
    )
    args = parser.parse_args(argv)

    text = render(registry.load())
    if args.check:
        return 0 if OUT.exists() and OUT.read_bytes() == text.encode("utf-8") else 1
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

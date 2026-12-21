import argparse
import sys
from pathlib import Path

from . import registry

OUT = Path(registry.ROOT / "references" / "routing.md")
ROUTE_WORDS = {
	"mcp": "MCP tool the host carries",
	"cli": "a local CLI",
	"post": "the `rr exa` script",
	"http": "HTTP",
	"local": "a local tool",
}


def route_order_sentence(reg):
	used = {k for s in registry.surfaces(reg).values() for k in s.routes}
	words = [ROUTE_WORDS[k] for k in registry.ROUTE_KINDS if k in used]
	return ", then ".join(words[:-1]) + f" or {words[-1]}"


def render(reg):
	surfs = registry.surfaces(reg)
	lines = [
		"# Routing table (generated)",
		"",
		"Generated from `registry/registry.yaml` by `rr gen-routing`.",
		"",
		f"Per surface the route order is: {route_order_sentence(reg)}. A fallback inside a server is never a new surface.",
		f"Only agent-answered surfaces carry MCP routes (ADR 0035). For a server the `{registry.WEB_ROUTING}` skill routes, that",
		"skill names the tool for each job, the order among servers and the cost; a `tools.x.y` route is live only where the",
		"host configures server `x`: check your tool catalog before trying an MCP route.",
		"",
		"## Rounds",
		"",
		"| Round | Paradigms |",
		"|---|---|",
	]
	for i, group in enumerate(reg["round_order"], 1):
		parts = [p if registry.discovery_surfaces(reg, p) else f"{p} (page reads only)" for p in group]
		lines.append(f"| R{i} | {', '.join(parts)} |")
	lines += ["", "## Pick by capability", "", "| Capability | Surfaces |", "|---|---|"]
	by_cap = {}
	for s in surfs.values():
		by_cap.setdefault(s.capability, []).append(s)
	for cap in sorted(by_cap):
		lines.append(f"| {cap} | " + ", ".join(f"`{s.id}`" for s in sorted(by_cap[cap], key=lambda s: s.id)) + " |")
	free = registry.free_read_surfaces(reg)
	asked = sorted(registry.asked_read_surfaces(reg), key=lambda s: s.server)
	lines += [
		"",
		"## Page reads",
		"",
		"A URL is read once per run, in this order; the first route that returns the page wins, and a refusal page",
		"(a robot check, a paywall or a soft 404) is a failure. Every route failed: the URL is blocked; never guess its",
		"content. Never script login POSTs to sites that count failed logins; a captcha is an owner step.",
		"",
	]
	for i, s in enumerate(free, 1):
		lines.append(f"{i}. `{s.id}` - " + "; ".join(f"{kind}: " + ", ".join(f"`{x}`" for x in names) for kind, names in s.routes.items()))
	lines.append(f"{len(free) + 1}. A page the searcher already saved, when it is no refusal page.")
	lines.append(f"{len(free) + 2}. One ask naming " + ", ".join(f"`{s.server}`" for s in asked) + f": the agent walks the `{registry.WEB_ROUTING}` read rungs, then its render rungs, in that skill's order and under its wall rule.")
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

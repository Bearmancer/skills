from collections import namedtuple
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
REGISTRY_PATH = ROOT / "registry" / "registry.yaml"
ROUTE_KINDS = ("mcp", "cli", "post", "http", "local")
LADDERS = ("discovery", "fetch")
ERROR_CLASSES = ("blocked", "rate_limit")
UNAVAILABLE = "unavailable"
UNAVAILABLE_MARKERS = ("not available in session", "connection closed", "transport closed", "socket hang up", "econnreset", "econnrefused", "timed out")


class RegistryError(ValueError):
	pass


Surface = namedtuple("Surface", "id server capability paradigm ladder routes wired domains read")
# The skill that names a routed server's tools, their order and their cost (registry `routing:`).
WEB_ROUTING = "web-mcp-routing"


def load(path=REGISTRY_PATH):
	data = yaml.safe_load(path.read_text(encoding="utf-8"))
	validate(data)
	return data


def surfaces(reg):
	out = {}
	for sname, server in reg["servers"].items():
		for cname, cap in server["capabilities"].items():
			sid = f"{sname}.{cname}"
			out[sid] = Surface(
				id=sid,
				server=sname,
				capability=cname,
				paradigm=cap["paradigm"],
				ladder=cap["ladder"],
				routes=cap["routes"],
				wired=bool(server.get("wired", False)),
				domains=tuple(cap.get("include_domains", ())),
				read=bool(cap.get("read", False)),
			)
	return out


def discovery_surfaces(reg, paradigm, wired_only=True):
	return [s for s in surfaces(reg).values() if s.ladder == "discovery" and s.paradigm == paradigm and (s.wired or not wired_only)]


def free_read_surfaces(reg):
	"""Page-read surfaces the driver runs itself over HTTP, in registry order: tried before any agent tool."""
	return [s for s in surfaces(reg).values() if s.read and s.wired and set(s.routes) == {"http"}]


def asked_read_surfaces(reg):
	"""Page-read surfaces the agent reads with a server's MCP tools, one per server; the order is web-mcp-routing's."""
	return [s for s in surfaces(reg).values() if s.read and s.wired and "mcp" in s.routes]


def search_surfaces(reg, paradigms):
	"""Search surfaces by paradigm, each paradigm's listed by id: the order among servers is web-mcp-routing's."""
	return [s for p in paradigms for s in sorted(discovery_surfaces(reg, p), key=lambda s: s.id)]


# What a search ask says about order: the list is by name, and web-mcp-routing orders the servers it routes.
ORDER_NOTE = f"listed alphabetically, which is not the order to try them: for the servers {WEB_ROUTING} routes, take the servers and each one's tool in that skill's order; a built-in web tool is no surface here"


def provider_match(surf, providers):
	if not providers:
		return True
	wanted = {str(p).strip().lower() for p in providers if str(p).strip()}
	return surf.server.lower() in wanted or surf.id.lower() in wanted or surf.id.split(".", 1)[0].lower() in wanted


def filtered_search_surfaces(reg, paradigms, providers=None):
	return [s for s in search_surfaces(reg, paradigms) if provider_match(s, providers)]


def domain_note(surf):
	return f", include_domains {','.join(surf.domains)}" if surf.domains else ""


def routed(reg, surf):
	"""Whether `web-mcp-routing` names this surface's server's tools, their order and their cost."""
	return reg["servers"][surf.server].get("routing") == WEB_ROUTING


def surface_line(reg, surf, paradigm=True):
	"""One line for a surface: its id, paradigm and routes. The one renderer of a search ask's surface lines."""
	parts = []
	for kind, names in surf.routes.items():
		if kind == "mcp" and routed(reg, surf):
			parts.append(f"mcp: the {surf.server} tool for {surf.capability} ({WEB_ROUTING})")
		else:
			parts.append(f"{kind}: " + ", ".join(mcp_tool(surf.server, name) if kind == "mcp" else name for name in names))
	note = ", ".join(x for x in (surf.paradigm if paradigm else "", domain_note(surf).lstrip(", ")) if x)
	return f"- {surf.id}" + (f" ({note})" if note else "") + " " + "; ".join(parts)


def round_paradigms(reg, round_no):
	order = reg["round_order"]
	if not 1 <= round_no <= len(order):
		raise RegistryError(f"round {round_no} outside 1..{len(order)}")
	return list(order[round_no - 1])


def _tool_part(name):
	return f'["{name}"]' if "-" in name else f".{name}"


def mcp_tool(server, name):
	"""The tool path an agent calls. A bare name belongs to `server`; a dotted
	`server.tool` names another configured server (e.g. `exa.web_search_exa`)."""
	if "." in name:
		server, name = name.split(".", 1)
	return "tools" + _tool_part(server) + _tool_part(name)


def validate(reg):
	problems = []
	paradigms = set(reg.get("paradigms", []))
	if reg.get("schema") != 1:
		problems.append("schema must be 1")
	for i, group in enumerate(reg.get("round_order", []), 1):
		for p in group:
			if p not in paradigms:
				problems.append(f"round_order[{i}] unknown paradigm {p}")
	if len(reg.get("round_order", [])) != reg.get("max_rounds"):
		problems.append("round_order length must equal max_rounds")
	sids = set()
	for sname, server in reg.get("servers", {}).items():
		for cname, cap in server.get("capabilities", {}).items():
			sid = f"{sname}.{cname}"
			sids.add(sid)
			if cap.get("paradigm") not in paradigms:
				problems.append(f"{sid}: unknown paradigm {cap.get('paradigm')}")
			if cap.get("read") and cap.get("ladder") != "fetch":
				problems.append(f"{sid}: a page read must be on the fetch ladder")
			if cap.get("ladder") not in LADDERS:
				problems.append(f"{sid}: ladder must be one of {LADDERS}")
			routes = cap.get("routes") or {}
			if not routes:
				problems.append(f"{sid}: no routes")
			for kind in routes:
				if kind not in ROUTE_KINDS:
					problems.append(f"{sid}: unknown route kind {kind}")
			ordered = [k for k in routes if k in ROUTE_KINDS]
			if ordered != sorted(ordered, key=ROUTE_KINDS.index):
				problems.append(f"{sid}: route order must be {' then '.join(ROUTE_KINDS)}, got {ordered}")
	asked = [s.server for s in asked_read_surfaces(reg)] if not problems else []
	if len(asked) != len(set(asked)):
		problems.append(f"page reads: one fetch surface per server, got {sorted(asked)}")
	for sname, server in reg.get("servers", {}).items():
		for cname, cap in server.get("capabilities", {}).items():
			kinds = set(cap.get("routes") or {})
			# The driver reads a free route over HTTP; any other page read is the agent's, on a routed server.
			if cap.get("read") and kinds != {"http"} and not (kinds == {"mcp"} and server.get("routing")):
				problems.append(f"{sname}.{cname}: a page read is HTTP only, or MCP only on a server {WEB_ROUTING} routes")
	for sname, server in reg.get("servers", {}).items():
		routing = server.get("routing")
		if routing not in (None, WEB_ROUTING):
			problems.append(f"{sname}: routing must be {WEB_ROUTING}, got {routing}")
		for cname, cap in server.get("capabilities", {}).items():
			mcp = (cap.get("routes") or {}).get("mcp")
			if mcp is not None and bool(routing) == bool(mcp):
				problems.append(f"{sname}.{cname}: " + (f"lists MCP tools, which {WEB_ROUTING} names" if routing else "an MCP route names no tool"))
	for i, rnd in enumerate(reg.get("round_order", []), 1):
		if not any(cap["paradigm"] in rnd and cap["ladder"] == "discovery" and server.get("wired") for server in reg["servers"].values() for cap in server["capabilities"].values()):
			problems.append(f"round {i} {rnd} has no wired discovery surface")
	if problems:
		raise RegistryError("; ".join(problems))


def checking_roles():
	"""Checking role names, read from the `Checking roles:` line in roles.md."""
	from . import agents

	return agents.checking_roles()

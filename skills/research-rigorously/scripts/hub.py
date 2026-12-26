"""The Hub of the `web-mcp-routing` skill: where it listens, and what its lines mean to a run.

The words of a Hub line are a contract with the Hub. A line stands after the service's own text: among the
lines of a failed reply, and in a good one as a last block of its own.
"""

import json
import re
import urllib.request

ADDRESS = "http://127.0.0.1:8787"
MARK = "[Hub] "


class NoRedirect(urllib.request.HTTPRedirectHandler):
	def redirect_request(self, *args, **kw):
		return None


# The Hub is on this PC: no proxy stands between it and a caller.
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)

# The call may be made once more: a read costs a little again and changes nothing.
RETRY = re.compile(
	r"\S+ key .+ is (?:exhausted|nearly empty); (?:now on .+|no other key has more)\. "
	r"This call may already have run: repeat it only if that is safe\."
	r"|\S+ key .+ is in doubt: (?:a limit is reached although credit shows|no credit shows and a balance read is hidden)\. "
	r"(?:Now on .+|No other key has more)\. Retry once if that is safe\."
)
# The service cannot be called again in this run.
STOPPED = re.compile(r"no usable \S+ key: .+\.|\S+ is stopped: cannot read .+\.")


def answers(address):
	"""Whether a Hub answers at `address`."""
	try:
		with OPENER.open(f"{address}/check", timeout=10) as reply:
			return json.loads(reply.read())["name"] == "web-data-hub"
	except (OSError, ValueError, KeyError, TypeError):
		return False


def split(failed, blocks):
	"""(the service's own text, the Hub's lines) of a tool reply."""
	if failed:
		lines = "\n".join(blocks).split("\n")
		return "\n".join(x for x in lines if not x.startswith(MARK)), [x for x in lines if x.startswith(MARK)]
	if len(blocks) > 1 and blocks[-1].startswith(MARK):
		return "\n".join(blocks[:-1]), blocks[-1].split("\n")
	return "\n".join(blocks), []


def says(pattern, lines):
	"""Whether one of the Hub's `lines` is one that `pattern` words."""
	return any(pattern.fullmatch(line.removeprefix(MARK)) for line in lines)

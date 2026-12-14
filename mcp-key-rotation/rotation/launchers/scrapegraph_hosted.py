"""Launch the hosted ScrapeGraph v2 MCP server through `mcp-remote` (stdlib only).

    rotate.py --service scrapegraph --client <claude|opencode> --follow --run uv run --no-project <skill>/rotation/launchers/scrapegraph_hosted.py

The client config must not hold `${}` or `{env:}` references (the host gate bans them, and Claude Code expands `${VAR}` in args itself),
so the header placeholder is built here. `mcp-remote` expands it from the environment variable `SGAI_API_KEY`, which `rotate.py` sets
from the active key: the key never appears in argv, a config or a log. stdio passes straight through and the exit code is propagated.
"""

import shutil
import subprocess
import sys

URL = "https://sgai-mcp-main.onrender.com/mcp"
PACKAGE = "mcp-remote@0.17.2"
PLACEHOLDER = "X-API-Key:$" + "{SGAI_API_KEY}"


def build_argv(npx):
    return [npx, "-y", PACKAGE, URL, "--transport", "http-only", "--header", PLACEHOLDER]


def main(run=subprocess.run, which=shutil.which):
    npx = which("npx")
    if not npx:
        print("npx not found on PATH", file=sys.stderr)
        return 127
    return run(build_argv(npx), check=False).returncode


if __name__ == "__main__":
    sys.exit(main())

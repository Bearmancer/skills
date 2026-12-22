"""Check a Windows service that Servy manages: uv run verify_service.py <service-name> <port> [address=127.0.0.1]

OK, with exit 0, takes a running service and a listener on the port. Give the address when the app is bound to one,
since loopback is refused then. Also prints the enabled inbound firewall rules that name the port.
"""

import re
import socket
import subprocess
import sys

RULES = r"""
Get-NetFirewallPortFilter | Where-Object LocalPort -contains '%s' | Get-NetFirewallRule |
    Where-Object { $_.Enabled -eq 'True' -and $_.Direction -eq 'Inbound' } |
    ForEach-Object { '{0}: {1} from {2}' -f $_.Action, $_.DisplayName, (($_ | Get-NetFirewallAddressFilter).RemoteAddress -join ', ') }
"""


def run(*args):
	try:
		p = subprocess.run(args, check=False, capture_output=True, text=True, errors="replace")
	except FileNotFoundError:
		return 1, f"{args[0]} is not on PATH"
	return p.returncode, (p.stdout + p.stderr).strip()


def main():
	if len(sys.argv) not in (3, 4):
		print(__doc__.splitlines()[0], file=sys.stderr)
		return 2
	name, port, address = sys.argv[1], int(sys.argv[2]), (sys.argv[3:] or ["127.0.0.1"])[0]
	# The status verb exits 0 for a stopped or missing service too: only its text tells.
	_, status = run("servy-cli", "status", f"--name={name}")
	running = bool(re.search(r":\s*Running\b", status))
	print(status or "servy-cli printed nothing")
	try:
		socket.create_connection((address, port), timeout=3).close()
		listening = True
	except OSError:
		listening = False
	print(f"{address}:{port}: {'open' if listening else 'closed'}")
	print(run("powershell", "-NoProfile", "-Command", RULES % port)[1] or f"no enabled inbound firewall rule names port {port}")
	print("OK" if running and listening else "FAIL")
	return 0 if running and listening else 1


if __name__ == "__main__":
	sys.exit(main())

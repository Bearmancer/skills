"""Add every .torrent in a folder to a qBittorrent whose WebUI answers only on its own box, over SSH.

usage: uv run qbt_remote_add.py <ssh-alias> <folder> [webui-port=8080]

The alias comes from ~/.ssh/config. The WebUI is reached through an SSH tunnel, so nothing is copied to the box and
nothing runs there; its qBittorrent must let localhost in without a login. Torrents it already has are skipped.
Host keys are strict: an unknown or changed key is refused. Needs: uv pip install requests paramiko
"""

import os
import socketserver
import sys
import threading
from pathlib import Path

sys.dont_write_bytecode = True
import paramiko
from arr_scripts import add_qbt_torrents


def connect(alias):
	"""An SSH connection to `alias`, by the hostname, user, port and key that ~/.ssh/config gives it."""
	ssh = Path.home() / ".ssh"
	config = paramiko.SSHConfig()
	if (ssh / "config").is_file():
		config = paramiko.SSHConfig.from_text((ssh / "config").read_text(encoding="utf-8", errors="replace"))
	entry = config.lookup(alias)
	for option in ("proxycommand", "proxyjump"):
		if entry.get(option, "none") != "none":
			raise RuntimeError(f"{alias} is reached through {option} {entry[option]!r}, which this script does not do; give it a direct Hostname")
	host, port = entry["hostname"], int(entry.get("port", 22))
	client = paramiko.SSHClient()
	client.set_missing_host_key_policy(paramiko.RejectPolicy())
	if (ssh / "known_hosts").is_file():
		client.load_host_keys(str(ssh / "known_hosts"))
	named = [Path(os.path.expandvars(os.path.expanduser(p))) for p in entry.get("identityfile", ())]
	keys = [p for p in dict.fromkeys(named + sorted(ssh.glob("id_*"))) if p.is_file() and p.suffix != ".pub"]
	user = entry.get("user") or os.environ.get("USERNAME") or os.environ.get("USER")
	failures = []
	for path in keys:
		try:
			key = paramiko.PKey.from_path(path)
		except Exception as error:  # paramiko raises a dozen kinds here, and the next key may do
			failures.append(f"{path}: {error or 'has a passphrase, which nobody can type here'}")
			continue
		try:
			client.connect(host, port=port, username=user, pkey=key, look_for_keys=False, allow_agent=False, timeout=20, banner_timeout=20, auth_timeout=20)
			return client
		except paramiko.BadHostKeyException as error:
			raise RuntimeError(f"the host key of {alias} has CHANGED: {error}. Find out why before anyone trusts the new one") from None
		except paramiko.AuthenticationException:
			failures.append(f"{path}: refused for user {user}")
		except paramiko.SSHException as error:
			hint = f". A person checks its fingerprint and trusts it in a real terminal: paramiko-run {alias} --trust" if "known_hosts" in str(error) else ""
			raise RuntimeError(f"{alias}: {error}{hint}") from None
		except OSError as error:
			raise RuntimeError(f"{host}:{port}: {error}") from None
	raise RuntimeError("\n  ".join([f"no key works for {alias}", *(failures or ["none in ~/.ssh"])]))


def pump(source, target):
	"""Copy until `source` ends, then tell `target` that no more comes."""
	try:
		while data := source.recv(65536):
			target.sendall(data)
	except OSError:
		pass
	try:
		target.shutdown(1)
	except (OSError, EOFError):
		pass


def tunnel(client, port):
	"""A server on a free local port that passes each connection on to `localhost:<port>` of the SSH box."""

	class Handler(socketserver.BaseRequestHandler):
		def handle(self):
			try:
				channel = client.get_transport().open_channel("direct-tcpip", ("127.0.0.1", port), self.client_address, timeout=20)
			except paramiko.SSHException as error:
				print(f"the SSH box did not open {port}: {error}", file=sys.stderr)
				return
			with channel:
				up = threading.Thread(target=pump, args=(self.request, channel), daemon=True)
				up.start()
				pump(channel, self.request)
				up.join(5)

	server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
	server.daemon_threads = True
	threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
	return server


def main(argv):
	if any(arg in ("-h", "--help") for arg in argv) or len(argv) not in (2, 3):
		print(__doc__, file=sys.stdout if argv and argv[0] in ("-h", "--help") else sys.stderr)
		return 0 if argv and argv[0] in ("-h", "--help") else 2
	alias, folder, port = argv[0], Path(os.path.expandvars(os.path.expanduser(argv[1]))), int((argv[2:] or [8080])[0])
	files = sorted(folder.glob("*.torrent"))
	if not files:
		print(f"no .torrent files in {folder}", file=sys.stderr)
		return 1
	try:
		with connect(alias) as client, tunnel(client, port) as server:
			# qBittorrent refuses a Host header whose port is not its own.
			added, skipped, count = add_qbt_torrents(files, base=f"http://127.0.0.1:{server.server_address[1]}", headers={"Host": f"localhost:{port}"})
			server.shutdown()
	except (RuntimeError, ValueError) as error:
		print(f"qbt_remote_add: {error}", file=sys.stderr)
		return 1
	print(f"added {added}, skipped {skipped} it already had; qBittorrent on {alias} now holds {count}")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))

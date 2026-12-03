import socket
import subprocess
import sys


def run(args):
    p = subprocess.run(args, capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr).strip()


def main():
    if len(sys.argv) != 3:
        print("usage: verify_service.py <service-name> <port>")
        return 2
    name, port = sys.argv[1], int(sys.argv[2])
    code, status = run(["servy-cli", "status", name])
    print(f"servy-cli status {name}: exit {code}")
    print(status or "(no output)")
    s = socket.socket()
    s.settimeout(3)
    conn = s.connect_ex(("127.0.0.1", port))
    s.close()
    print(f"listen 127.0.0.1:{port}: {'open' if conn == 0 else 'closed'}")
    fcode, rules = run(["netsh", "advfirewall", "firewall", "show", "rule", "name=all"])
    hits = [ln.strip() for ln in rules.splitlines() if str(port) in ln]
    print(f"firewall rules mentioning {port}: {len(hits)}")
    for h in hits[:10]:
        print(h)
    ok = code == 0 and conn == 0
    print("OK" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""The offline checks of the live acceptance harness (`e2e/run_live_e2e.py --selftest`), registered into the same bar.

They run the harness logic against in-memory fakes: no network, no real state, no client launched, no key printed.
"""

import importlib.util

from rotation.selfcheck import SKILL, check

_spec = importlib.util.spec_from_file_location("run_live_e2e", SKILL / "rotation" / "e2e" / "run_live_e2e.py")
live = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(live)


def _register(name, fn):
    check(f"live.{name.replace('_', '-')}", "03b")(fn)


for _name, _fn in live.SELFTESTS:
    _register(_name, _fn)


# ---------------------------------------------------------------- launcher, OpenCode safety, leak-scan prefixes

import json  # noqa: E402
import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402

from rotation import core  # noqa: E402


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@check("live.scrapegraph-launcher-argv-is-a-placeholder", "03b")
def _():
    launcher = _load(SKILL / "rotation" / "launchers" / "scrapegraph_hosted.py", "scrapegraph_hosted")
    secret = "sg-SELFCHECK-0123456789abcdef"
    seen = []

    class Done:
        returncode = 7

    def fake_run(argv, check):
        seen.append((argv, check))
        return Done()

    from rotation.selfcheck import env

    with env(SGAI_API_KEY=secret):
        code = launcher.main(run=fake_run, which=lambda name: "C:/node/npx.cmd")
    argv = seen[0][0]
    assert code == 7, "the exit code propagates"
    assert argv[0] == "C:/node/npx.cmd" and argv[1:4] == ["-y", "mcp-remote@0.17.2", "https://sgai-mcp-main.onrender.com/mcp"]
    assert "X-API-Key:$" + "{SGAI_API_KEY}" in argv and secret not in " ".join(argv), "the literal placeholder, never a value"
    assert launcher.main(run=fake_run, which=lambda name: None) == 127


@check("live.opencode-project-denies-everything-but-the-tool", "03b")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        _host, fixture = live._fixture(tmp)
        (Path(tmp) / "prof.json").write_text("{}", encoding="utf-8")
        fixture.run_opencode("firecrawl", "call `firecrawl_t`", Path(tmp) / "prof.json", Path(tmp) / "hook", Path(tmp) / "o.out")
        cfg = json.loads((Path(tmp) / "oc-firecrawl" / "opencode.json").read_text(encoding="utf-8"))
        for tool in ("bash", "shell", "edit", "read", "write", "webfetch", "websearch", "task", "execute", "codemode"):
            assert cfg["permission"].get(tool) == "deny", tool
        servers = cfg["mcp"]["servers"]
        assert servers["apify"].get("disabled") is True and not servers["firecrawl"].get("disabled")


@check("live.leak-scan-catches-key-prefixes", "03b")
def _():
    key = "zzsecret-" + "0123456789abcdef0123"
    with tempfile.TemporaryDirectory() as tmp:
        secrets_dir = Path(tmp) / "secrets"
        secrets_dir.mkdir()
        (secrets_dir / "Zzrot.env").write_text(f"A_ZZROT_API_KEY={key}\n", encoding="utf-8")
        profile = Path(tmp) / "profile.json"
        profile.write_text(
            json.dumps({"pools": {"zzrot": {"env": "ZZROT_API_KEY", "pattern": r"^(?P<acct>[A-Z0-9]+)_ZZROT_API_KEY$", "secrets_dir": str(secrets_dir), "state_root": str(Path(tmp) / "state"), "store": {"kind": "file", "path": str(Path(tmp) / "active.json")}, "errors": {"out_of_credit": ["402"]}}}}),
            encoding="utf-8",
        )
        files = {}
        for name, text in (("full", f"x {key} y"), ("prefix", f"the key starts {key[:12]}"), ("short", f"just {key[:11]}"), ("clean", "nothing here")):
            files[name] = Path(tmp) / f"{name}.txt"
            files[name].write_text(text, encoding="utf-8")
        from rotation.selfcheck import env

        with env(ROTATE_PROFILE=str(profile)):
            core._CACHE.clear()
            result = dict((Path(f).stem, hit) for f, hit in core.leak_scan([str(p) for p in files.values()], str(secrets_dir)))
            core._CACHE.clear()
        assert result == {"full": True, "prefix": True, "short": False, "clean": False}, result

# Python

CPython, pytest, asyncio, Django, FastAPI: how to attach, how to query state, the gotchas, and the silent failures.

## Environment

```powershell
uv run probe.py   # a scratch file: import sys; print(sys.executable, sys.version)
Get-ChildItem pyproject.toml, uv.lock, requirements*.txt, .python-version -ErrorAction SilentlyContinue
uv pip list | rg -i '^(ipdb|pudb|debugpy|memray)\s'
uv tool list | rg -i '^py-spy\s'
```

Wrapper gotchas: flags between `uv run` and the script go to uv, not Python, so set interpreter options by environment (`PYTHONDEVMODE=1`, `PYTHONWARNINGS=error`); `./manage.py` resolves through its shebang, so check it points at the project environment; pytest loads `conftest.py` at collection, so problems there need collection-time debugging.

## Four ways to attach

| Method                    | When                                                 | How                                                                            |
| ------------------------- | ---------------------------------------------------- | ------------------------------------------------------------------------------ |
| `breakpoint()` in source  | You can edit and restart; the most reliable          | Add the line (tagged and recorded); run normally                               |
| pdb from the first line   | No source edit; stops at entry                       | `uv run dbg.py script.py args`, `dbg.py` holding `import pdb; pdb.main()`      |
| Post-mortem               | The exception already happened                       | `import pdb; pdb.pm()` after it propagates, or `pytest --pdb`                  |
| debugpy                   | IDE, remote host, container, or scripted DAP control | `uv run debugpy --listen 127.0.0.1:5678 --wait-for-client script.py`           |

For post-mortem on an exception you catch yourself (a test harness, a worker loop), call `pdb.post_mortem(exc.__traceback__)` inside the `except` block; `uv run dbg.py -c continue script.py` runs a script and drops into post-mortem on any uncaught exception. Remove either before cleanup.

debugpy speaks the Debug Adapter Protocol, a structured boundary an agent can drive without screen-scraping a REPL; prefer it for automation ([dap.md](../tools/dap.md)). `ipdb` (completion, highlighting) and `pudb` (full-screen) beat plain pdb when installed. `PYTHONBREAKPOINT=ipdb.set_trace` swaps the debugger behind `breakpoint()`; `PYTHONBREAKPOINT=0` disables every call. Record any such env var and unset it at cleanup.

At the `(Pdb)` prompt: `l`/`ll` list, `s` step in, `n` next, `r` return, `c` continue, `w` where, `u`/`d` move frames, `a` args, `p`/`pp` print, `!stmt` execute, `b file:line` breakpoint, `cl N` clear. `interact` opens a full REPL with the frame's locals, faster than twenty `p` commands.

## pytest

```powershell
uv run pytest --pdb -x -s path/test_file.py::test_name   # debugger on first failure, output visible
uv run pytest --trace path/test_file.py::test_name       # stop at the start of the test
```

pytest captures stdout and stderr by default, so a `breakpoint()` inside a test appears to hang: always pass `-s` when debugging interactively. For order dependence, `pytest-randomly` and its printed seed reproduce an ordering; `-p no:randomly` turns it off.

## asyncio

- Put `breakpoint()` above an `await`, not inside the awaited coroutine, when possible.
- `PYTHONASYNCIODEBUG=1` (or `PYTHONDEVMODE=1`) reports never-awaited coroutines, slow callbacks and unhandled task exceptions. Turn it on for any timing or async bug.
- `asyncio.gather(a, b)` raises the first exception and cancels the rest; `return_exceptions=True` returns all of them.
- A task created with `asyncio.create_task` and never stored or awaited can be garbage-collected, and its exception is lost. Keep references, and set `loop.set_exception_handler(...)` to make losses loud.

## Hangs and slowness

Do not attach pdb to a hang or a perf problem; it changes timing. Sample instead:

```powershell
py-spy dump --pid <pid>                     # every thread's stack right now: usually finds the hung call
py-spy top --pid <pid>                      # live view
py-spy record -o profile.svg --pid <pid>    # flame graph
uv run memray run script.py                 # allocations (Linux and macOS only); then:
uv run memray flamegraph <output.bin>
```

## Silent failures

| Pattern                                                  | Why it is silent                                           |
| -------------------------------------------------------- | ---------------------------------------------------------- |
| `except Exception: pass`, bare `except: pass`            | Discards everything, `KeyboardInterrupt` included for bare |
| `logging.exception(...)` on a logger with no handlers    | "Logs" to nowhere                                          |
| `asyncio.create_task(coro)` without keeping the task     | Collected before completion; exception swallowed           |
| `d.get("key")` on a missing key                          | Returns `None`; the caller rarely checks                   |
| `subprocess.run(..., check=False)` with the code ignored | Non-zero exit treated as success                           |
| Django `transaction.atomic()` inside a broad `except`    | Rolls back silently                                        |
| `contextlib.suppress(Exception)`                         | An explicit silencer, often wider than meant               |
| `queue.get(block=False)` with `except queue.Empty: pass` | Polling that drops work                                    |

## Cleanup

```powershell
git diff | rg 'breakpoint\(\)|import (i|pu)?pdb|set_trace|\[DEBUG-'   # revert every hit
Remove-Item Env:PYTHONBREAKPOINT, Env:PYTHONASYNCIODEBUG -ErrorAction SilentlyContinue
```

Stop any debugpy listener you started (find it by its port: `Get-NetTCPConnection -LocalPort 5678 -State Listen`; `lsof -iTCP:5678 -sTCP:LISTEN` on Unix) and confirm the port is free.

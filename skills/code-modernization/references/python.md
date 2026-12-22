# Python playbook

CPython 3.13 only, managed by uv. A newer interpreter may be installed; leave it unused. If the user asks for the system Python, run it with `uv run` all the same and tell them that the two conflict.

## Features by version

Find the version the code runs on: `requires-python`, a `.python-version` in its folder or above, the version its workflows install, else 3.13. Then read these pages in order, and stop after the page of that version. Nothing on a later page exists for this code.

1. [3.11](python/3.11.md)
2. [3.12](python/3.12.md)
3. [3.13](python/3.13.md)
4. [3.14](python/3.14.md)
5. [3.15](python/3.15.md)

To move code up to a newer version, read the pages between the two for **Breaks** and **New warnings**. Typing features are on no page, because this playbook leaves types out.

## Leave out

- Docstrings, banners, type annotations, `typing`, `__future__`, `@dataclass`, `TypedDict`, `Protocol`, type parameters, and type checker config.
- `main()` and its `if __name__` guard in a one-shot script (keep the guard where it starts processes), an argument parser for one argument (`sys.argv`), `try`/`except` that only re-raises or prints, a default that nobody overrides.
- `os.path`, `os.listdir`, `os.walk`, `os.mkdir`, `os.makedirs`, `os.remove`, `os.unlink`, the `shutil` file operations and bare `open()`. Use `Path`; a guard on the host rejects the others.

Below 3.14, `Path` has no `copy` or `move`. Copy with `dst.write_bytes(src.read_bytes())`, move with `src.replace(dst)` on one drive, and delete a tree from the bottom with `p.walk(top_down=False)` (on 3.11, `sorted(p.rglob("*"), reverse=True)`), `unlink()` and `rmdir()`.

## Run and install

| Task                     | Command                                                                                                |
| ------------------------ | ------------------------------------------------------------------------------------------------------ |
| Run a script             | `uv run <file.py> <args>`                                                                              |
| Install a library        | `uv pip install <package>`                                                                             |
| Install a command        | `uv tool install <package>`, then call it by its bare name; never for your own script                  |
| Install a project's list | `uv pip install --upgrade -r requirements.txt`                                                         |
| Run the tests            | `uv run tests/test_x.py` for a file that ends in `unittest.main()`; `uv run pytest` for a pytest suite |

These forms are the only ones. Out: any flag on `uv run`, such as `--with` or `--python`; `uvx` and `uv tool run`; `uv add`, `sync`, `lock`, `init` and `venv`; `python`, `py`, `-m`, `-c`, `pip` and `pipx`; PEP 723 `# /// script` headers; `.venv`, `uv.lock` and `pyproject.toml`. Dependencies go in `requirements.txt`, ruff settings in `ruff.toml`, pytest settings in `pytest.ini`.

Why: one interpreter and one set of packages, with no copy for each script or project. The host guard `python-rules.js`, which is not part of this skill, enforces the same list, so change both together.

In GitHub Actions: `astral-sh/setup-uv` with `enable-cache: false`, then

```bash
uv python install 3.13
echo "UV_PYTHON=$(uv python find --managed-python 3.13)" >> "$GITHUB_ENV"
echo "UV_BREAK_SYSTEM_PACKAGES=true" >> "$GITHUB_ENV"
```

The full path matters: with a bare `3.13`, `uv pip install` asks for a virtual environment.

When uv finds no interpreter or the wrong one, a package does not import, an install says `externally managed`, the cache is large, or an upgrade ran, read [python-host.md](python-host.md).

## Easy to miss

These work on every version above, and older habits skip them:

| Need                   | Form                                                                                              |
| ---------------------- | ------------------------------------------------------------------------------------------------- |
| Rename beside          | `p.rename(p.with_stem(f"{p.stem}_x"))`                                                            |
| Pairs, parallel loops  | `itertools.pairwise(xs)`, `zip(xs, ys, strict=True)`                                              |
| Search by key          | `bisect.bisect(xs, v, key=f)`                                                                     |
| Order by dependency    | `graphlib.TopologicalSorter(deps).static_order()`                                                 |
| Plain record           | `collections.namedtuple`, or a dict when it changes                                               |
| Ignore a failure       | `with contextlib.suppress(E):`                                                                    |
| Blocking call in async | `await asyncio.to_thread(f, *a)`                                                                  |
| Time zones             | `zoneinfo.ZoneInfo("Region/City")`; on Windows it needs `uv pip install tzdata`                   |
| Zstandard, below 3.14  | `uv pip install zstandard`                                                                        |
| Count the set bits     | `n.bit_count()`                                                                                   |
| One plain GET          | `with urlopen(url, timeout=30) as r: r.read()`; keep the client the project has for anything more |

Traps:

- **Encoding:** below 3.15, pass `encoding="utf-8"` to every `read_text`, `write_text` and `p.open`. Without it, Windows uses the legacy code page.
- **Lines:** `text.splitlines()` also breaks at form feeds and other separators. Where only newlines count, or the file is large, loop over `p.open(encoding="utf-8")` in a `with`.
- **`x or y`** replaces `x if x is not None else y` only when `0`, `""` and an empty list may be replaced too.
- **Network calls** wait for ever unless you pass a `timeout`.

## Speed

Measure before you change code for speed: `timeit` for a line, `cProfile` for a script. These are worth writing from the start:

| Work                               | Fast form                                                                                                                      |
| ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| Many `in` tests                    | a set or a dict, built once before the loop                                                                                    |
| Take from the front                | `collections.deque`                                                                                                            |
| Keep a list sorted, or search it   | `bisect.insort`, `bisect`                                                                                                      |
| The top few                        | `heapq.nsmallest(n, xs)`, `min`, `max`                                                                                         |
| Build text                         | `"".join(xs)`                                                                                                                  |
| Flatten, below 3.15                | `chain.from_iterable(lists)`; `sum(lists, [])` copies again for each list                                                      |
| Parse ISO dates                    | `fromisoformat`, not `strptime`                                                                                                |
| Write JSON                         | `p.write_text(json.dumps(x), encoding="utf-8")`, not `json.dump`                                                               |
| Copy data that came from JSON      | `json.loads(json.dumps(x))`, not `deepcopy`; it turns number keys into text and tuples into lists                              |
| Replace plain text                 | `s.replace(a, b)`, not `re.sub`                                                                                                |
| Many SQLite rows                   | one `executemany` in one transaction                                                                                           |
| Millions of small objects          | `__slots__`, for memory only                                                                                                   |
| Waiting on the network or the disk | threads or asyncio                                                                                                             |
| CPU work                           | `ProcessPoolExecutor` under `if __name__ == "__main__":`, without which it dies; threads help only in C code such as `hashlib` |
| Start-up                           | import a heavy module inside the function that needs it; from 3.15, `lazy import`                                              |

Old tips that no longer gain anything: an alias for `xs.append`, a global copied to a local, a generator instead of a list inside `sum()` (it saves memory only), and `re.compile` for a pattern used now and then; one used in a hot loop still gains from being compiled once before it.

## Check

1. **Version.** `uv run` a probe beside the script that prints `sys.version`: it shows the version you wrote for.
2. **Scan** what you wrote. It needs a current ruff (`uv tool install --upgrade ruff`):

   ```
   uv run <skill dir>/scripts/check_python.py <path> --target <version>
   ```

   `<skill dir>` is the folder that holds `SKILL.md`. Fix every finding, except where it is wrong here or this page rules it out.
3. **Run** the script or the tests with the commands above, with `PYTHONWARNINGS=error` and `PYTHONDEVMODE=1` set. A deprecated call then raises; a missing `await` or an unclosed file only prints, so read the output. When the script sends, deletes or pays, run it on a scratch folder with that call replaced, and say so.

Done when the scan is clean, or each finding left has its reason in the report, and the run exits 0 with the output that was asked for.

When you doubt that a version has something, `uv run` a probe script, or look in `https://docs.python.org/<version>/`. For code that has to run on a version older than the one you test with, `uv tool install ty` and `ty check --python-version <version> --ignore all --error missing-attribute --error missing-module-member <path>` find most library calls that it lacks, with false alarms on attributes set at run time.

## Review

```
a.py:12  `def f(x: int) -> int:`     ->  `def f(x):`
b.py:3   `uv run --with httpx s.py`  ->  `uv pip install httpx`, `uv run s.py`
c.py:1   `# /// script`              ->  delete, its dependencies to `requirements.txt`
```

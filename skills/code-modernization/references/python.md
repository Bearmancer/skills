# Python playbook

CPython 3.13 only, managed by uv. A newer interpreter may be installed; leave it unused. If the user asks for the system Python, run it with `uv run` all the same and tell them that the two conflict.

## Leave out

- Docstrings, banners, type annotations, `typing`, `__future__`, `@dataclass`, `TypedDict`, `Protocol`, type parameters, and type checker config.
- `main()` and its `if __name__` guard in a one-shot script, an argument parser for one argument (`sys.argv`), `try`/`except` that only re-raises or prints, a default that nobody overrides.
- `os.path`, `os.listdir`, `os.walk`, `os.mkdir`, `os.makedirs`, `os.remove`, `os.unlink`, the `shutil` file operations and bare `open()`. Use `Path`; a guard on the host rejects the others.

`Path` has no `copy` or `move` in 3.13. Copy with `dst.write_bytes(src.read_bytes())`, move with `src.replace(dst)` on one drive, and delete a tree from the bottom with `p.walk(top_down=False)`, `unlink()` and `rmdir()`.

## Run and install

| Task                    | Command                                                                              |
| ----------------------- | ------------------------------------------------------------------------------------ |
| Run a script            | `uv run <file.py> <args>`                                                            |
| Install a library       | `uv pip install <package>`                                                           |
| Install a command       | `uv tool install <package>`, then call it by its bare name; never for your own script |
| Install a project's list | `uv pip install --upgrade -r requirements.txt`                                      |
| Run the tests           | `uv run tests/test_x.py` for a file that ends in `unittest.main()`; `uv run pytest` for a pytest suite |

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

What 3.13 has and older habits skip:

| Need                                 | Form                                                                                        |
| ------------------------------------ | ------------------------------------------------------------------------------------------- |
| Hash a file                          | `with p.open("rb") as f: hashlib.file_digest(f, "sha256").hexdigest()`                      |
| Rename beside, or walk               | `p.with_stem(f"{p.stem}_x")`, `p.walk()`, `p.full_match("**/*.py")`                         |
| Change folder for a block            | `with contextlib.chdir(p):`                                                                 |
| Chunks, pairs                        | `itertools.batched(xs, n)`, `itertools.pairwise(xs)`                                        |
| Parallel loops                       | `zip(xs, ys, strict=True)`                                                                  |
| Search by key                        | `bisect.bisect(xs, v, key=f)`                                                               |
| Order by dependency                  | `graphlib.TopologicalSorter(deps).static_order()`                                           |
| Copy with a change                   | `copy.replace(obj, a=1)` on a namedtuple or a `datetime`                                    |
| Plain record                         | `collections.namedtuple`, or a dict when it changes                                         |
| Several failures at once             | `except* E:`, `ExceptionGroup`; `e.add_note(s)` to add context                              |
| Ignore a failure                     | `with contextlib.suppress(E):`                                                              |
| Concurrent calls                     | `async with asyncio.TaskGroup() as tg:`, `asyncio.timeout(s)`, `asyncio.to_thread(f, *a)`   |
| The time                             | `datetime.now(UTC)`, `datetime.fromtimestamp(ts, UTC)`; `fromisoformat` reads a final `Z`   |
| Time zones                           | `zoneinfo.ZoneInfo("Region/City")`; on Windows it needs `uv pip install tzdata`             |
| Numbers                              | `math.sumprod(a, b)`, `math.fma`, `math.cbrt`, `n.bit_count()`                              |
| TOML                                 | `tomllib.loads(text)`, which only reads                                                     |
| One plain GET                        | `urllib.request.urlopen(url).read()`; keep the client the project has for anything more     |
| Quotes inside an f-string            | `f"{", ".join(xs)}"`                                                                        |

Traps:

- **Encoding:** pass `encoding="utf-8"` to every `read_text`, `write_text` and `p.open`. Without it, 3.13 on Windows uses the legacy code page.
- **Lines:** `text.splitlines()` also breaks at form feeds and other separators. Where only newlines count, or the file is large, loop over `p.open(encoding="utf-8")` in a `with`.
- **`x or y`** replaces `x if x is not None else y` only when `0`, `""` and an empty list may be replaced too.
- **Not in 3.13:** t-strings, `uuid.uuid7()`, `compression.zstd` (use `uv pip install zstandard`). `distutils`, `imp`, `asyncore` and `asynchat` are gone.

When you doubt that 3.13 has something, write a probe script and `uv run` it, or look in <https://docs.python.org/3.13/>.

## Check

1. `uv python find` in the project shows 3.13.
2. Run the script or the tests with the commands above. When the script sends, deletes or pays, run it on a scratch folder with that call replaced, and say so.

Done when it exits 0 with the output that was asked for.

## Review

```
a.py:12  `def f(x: int) -> int:`     ->  `def f(x):`
b.py:3   `uv run --with httpx s.py`  ->  `uv pip install httpx`, `uv run s.py`
c.py:1   `# /// script`              ->  delete, its dependencies to `requirements.txt`
```

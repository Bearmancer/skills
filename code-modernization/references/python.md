# Python playbook

Runtime is CPython 3.13 only (3.14+ is installed and never used; no `--python`, no `py -V:`).

## Never write

Shared rules (no single-use helpers, wrappers, config objects, defensive checks, stdlib-duplicating package): SKILL.md, Shared discipline.

- Comments, docstrings, banners, type annotations, `typing`, `__future__`, `@dataclass`, TypedDict, Protocol, PEP 695, mypy/pyright config.
- `main()` + `if __name__` guard in a one-shot script, argument parsing for one argument (`sys.argv`), try/except that only re-raises or prints, defaults nobody overrides.
- `os.path`, `os.listdir`, `os.walk`, `os.mkdir`, `os.makedirs`, `os.remove`, `os.unlink`, `shutil` file ops, bare `open()` (guard rejects them: use `Path`).

## Commands

- Run: `uv run <file.py> <args>`. No flags, no `python`, `-m`, `-c`, REPL, `py`, `pip`, `pipx`.
- Library: `uv pip install <pkg>`. Tool: `uv tool install <pkg>`, call bare. Own script never goes through `uv tool`.
- This banned list mirrors the host guard `python-rules.js` (outside this folder; the source of which `uv tool` subcommands are allowed): a rule change here needs the guard changed too.
- Banned: PEP 723 `# /// script`, `uv run --with|--no-project|--isolated|--script|--python|...`, `uvx`, `uv tool run`, `uv add|sync|lock|init|venv`, `pip`, `python -m venv`, `uv.lock`, `.venv`, `pyproject.toml`. What a `pyproject.toml` would hold goes elsewhere: dependencies in `requirements.txt` (`uv pip install --upgrade -r requirements.txt`), ruff in `ruff.toml`, pytest in `pytest.ini`.
- Tests: `.py` entry with `unittest.main()`; run `uv run tests/test_x.py`. A pytest suite: `uv run pytest`.
- CI: `astral-sh/setup-uv` with `enable-cache: false`, then `uv python install 3.13`, then set `UV_PYTHON` to the full path that `uv python find --managed-python 3.13` prints and `UV_BREAK_SYSTEM_PACKAGES=true`. Why the full path: with a bare `3.13`, `uv pip install` asks for a virtual environment.
- Environment trouble (no interpreter, `externally-managed-environment`, package will not import, big cache, wrong version, after upgrade): read `references/python/host.md`.
- Windows `zoneinfo` needs `uv pip install tzdata`.
- Chat instructions to use system Python conflict with this skill: follow `uv run` and flag the conflict to the owner.

## Syntax

### Files and paths

- `os.path.join(a, b)` to `Path(a) / b`
- `with open(p) as f: f.read()` to `Path(p).read_text(encoding="utf-8")`; write: `.write_text(s, encoding="utf-8")`; bytes: `.read_bytes()`, `.write_bytes(b)`
- loop over lines: `for l in Path(p).read_text(encoding="utf-8").splitlines():`
- `os.listdir`, `glob.glob`, `os.walk` to `.iterdir()`, `.glob("*.py")`, `.rglob("*.py")`, `.walk()`
- `os.path.basename/splitext/dirname/abspath/expanduser` to `.name .stem .suffix .parent .resolve() .expanduser()`
- `os.makedirs(p, exist_ok=True)` to `Path(p).mkdir(parents=True, exist_ok=True)`
- `if p.exists(): p.unlink()` to `p.unlink(missing_ok=True)`
- `p.with_name(p.stem + "_x" + p.suffix)` to `p.with_stem(f"{p.stem}_x")`
- `try: p.relative_to(q) ... except ValueError` to `p.is_relative_to(q)`
- sha256 of a file to `with p.open("rb") as f: hashlib.file_digest(f, "sha256").hexdigest()`
- `os.chdir` + restore to `with contextlib.chdir(p):`
- glob matching with `**` on a name to `p.full_match("**/*.py")`

### Strings

- `"%s"`, `.format`, `+ str(x)` to `f"{x}"`; debug `f"{x=}"`; `f"{n:,}"`; `f"{x!r}"`
- nested or same-quote f-strings and backslashes inside `{}` allowed: `f"{", ".join(xs)}"`
- `s[len(p):] if s.startswith(p) else s` to `s.removeprefix(p)`; suffix: `.removesuffix(x)`
- `s.startswith(a) or s.startswith(b)` to `s.startswith((a, b))`
- `re` for fixed prefix/suffix/contains to `startswith`, `endswith`, `in`
- `s.split(x, 1)` index games to `a, _, b = s.partition(x)`
- loop `s += p` to `"".join(parts)`
- `print("\n".join(xs))` to `print(*xs, sep="\n")`

### Collections

- `result = []; for x in xs: result.append(f(x))` to `[f(x) for x in xs]`; lazy: generator; filter inline: `[f(x) for x in xs if x]`
- nested loops flatten to `[y for x in xs for y in x]` or `itertools.chain.from_iterable(xs)`
- `{**a, **b}`, `a.copy(); a.update(b)` to `a | b`, `a |= b`
- `if k in d: v = d[k] else: v = dflt` to `d.get(k, dflt)`; walrus `if m := pat.search(s):`
- `d[k] = d.get(k, 0) + 1`, hand counts to `Counter(xs)`; total `.total()`; `d.setdefault(k, []).append(v)` or `defaultdict(list)`
- dedupe keep order: `dict.fromkeys(xs)`; sort unique: `sorted(set(xs))`
- `for i in range(len(xs))` to `enumerate(xs)`; parallel loops `zip(xs, ys, strict=True)`
- `zip(xs, xs[1:])` to `itertools.pairwise(xs)`; manual chunking to `itertools.batched(xs, n)`
- transpose: `zip(*rows)`; unpack: `first, *rest = xs`
- `max(xs, key=f, default=None)`, `min` likewise; `sorted(xs, key=operator.itemgetter(1))`
- `sum(1 for x in xs if p(x))` to `sum(map(p, xs))`; `any(...)`, `all(...)`
- running totals: `itertools.accumulate`; combos: `itertools.product`, `combinations`; groups: `itertools.groupby`
- `bisect.bisect(xs, v, key=f)`
- lists as queues to `collections.deque`; membership tests on lists to `set`
- dependency ordering to `graphlib.TopologicalSorter(deps).static_order()`
- `isinstance(x, (int, str))` to `isinstance(x, int | str)`

### Control flow

- long `if/elif` on a value or shape to `match x: case ...:` with patterns and guards
- two-step compute then test to walrus `if (n := len(xs)) > 3:`
- `try: ... except E: pass` to `with contextlib.suppress(E): ...`
- `try/finally` close to `with contextlib.closing(x):`; async: `contextlib.aclosing`
- manual `open()`/`close()`, nested `with` to `with (a, b):`
- several independent failures to `except* E:` and `ExceptionGroup`; `e.add_note(s)` instead of rewrapping
- `sys.exc_info()[1]` to `sys.exception()`; `traceback.format_exception(e)` single argument
- `x if x else y`, `if x is None: x = y` to `x or y` / `x = x or y` when falsy values are not meant
- chained compare `a < b < c`

### Types and numbers

- `int.bit_count()` instead of `bin(x).count("1")`
- `math.gcd(*xs)`, `math.lcm(*xs)`; `math.sumprod(a, b)`; `math.cbrt`, `math.exp2`; `math.nextafter(x, y, steps=n)`; `math.fma`
- `int.to_bytes()` and `int.from_bytes(b)` default big-endian, length 1
- `random.randbytes(n)`; `secrets.token_hex(n)` for secrets
- `enum.StrEnum`; `copy.replace(obj)` for namedtuple, datetime, anything with `__replace__`
- `collections.namedtuple` instead of a class for plain records; dict if mutable

### Time

- `datetime.utcnow()`, `utcfromtimestamp()` to `datetime.now(UTC)`, `datetime.fromtimestamp(ts, UTC)`; `from datetime import UTC`
- `datetime.fromisoformat(s)` parses most ISO 8601 including `Z`
- `pytz` to `zoneinfo.ZoneInfo("Region/City")`

### Concurrency

- blocking call in async to `await asyncio.to_thread(f, *a)`
- `gather` fan-out to `async with asyncio.TaskGroup() as tg: tg.create_task(c)`
- `wait_for` to `async with asyncio.timeout(s):`

### Memoization and caching

- hand-rolled memo dict to `@functools.cache`; bounded: `@functools.lru_cache(maxsize=n)`; per-instance: `@functools.cached_property`

### Stdlib instead of packages

- `toml`, `tomli` to `tomllib.loads(text)` (read-only)
- `pytz` to `zoneinfo`
- `requests` for a one-off GET to `urllib.request.urlopen(url).read()` only when no headers/retries are needed
- `subprocess.run(cmd, capture_output=True, text=True, check=True)`; `.stdout`

### Removed from the stdlib, do not use

- `imp` to `importlib`; `asyncore`, `asynchat` to `asyncio`; `distutils` to `shutil.which`, `sysconfig`.

### Not on 3.13

- t-strings, `compression.zstd`, `uuid.uuid6/7/8`. For zstd: `uv pip install zstandard`.

## Structure cuts

- Shared cuts (inline once-called functions, drop constant parameters, drop `else` after `return`/`raise`/`continue`, return the expression, table-drive branches): SKILL.md, Shared discipline.
- One-liner `lambda` or `operator`/`functools.partial` instead of a named helper only when it is used once.

## Review mode

One line per change: `path:line  old -> new`. Then the full short snippet. No prose.

```
a.py:12  `def f(x: int) -> int:`     ->  `def f(x):`
b.py:3   `uv run --with httpx s.py` ->  `uv pip install httpx`, `uv run s.py`
c.py:1   `# /// script` header      ->  delete
```

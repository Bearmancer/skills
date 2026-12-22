"""Check Python files for old forms, common bugs and what the playbook leaves out.

  uv run check_python.py PATH [PATH...] [--target VERSION]

Runs ruff (`uv tool install ruff`) with the rules of python-check.toml instead of the project's own settings, then looks for
what ruff has no rule for. --target is the project's Python: syntax that it lacks is an error, and no newer form is suggested.

Exit code: 0 clean, 1 something was found, 2 nothing could be checked.

To add a rule: a ruff code goes in python-check.toml, anything else in `more` below. Give it a case in selfcheck.py.
"""

from pathlib import Path
import argparse, ast, json, re, subprocess, sys, warnings

FUNCTIONS = ast.FunctionDef | ast.AsyncFunctionDef
PROCESSES = {"concurrent.futures": {"ProcessPoolExecutor"}, "multiprocessing": {"Pool", "Process"}}


def calls(node):
	return {ast.unparse(n.func) for n in ast.walk(node) if isinstance(n, ast.Call)}


def starters(everywhere, methods):
	names = set()
	for n in everywhere:
		if isinstance(n, ast.Import):
			names |= {f"{a.asname or a.name}.{x}" for a in n.names if a.name in PROCESSES for x in PROCESSES[a.name]}
		if isinstance(n, ast.ImportFrom) and n.module == "concurrent":
			names |= {f"{a.asname or a.name}.ProcessPoolExecutor" for a in n.names}
		if isinstance(n, ast.ImportFrom) and n.module in PROCESSES:
			names |= {a.asname or a.name for a in n.names if a.name in PROCESSES[n.module]}
	functions = [n for n in everywhere if isinstance(n, FUNCTIONS) and n not in methods] if names else []
	while more_names := {f.name for f in functions if calls(f) & names} - names:
		names |= more_names
	return names


def more(tree, text, cell):
	everywhere = list(ast.walk(tree))
	classes = [n for n in everywhere if isinstance(n, ast.ClassDef)]
	methods = {f for c in classes for f in c.body}
	coroutines = {n.name for n in everywhere if isinstance(n, ast.AsyncFunctionDef) and n not in methods and not n.decorator_list} - {n.name for n in everywhere if isinstance(n, ast.FunctionDef) and n not in methods}
	for scope, prefix, names in [(tree, "", coroutines), *((c, "self.", {f.name for f in c.body if isinstance(f, ast.AsyncFunctionDef) and not f.decorator_list}) for c in classes)]:
		wanted = {prefix + name for name in names}
		for n in ast.walk(scope):
			if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and (call := ast.unparse(n.value.func)) in wanted:
				yield n.lineno, f"not-awaited: `{call}` never runs -> `await {call}(..)`"
	for n in everywhere:
		if isinstance(n, ast.AnnAssign) or isinstance(n, ast.arg) and n.annotation or isinstance(n, FUNCTIONS) and n.returns:
			yield n.lineno, "annotation: delete it, unless a library reads it at run time"
		if isinstance(n, FUNCTIONS | ast.ClassDef) and ast.get_docstring(n, clean=False) is not None:
			yield n.body[0].lineno, "docstring: delete it"
		if isinstance(n, ast.With | ast.AsyncWith) and any(ast.unparse(i.context_expr).startswith("sqlite3.connect(") for i in n.items):
			yield n.lineno, "sqlite3-with: it commits and leaves the connection open -> `with contextlib.closing(sqlite3.connect(p)) as c, c:`"
	pools = set() if cell else starters(everywhere, methods)
	for n in tree.body:
		if not isinstance(n, FUNCTIONS | ast.ClassDef) and not (isinstance(n, ast.If) and "__name__" in ast.unparse(n.test)) and calls(n) & pools:
			yield n.lineno, "unguarded-processes: each worker runs the script again -> `if __name__ == \"__main__\":` round what starts them, unless this file is only imported"
	for m in re.finditer(r"^# /// script", text, re.MULTILINE):
		yield text.count("\n", 0, m.start()) + 1, "script-header: PEP 723 -> `requirements.txt`"


def sources(path):
	text = path.read_text(encoding="utf-8-sig", errors="replace")
	if path.suffix != ".ipynb":
		yield "", text
		return
	for i, cell in enumerate(json.loads(text)["cells"], 1):
		if cell["cell_type"] == "code":
			yield f"cell {i}:", re.sub(r"^[ \t]*[%!].*", "", "".join(cell["source"]), flags=re.MULTILINE)


def short(path):
	return path.relative_to(Path.cwd()) if path.is_relative_to(Path.cwd()) else path


def ruff(*flags):
	try:
		return subprocess.run(["ruff", "check", "--no-cache", "--config", RULES, "--config", f'target-version = "py{args.target.replace(".", "")}"', *utf8, *flags, "--", *args.paths], capture_output=True, encoding="utf-8", check=False)
	except FileNotFoundError:
		ap.error("ruff is not installed: `uv tool install ruff`")


RULES = str(Path(__file__).with_name("python-check.toml"))
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("paths", nargs="+")
ap.add_argument("--target", default="3.13")
args = ap.parse_args()
if not re.fullmatch(r"3\.\d+", args.target):
	ap.error(f"not a Python version like 3.13: {args.target}")
utf8 = ["--extend-ignore", "PLW1514"] if int(args.target[2:]) >= 15 else []
sys.stdout.reconfigure(encoding="utf-8")

if missing := [p for p in args.paths if not Path(p).exists()]:
	ap.error(f"not found: {', '.join(missing)}")
listed = ruff("--show-files")
if listed.returncode:
	ap.error(listed.stderr.strip())
files = [f for line in listed.stdout.splitlines() if (f := Path(line)).suffix in {".py", ".pyi", ".pyw", ".ipynb"}]
if not files:
	ap.error("no Python file in the given paths")

run = ruff("--output-format", "json")
if run.returncode > 1:
	ap.error(run.stderr.strip())
found = [f"{short(Path(x['filename']))}:{f'cell {x["cell"]}:' if x['cell'] else ''}{x['location']['row']}: {x['code'] or 'invalid-syntax'}: {x['message']}" for x in json.loads(run.stdout)]
unread = []
for f in files:
	try:
		parts = list(sources(f))
	except (ValueError, KeyError):
		found.append(f"{short(f)}:1: unreadable: not a notebook of format 4")
		continue
	for cell, text in parts:
		try:
			with warnings.catch_warnings(action="ignore"):
				tree = ast.parse(text)
		except SyntaxError:
			unread.append(f"{short(f)}{cell and ' '}{cell.rstrip(':')}")
			continue
		found += [f"{short(f)}:{cell}{line}: {message}" for line, message in sorted(set(more(tree, text, cell)))]
print(*found, sep="\n", end="\n" if found else "")
if unread:
	print(f"ruff only, as this Python cannot parse them: {', '.join(unread)}")
print(f"{len(files)} files checked: {len(found)} found")
raise SystemExit(bool(found))

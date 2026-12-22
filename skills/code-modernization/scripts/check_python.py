"""Check Python files for old forms, common bugs and what the playbook leaves out.

  uv run check_python.py PATH [PATH...] [--target VERSION]

Runs ruff (`uv tool install ruff`) with the rules of python-check.toml instead of the project's own settings, then looks for
what ruff has no rule for. --target is the project's Python: syntax that it lacks is an error, and no newer form is suggested.

Exit code: 0 clean, 1 something was found, 2 nothing could be checked.

To add a rule: a ruff code goes in python-check.toml, anything else in `more` below. Give it a case in selfcheck.py.
"""

from pathlib import Path
import argparse, ast, re, subprocess, sys

FUNCTIONS = ast.FunctionDef | ast.AsyncFunctionDef


def more(tree, text):
	coroutines = {n.name for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef)} - {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
	for n in ast.walk(tree):
		if isinstance(n, ast.AnnAssign) or isinstance(n, ast.arg) and n.annotation or isinstance(n, FUNCTIONS) and n.returns:
			yield n.lineno, "annotation: delete it, unless a library reads it at run time"
		if isinstance(n, FUNCTIONS | ast.ClassDef) and ast.get_docstring(n, clean=False) is not None:
			yield n.body[0].lineno, "docstring: delete it"
		if isinstance(n, ast.With | ast.AsyncWith) and any(ast.unparse(i.context_expr).startswith("sqlite3.connect(") for i in n.items):
			yield n.lineno, "sqlite3-with: it commits and leaves the connection open -> `with contextlib.closing(sqlite3.connect(p)) as c, c:`"
		if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and (name := re.fullmatch(r"(?:self\.)?(\w+)", ast.unparse(n.value.func))) and name[1] in coroutines:
			yield n.lineno, f"not-awaited: `{name[1]}` never runs -> `await {name[1]}(..)`"
	for m in re.finditer(r"^# /// script", text, re.MULTILINE):
		yield text.count("\n", 0, m.start()) + 1, "script-header: PEP 723 -> `requirements.txt`"


def ruff(*flags):
	try:
		return subprocess.run(["ruff", "check", "--no-cache", "--config", RULES, "--config", f'target-version = "py{args.target.replace(".", "")}"', *flags, "--", *args.paths], capture_output=True, encoding="utf-8", check=False)
	except FileNotFoundError:
		ap.error("ruff is not installed: `uv tool install ruff`")


RULES = str(Path(__file__).with_name("python-check.toml"))
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("paths", nargs="+")
ap.add_argument("--target", default="3.13")
args = ap.parse_args()
sys.stdout.reconfigure(encoding="utf-8")

if missing := [p for p in args.paths if not Path(p).exists()]:
	ap.error(f"not found: {', '.join(missing)}")
listed = ruff("--show-files")
if listed.returncode:
	ap.error(listed.stderr.strip())
files = [f for line in listed.stdout.splitlines() if (f := Path(line)).suffix in {".py", ".pyi", ".ipynb"}]
if not files:
	ap.error("no Python file in the given paths")

run = ruff("--output-format", "concise")
if run.returncode > 1:
	ap.error(run.stderr.strip())
found = [line for line in run.stdout.splitlines() if re.match(r".+?:\d+:\d+: ", line)]
unread = []
for f in files:
	if f.suffix != ".ipynb":
		text = f.read_text(encoding="utf-8-sig", errors="replace")
		name = f.relative_to(Path.cwd()) if f.is_relative_to(Path.cwd()) else f
		try:
			found += [f"{name}:{line}: {message}" for line, message in sorted(set(more(ast.parse(text), text)))]
		except SyntaxError:
			unread.append(str(name))
print(*found, sep="\n", end="\n" if found else "")
if unread:
	print(f"ruff only, as this Python cannot parse them: {', '.join(unread)}")
print(f"{len(files)} files checked: {len(found)} found")
raise SystemExit(bool(found))

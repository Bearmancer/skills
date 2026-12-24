"""Look up oh-my-claudecode (OMC) in the copy that is installed here. Reads files only; runs nothing of OMC's.

skills [word ...]  the install's folder and version, what changed since the map was checked, then every skill by the name to call it with; with words, only those with a word that starts so (one under four letters must match whole)
path <skill>       the file with the skill's full body
forks [name ...]   each question that has several valid paths, with the skills among them; with a skill or other words, the tables where it is a path, then those whose question or text holds it
check              skill, agent and command names in this skill's files that OMC no longer has, OMC skills and recipes that these files do not place, and skills that no fork sets beside another path; exit 1 if there are any
changes            what was added, removed or changed in OMC since checked.json was written; exit 1 if there is anything
accept             write checked.json from this OMC, once `check` finds nothing: the routing now stands for this version

--root <folder>    before the command: read this OMC folder, a clone for example, in place of the installed plugin
"""

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
CHECKED = HERE / "checked.json"
# A lowercase word alone in backticks is a skill's name; paths, flags, commands and variables hold another character.
NAME = re.compile(r"(?<!`)`([a-z][a-z0-9]*(?:-[a-z0-9]+)*)(?: (?:--|[<\"])[^`]*)?`(?!`)")
# What a cell of a fork calls: the first word of each piece of code. An agent keeps its prefix, so it does not match.
CALL = re.compile(r"`/?([a-z][a-z0-9-]*)(?=[ `])")
RECIPE = re.compile(r"--playbook ([a-z][a-z0-9-]*)")
# A name under OMC's prefix, and the word "agent" where it follows.
PREFIXED = re.compile(r"oh-my-claudecode:([a-z][a-z0-9-]*)(`? agents?\b)?")
# Words that this skill's files put in backticks although they name no skill.
NOT_SKILLS = {"uv", "omc", "claude", "forks", "tmux", "t", "skills", "path", "changes", "check", "repository", "oh-my-claude-sisyphus", "node"}


def read(path: Path) -> str:
	return path.read_text(encoding="utf-8-sig", errors="replace")


def frontmatter(text: str) -> dict[str, str]:
	"""The top-level keys between the `---` lines. Quoted, folded and continued values become one line; nested maps are dropped."""
	lines = text.splitlines()
	if not lines or lines[0].strip() != "---":
		return {}
	fields: dict[str, str] = {}
	key = ""
	for line in lines[1:]:
		if line.strip() == "---":
			break
		if match := re.match(r"([A-Za-z][\w-]*):(?:\s+(.*))?$", line):
			key, value = match[1], (match[2] or "").strip()
			if value[:1] not in "\"'":
				value = re.sub(r"(^|\s)#.*", "", value).strip()
			fields[key] = "" if re.fullmatch(r"[|>][+-]?", value) else value
		elif key and line[:1].isspace():
			fields[key] = f"{fields[key]} {line.strip()}".strip()
	return {key: unquote(value) for key, value in fields.items()}


def unquote(value: str) -> str:
	if len(value) > 1 and value[0] == value[-1] == '"':
		try:
			return json.loads(value)
		except json.JSONDecodeError:
			return value[1:-1]
	if len(value) > 1 and value[0] == value[-1] == "'":
		return value[1:-1].replace("''", "'")
	return value


def version(root: Path) -> str:
	try:
		return str(json.loads(read(root / ".claude-plugin" / "plugin.json"))["version"])
	except (OSError, ValueError, KeyError, TypeError):
		return "unknown"


def installed() -> Path:
	config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
	registry = config / "plugins" / "installed_plugins.json"
	try:
		data = json.loads(read(registry))
		plugins = data.get("plugins", data)
		entries = [entry for name, found in plugins.items() if name.split("@")[0] == "oh-my-claudecode" for entry in found]
		entries = [entry for entry in entries if isinstance(entry, dict) and entry.get("installPath") and (Path(entry["installPath"]) / "skills").is_dir()]
		here = Path.cwd().resolve()
		entries = [entry for entry in entries if not entry.get("projectPath") or here.is_relative_to(Path(entry["projectPath"]).resolve())]
	except (OSError, ValueError, AttributeError, KeyError, TypeError) as error:
		sys.exit(f"Cannot read the plugin list {registry}: {error!r}. Name OMC's folder with --root.")
	if not entries:
		sys.exit(f"{registry} lists no oh-my-claudecode plugin that is on disk and for this folder. Name OMC's folder with --root.")
	# One entry per scope can stand here, and a project's entry counts only inside that project; of the rest, take the one updated last.
	return Path(max(entries, key=lambda entry: str(entry.get("lastUpdated") or ""))["installPath"])


def load(root: Path) -> list[dict]:
	skills = []
	for stub in sorted((root / "skills").glob("*/SKILL.md")):
		if not stub.is_file():
			continue
		folder = stub.parent.name
		body = root / "skill-bodies" / folder / "SKILL.md"
		body = body if body.is_file() else stub
		fields = frontmatter(read(body))
		skills.append(
			{
				"name": fields.get("name") or folder,
				"folder": folder,
				"aliases": re.findall(r"[a-z][\w-]*", fields.get("aliases", "")),
				"manual": fields.get("disable-model-invocation", "").lower() == "true",
				"description": " ".join(fields.get("description", "").split()),
				"body": body,
			}
		)
	if not skills:
		sys.exit(f"No skills in {root / 'skills'}. Is this the OMC folder?")
	return skills


def recipes(root: Path) -> list[Path]:
	return [file for file in sorted((root / "skills" / "map" / "playbooks").glob("*.md")) if file.is_file()]


def fingerprints(root: Path, skills: list[dict]) -> dict[str, str]:
	"""One short hash for each file that the routing rests on, the same whatever its line endings and whether or not `omc setup` moved it."""
	files = {f"skill {skill['name']}": skill["body"] for skill in skills}
	files |= {f"recipe {file.stem}": file for file in recipes(root)}
	files |= {f"agent {file.stem}": file for file in sorted((root / "agents").glob("*.md")) if file.is_file()}
	files |= {name: root / name for name in ("scripts/keyword-detector.mjs", "docs/HOOKS.md") if (root / name).is_file()}
	return {name: hashlib.sha256(" ".join(read(file).split()).encode("utf-8", "replace")).hexdigest()[:12] for name, file in files.items()}


def compare(root: Path, skills: list[dict]) -> tuple[str, dict[str, list[str]]]:
	"""The OMC version that the map was checked against, and the names that differ from it here."""
	try:
		checked = json.loads(read(CHECKED))
		old, then = dict(checked["files"]), str(checked["version"])
	except (OSError, ValueError, KeyError, TypeError):
		return "none", {"added": [], "removed": [], "changed": []}
	new = fingerprints(root, skills)
	return then, {
		"added": sorted(new.keys() - old.keys()),
		"removed": sorted(old.keys() - new.keys()),
		"changed": sorted(name for name in new.keys() & old.keys() if new[name] != old[name]),
	}


def changes(root: Path, skills: list[dict]) -> int:
	then, found = compare(root, skills)
	print(f"OMC {version(root)} in {root}\nThe map was checked against OMC {then}.")
	if then == "none":
		print("There is no usable checked.json: treat everything as changed.")
		return 1
	for kind, names in found.items():
		print(f"{kind.capitalize()}: {', '.join(names) or 'none'}")
	return 1 if any(found.values()) else 0


def accept(root: Path, skills: list[dict]) -> int:
	if check(root, skills):
		print("Not accepted: place or remove these names first.")
		return 1
	if version(root) == "unknown":
		print("Not accepted: this folder names no version.")
		return 1
	CHECKED.write_text(json.dumps({"version": version(root), "files": fingerprints(root, skills)}, indent="\t") + "\n", encoding="utf-8", newline="\n")
	print(f"The map now stands for OMC {version(root)}.")
	return 0


def show(root: Path, skills: list[dict], words: list[str]) -> int:
	print(f"OMC {version(root)} in {root}")
	then, found = compare(root, skills)
	if then == "none" or any(found.values()):
		print(f"OMC has changed since this map was checked (against {then}): {', '.join(name for names in found.values() for name in names) or 'no record'}")
	# A short word such as "ci" or "pr" must match whole, or it finds "cite" and "project".
	starts = [re.compile(rf"(?<!\w){re.escape(word)}" + (r"s?(?!\w)" if len(word) < 4 else ""), re.I) for word in words]
	hits = [skill for skill in skills if not words or any(start.search(f"{skill['name']} {skill['folder']} {skill['description']}") for start in starts)]
	for manual, title in ((False, "Yours to call"), (True, "Manual: only the user can start these, by the slash command")):
		group = [skill for skill in hits if skill["manual"] == manual]
		if group:
			print(f"\n{title}")
		for skill in group:
			print(f"{'/' if manual else ''}oh-my-claudecode:{skill['name']}  {skill['description']}")
	if not hits:
		print("\nNo skill has a word that starts so. A search word under four letters must match whole.")
	return 0 if hits else 1


def find(skills: list[dict], name: str) -> dict:
	# Git Bash on Windows turns "/omc-plan" into "C:/Program Files/Git/omc-plan", so only what follows the last separator counts.
	name = re.split(r"[/\\:]", name.strip())[-1].lower()
	for key in ("name", "folder"):
		for skill in skills:
			if skill[key].lower() == name:
				return skill
	for skill in skills:
		if name in skill["aliases"]:
			return skill
	sys.exit(f"OMC has no skill {name}. Search with: skills <word>")


def tables() -> list[dict]:
	"""Each question of the forks, with its text and what the first column of its table calls, row by row."""
	found = []
	for file in sorted((HERE / "references").glob("forks-*.md")):
		for part in re.split(r"^(?=## )", read(file), flags=re.M)[1:]:
			rows = [line for line in part.splitlines() if line.startswith("|")][2:]
			found.append({"file": file.name, "question": part.splitlines()[0][3:].strip(), "text": part.strip(), "rows": [set(CALL.findall(row.split("|")[1])) for row in rows]})
	return found


def forks(names: list[str]) -> int:
	missing = 0
	shown = []
	for name in names:
		# As in find(): only what follows the last separator counts.
		name = re.split(r"[/\\:]", name.strip())[-1].lower()
		hits = [table for table in tables() if any({name, f"omc-{name}"} & row for row in table["rows"])]
		# A word under four letters must match whole, or "i" finds every question.
		words = re.compile(re.escape(name) if len(name) > 3 else rf"(?<!\w){re.escape(name)}(?!\w)")
		# The text holds the question too; the tables with a row for the name stay first.
		hits += [table for table in tables() if name and table not in hits and words.search(table["text"].lower())]
		if not hits:
			missing += 1
			print(f"No fork has {name} as a path or in its table. `forks` alone lists the questions, `skills <word>` finds a skill's name.")
		shown += [table for table in hits if table not in shown]
	for table in shown:
		# The formatter pads the columns, which would double what the reader has to load.
		text = re.sub(r"^\|.*", lambda row: re.sub(r" {2,}", " ", re.sub(r"-{4,}", "---", row[0])), table["text"], flags=re.M)
		print(f"[{table['file']}]\n{text}\n")
	if not names:
		try:
			skills = {name.removeprefix("skill ") for name in json.loads(read(CHECKED))["files"]}
		except (OSError, ValueError, KeyError, TypeError):
			skills = None
		for table in tables():
			calls = dict.fromkeys(name for row in table["rows"] for name in sorted(row) if skills is None or name in skills)
			print(f"{table['question']}  {', '.join(calls)}")
	return 1 if missing else 0


def check(root: Path, skills: list[dict]) -> int:
	known = {name for skill in skills for name in (skill["name"], skill["folder"], *skill["aliases"])}
	named: dict[str, str] = {}
	named_recipes: set[str] = set()
	agents = {file.stem for file in (root / "agents").glob("*.md")}
	commands = {file.stem for file in (root / "commands").glob("*.md")}
	gone_prefixed: dict[str, str] = {}
	for file in sorted(HERE.glob("**/*.md")):
		text = re.sub(r"```.*?```", "", read(file), flags=re.S)
		named_recipes |= set(RECIPE.findall(text))
		for name in NAME.findall(text):
			named.setdefault(name, file.relative_to(HERE).as_posix())
		for name, agent in PREFIXED.findall(text):
			if name not in (agents if agent else agents | commands | known):
				gone_prefixed.setdefault(f"oh-my-claudecode:{name}{' agent' if agent else ''}", file.relative_to(HERE).as_posix())
	gone = [f"{name} ({file})" for name, file in sorted(named.items()) if name not in known | NOT_SKILLS]
	gone += [f"{name} ({file})" for name, file in sorted(gone_prefixed.items())]
	paths = {name for table in tables() for row in table["rows"] for name in row if any(name not in other for other in table["rows"])}
	unplaced = [skill["name"] for skill in skills if not {skill["name"], skill["folder"]} & (named.keys() | paths)]
	known_recipes = {file.stem for file in recipes(root)}
	gone += [f"--playbook {name}" for name in sorted(named_recipes - known_recipes)]
	unplaced += [f"--playbook {name}" for name in sorted(known_recipes - named_recipes)]
	alone = [skill["name"] for skill in skills if skill["name"] not in paths]
	print(f"OMC {version(root)} in {root}")
	print("Named here, not in OMC:", ", ".join(gone) or "none")
	print("In OMC, not placed here:", ", ".join(unplaced) or "none")
	print("In no fork beside another path:", ", ".join(alone) or "none")
	return 1 if gone or unplaced or alone else 0


def main() -> int:
	for stream in (sys.stdout, sys.stderr):
		stream.reconfigure(encoding="utf-8", errors="replace")
	parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	parser.add_argument("--root", type=Path)
	commands = parser.add_subparsers(dest="command", required=True)
	commands.add_parser("skills").add_argument("words", nargs="*")
	commands.add_parser("path").add_argument("skill")
	commands.add_parser("forks").add_argument("names", nargs="*")
	for name in ("check", "changes", "accept"):
		commands.add_parser(name)
	args = parser.parse_args()
	if args.command == "forks":
		return forks(args.names)
	root = args.root or installed()
	skills = load(root)
	if args.command == "skills":
		return show(root, skills, args.words)
	if args.command == "path":
		print(find(skills, args.skill)["body"])
		return 0
	return {"check": check, "changes": changes, "accept": accept}[args.command](root, skills)


if __name__ == "__main__":
	sys.exit(main())

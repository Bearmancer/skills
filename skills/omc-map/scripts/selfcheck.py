"""The check bar of omc.py: `uv run selfcheck.py`.

Each case runs the script on a made-up OMC install, with a Windows console's code page as the default output encoding.
Exit 0 only when every case passes.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
CASES = []


def case(fn):
	CASES.append(fn)
	return fn


def same(got, want):
	assert got == want, f"got {got!r}, want {want!r}"


def skill(root, folder, *fields, body="Body.", stub=None, encoding="utf-8", newline="\n"):
	"""Write a skill; with `stub`, as `omc setup` leaves it: a cut file in skills/ and the body in skill-bodies/."""
	text = newline.join(["---", *fields, "---", "", body, ""]).encode(encoding)
	places = {"skills": text} if stub is None else {"skills": f"---\n{stub}\n---\nRead the full body.\n".encode(), "skill-bodies": text}
	for place, data in places.items():
		file = root / place / folder / "SKILL.md"
		file.parent.mkdir(parents=True, exist_ok=True)
		file.write_bytes(data)


def install(folder, version="1.2.3"):
	root = Path(folder, "käse plugin")
	(root / ".claude-plugin").mkdir(parents=True)
	(root / ".claude-plugin" / "plugin.json").write_text(json.dumps({"version": version}), encoding="utf-8")
	skill(root, "ralph", "name: ralph", 'description: "Loop — until \\"done\\""')
	skill(root, "plan", "name: omc-plan", "description: Plan it", "aliases: [planner-x, old-plan]")
	skill(root, "launch", "name: launch", "description: 'The captain''s run'", "disable-model-invocation: true")
	return root


def run(*argv, script=SKILL / "scripts" / "omc.py", config=None, code=0):
	env = os.environ | {"PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252", "CLAUDE_CONFIG_DIR": str(config or "")}
	done = subprocess.run([sys.executable, str(script), *map(str, argv)], capture_output=True, env=env, check=False)
	out, err = done.stdout.decode("utf-8"), done.stderr.decode("utf-8")
	assert done.returncode == code, f"exit {done.returncode}: {out[-300:]}{err[-600:]}"
	assert "Traceback" not in err, err[-600:]
	return out.replace("\r\n", "\n") if code == 0 or out else err


def register(folder, plugins):
	config = Path(folder, "config")
	(config / "plugins").mkdir(parents=True)
	(config / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": plugins}), encoding="utf-8")
	return config


@case
def lists_by_called_name_with_manual_apart(tmp):
	root = install(tmp)
	same(
		run("--root", root, "skills").splitlines(),
		[f"OMC 1.2.3 in {root}", "", "Yours to call", "oh-my-claudecode:omc-plan  Plan it", 'oh-my-claudecode:ralph  Loop — until "done"', "", "Manual: only the user can start these, by the slash command", "/oh-my-claudecode:launch  The captain's run"],
	)


@case
def search_takes_word_starts_and_short_words_whole(tmp):
	root = install(tmp)
	lines = run("--root", root, "skills", "LOOP", "captain").splitlines()
	same([line.split("  ")[0] for line in lines if "claudecode:" in line], ["oh-my-claudecode:ralph", "/oh-my-claudecode:launch"])
	skill(root, "fix-ci", "name: fix-ci", "description: Red checks")
	skill(root, "cite", "name: cite", "description: A decision")
	same([line.split("  ")[0] for line in run("--root", root, "skills", "ci").splitlines() if "claudecode:" in line], ["oh-my-claudecode:fix-ci"])
	assert "No skill has" in run("--root", root, "skills", "zebra", code=1)


@case
def reads_the_full_body_behind_a_stub(tmp):
	root = install(tmp)
	skill(root, "team", "name: team", "description: The whole description", stub="name: team\ndescription: The whole...")
	assert "team  The whole description\n" in run("--root", root, "skills", "team")
	same(run("--root", root, "path", "team").strip(), str(root / "skill-bodies" / "team" / "SKILL.md"))
	same(run("--root", root, "path", "ralph").strip(), str(root / "skills" / "ralph" / "SKILL.md"))


@case
def finds_a_skill_by_name_folder_alias_or_slash_command(tmp):
	root = install(tmp)
	want = str(root / "skills" / "plan" / "SKILL.md")
	for name in ("omc-plan", "plan", "old-plan", "/oh-my-claudecode:omc-plan", "C:/Program Files/Git/omc-plan", "OMC-Plan"):
		same(run("--root", root, "path", name).strip(), want)
	assert "no skill planner" in run("--root", root, "path", "planner", code=1)


@case
def odd_frontmatter(tmp):
	root = install(tmp)
	skill(root, "folded", "name: folded", "description: >-", "  first", "  second", "metadata:", "  name: wrong", "disable-model-invocation: true", encoding="utf-8-sig", newline="\r\n")
	skill(root, "continued", "name: continued", "description: starts here: and", "  goes on")
	skill(root, "nameless", "level: 3")
	skill(root, "noted", "name: noted # x", "disable-model-invocation: true # manual")
	skill(root, "cp1252", "name: cp1252", "description: café", encoding="cp1252")
	(root / "skills" / "bare").mkdir()
	(root / "skills" / "bare" / "SKILL.md").write_text("no frontmatter", encoding="utf-8")
	(root / "skills" / "empty-folder").mkdir()
	out = run("--root", root, "skills")
	for line in ("/oh-my-claudecode:folded  first second\n", "oh-my-claudecode:continued  starts here: and goes on\n", "oh-my-claudecode:nameless  \n", "/oh-my-claudecode:noted  \n", "oh-my-claudecode:bare  \n", "oh-my-claudecode:cp1252  caf"):
		assert line in out, line
	assert "empty-folder" not in out


@case
def takes_the_install_for_this_folder_updated_last(tmp):
	root = install(tmp)
	entry = {"scope": "user", "installPath": str(root), "lastUpdated": "2026-05-02T00:00:00Z"}
	old = {"scope": "project", "installPath": str(Path(tmp, "old")), "lastUpdated": "2026-05-01T00:00:00Z"}
	skill(Path(tmp, "old"), "x", "name: x")
	elsewhere = {**old, "projectPath": str(Path(tmp, "other repo")), "lastUpdated": "2026-06-01T00:00:00Z"}
	gone = {"scope": "local", "installPath": str(Path(tmp, "gone")), "lastUpdated": "2026-06-01T00:00:00Z"}
	config = register(tmp, {"other@omc": [old], "oh-my-claudecode@omc": [old, elsewhere, {"scope": "user"}, entry, gone]})
	assert run("skills", config=config).startswith(f"OMC 1.2.3 in {root}\n")


@case
def says_what_is_missing(tmp):
	assert "--root" in run("skills", config=Path(tmp, "nowhere"), code=1)
	config = register(tmp, {"other@omc": []})
	assert "lists no oh-my-claudecode plugin" in run("skills", config=config, code=1)
	(config / "plugins" / "installed_plugins.json").write_text("[1", encoding="utf-8")
	assert "Cannot read the plugin list" in run("skills", config=config, code=1)
	(config / "plugins" / "installed_plugins.json").write_text('{"plugins": {"oh-my-claudecode@omc": null}}', encoding="utf-8")
	assert "Cannot read the plugin list" in run("skills", config=config, code=1)
	assert "Is this the OMC folder?" in run("--root", tmp, "skills", code=1)


@case
def check_reports_dropped_and_unplaced_names(tmp):
	root = install(tmp)
	copy = Path(tmp, "omc-map")
	(copy / "scripts").mkdir(parents=True)
	shutil.copy(SKILL / "scripts" / "omc.py", copy / "scripts")
	page = copy / "SKILL.md"
	page.write_text("`ralph`, `plan --review`, `launch`, `uv`, `a/path`, `OMC_X`, `omc run`\n```\n`ignored`\n```\n", encoding="utf-8")
	(copy / "evals").mkdir()
	(copy / "evals" / "notes.md").write_text("`also-ignored`", encoding="utf-8")
	same(run("--root", root, "check", script=copy / "scripts" / "omc.py").splitlines()[1:], ["Named here, not in OMC: none", "In OMC, not placed here: none"])
	page.write_text("`ralph` and `swarm --fast`", encoding="utf-8")
	same(
		run("--root", root, "check", script=copy / "scripts" / "omc.py", code=1).splitlines()[1:],
		["Named here, not in OMC: swarm (SKILL.md)", "In OMC, not placed here: launch, omc-plan"],
	)


def main():
	failed = 0
	for fn in CASES:
		with tempfile.TemporaryDirectory() as folder:
			try:
				fn(folder)
				print("ok  ", fn.__name__)
			except AssertionError as error:
				failed += 1
				print("FAIL", fn.__name__, error)
	return 1 if failed else 0


if __name__ == "__main__":
	sys.exit(main())

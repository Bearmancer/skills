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
FORK = "# Forks\n\n## Keep going?\n\n| How | When |\n| --- | --- |\n| No skill    | Now |\n| `ralph --x` ⛔, or `/launch <a>` ⌨ | Later |\n\n## Which plan?\n\n| How | When |\n| --- | --- |\n| `omc-plan` → `ralph` | A |\n| `ralph`, not `omc`; the `oh-my-claudecode:critic` agent | Uses `launch` |\n"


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
	for place in ("agents/critic.md", "commands/tidy.md"):
		(root / place).parent.mkdir(exist_ok=True)
		(root / place).write_text("Body.", encoding="utf-8")
	return root


def run(*argv, script=SKILL / "scripts" / "omc.py", config=None, code=0):
	env = os.environ | {"PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252", "CLAUDE_CONFIG_DIR": str(config or "")}
	done = subprocess.run([sys.executable, str(script), *map(str, argv)], capture_output=True, env=env, check=False)
	out, err = done.stdout.decode("utf-8"), done.stderr.decode("utf-8")
	assert done.returncode == code, f"exit {done.returncode}: {out[-300:]}{err[-600:]}"
	assert "Traceback" not in err, err[-600:]
	return out.replace("\r\n", "\n") if code == 0 or out else err


def bare_copy(folder, text=""):
	"""omc.py in a skill folder of its own: no checked.json, and one page."""
	copy = Path(folder, "omc-map")
	(copy / "scripts").mkdir(parents=True)
	shutil.copy(SKILL / "scripts" / "omc.py", copy / "scripts")
	(copy / "SKILL.md").write_text(text, encoding="utf-8")
	(copy / "references").mkdir()
	(copy / "references" / "forks-a.md").write_text(FORK, encoding="utf-8")
	return copy / "scripts" / "omc.py"


def register(folder, plugins):
	config = Path(folder, "config")
	(config / "plugins").mkdir(parents=True)
	(config / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": plugins}), encoding="utf-8")
	return config


@case
def lists_by_called_name_with_manual_apart(tmp):
	root = install(tmp)
	same(
		run("--root", root, "skills", script=bare_copy(tmp)).splitlines(),
		[f"OMC 1.2.3 in {root}", "OMC has changed since this map was checked (against none): no record", "", "Yours to call", "oh-my-claudecode:omc-plan  Plan it", 'oh-my-claudecode:ralph  Loop — until "done"', "", "Manual: only the user can start these, by the slash command", "/oh-my-claudecode:launch  The captain's run"],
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
	(root / "skills" / "map" / "playbooks").mkdir(parents=True)
	(root / "skills" / "map" / "playbooks" / "fix.md").write_text("# Fix", encoding="utf-8")
	script = bare_copy(tmp, "`ralph --playbook fix`, `plan --review`, `launch`, `uv`, `a/path`, `OMC_X`, `omc run`\n```\n`ignored`\n```\n")
	copy = script.parent.parent
	page = copy / "SKILL.md"
	same(run("--root", root, "check", script=script).splitlines()[1:], ["Named here, not in OMC: none", "In OMC, not placed here: none", "In no fork beside another path: none"])
	page.write_text("`ralph --playbook old` and `swarm --fast`", encoding="utf-8")
	# A table whose rows all call the same skill gives it no other path.
	(copy / "references" / "forks-a.md").write_text("## Q\n\n| How | When |\n| --- | --- |\n| `launch <a>` | A |\n| `launch <b>` | B |\n", encoding="utf-8")
	same(
		run("--root", root, "check", script=script, code=1).splitlines()[1:],
		["Named here, not in OMC: swarm (SKILL.md), --playbook old", "In OMC, not placed here: omc-plan, --playbook fix", "In no fork beside another path: launch, omc-plan, ralph"],
	)


@case
def check_reports_agents_that_omc_no_longer_has(tmp):
	root = install(tmp)
	script = bare_copy(tmp, "`ralph`, `launch`, `omc-plan`, the `oh-my-claudecode:critic` agent, `/oh-my-claudecode:tidy <note>`, `oh-my-claudecode:ralph`")
	assert "not in OMC: none" in run("--root", root, "check", script=script)
	(script.parent.parent / "SKILL.md").write_text("`ralph`, `launch`, `omc-plan`, `oh-my-claudecode:gone`, the `oh-my-claudecode:ralph` agent", encoding="utf-8")
	assert "not in OMC: oh-my-claudecode:gone (SKILL.md), oh-my-claudecode:ralph agent (SKILL.md)\n" in run("--root", root, "check", script=script, code=1)


@case
def check_wants_every_skill_beside_another_path(tmp):
	root = install(tmp)
	script = bare_copy(tmp, "`ralph`, `launch`, `omc-plan`")
	fork = script.parent.parent / "references" / "forks-a.md"
	assert "now stands for" in run("--root", root, "accept", script=script)
	fork.write_text(FORK.replace("`omc-plan`", "A plan"), encoding="utf-8")
	same(run("--root", root, "check", script=script, code=1).splitlines()[1:], ["Named here, not in OMC: none", "In OMC, not placed here: none", "In no fork beside another path: omc-plan"])
	assert "Not accepted" in run("--root", root, "accept", script=script, code=1)
	# A row places a skill even where the call carries an argument, and such a call is checked too.
	(script.parent.parent / "SKILL.md").write_text("`omc-plan`", encoding="utf-8")
	fork.write_text(FORK, encoding="utf-8")
	assert "In OMC, not placed here: none" in run("--root", root, "check", script=script)
	fork.write_text(FORK + "| `swarm <n>` | B |\n", encoding="utf-8")
	assert "not in OMC: swarm (references/forks-a.md)" in run("--root", root, "check", script=script, code=1)


@case
def prints_the_forks_of_a_skill_or_a_word(tmp):
	script = bare_copy(tmp)
	same(run("forks", script=script).splitlines(), ["Keep going?  launch, ralph", "Which plan?  omc-plan, ralph, omc"])
	(script.parent.parent / "checked.json").write_text('{"version": "1", "files": {"skill ralph": "a", "agent omc": "b"}}', encoding="utf-8")
	same(run("forks", script=script).splitlines(), ["Keep going?  ralph", "Which plan?  ralph"])
	for names, questions in ((["omc-plan"], ["## Which plan?"]), (["/oh-my-claudecode:launch"], ["## Keep going?", "## Which plan?"]), (["GOING"], ["## Keep going?"]), (["launch", "ralph"], ["## Keep going?", "## Which plan?"])):
		same([line for line in run("forks", *names, script=script).splitlines() if line.startswith("##")], questions)
	assert "| No skill | Now |\n" in run("forks", "launch", script=script)
	same([line for line in run("forks", "plan", script=script).splitlines() if line.startswith("##")], ["## Which plan?"])
	# A table's text is searched too, also beside a row or heading that matches.
	for name in ("critic", "Later"):
		assert len([line for line in run("forks", name, script=script).splitlines() if line.startswith("##")]) == 1
	for name in ("zebra", "/", "hic"):
		assert "No fork has" in run("forks", name, script=script, code=1)


@case
def reports_what_changed_since_the_map_was_accepted(tmp):
	root = install(tmp)
	script = bare_copy(tmp, "`ralph`, `launch`, `gone`")
	assert "Not accepted" in run("--root", root, "accept", script=script, code=1)
	assert not (script.parent.parent / "checked.json").exists()
	for text in (None, "", "<<<<<<<", '{"version": "1", "files": 3}'):
		if text is not None:
			(script.parent.parent / "checked.json").write_text(text, encoding="utf-8")
		assert "treat everything as changed" in run("--root", root, "changes", script=script, code=1)
		assert "no record" in run("--root", root, "skills", script=script)
	(script.parent.parent / "SKILL.md").write_text("`ralph`, `launch`, `plan`", encoding="utf-8")
	assert "now stands for OMC 1.2.3" in run("--root", root, "accept", script=script)
	# `omc setup` moves a body and git may change its line endings: neither is a change.
	skill(root, "launch", "name: launch", "description: 'The captain''s run'", "disable-model-invocation: true", stub="name: launch", newline="\r\n")
	same(run("--root", root, "changes", script=script).splitlines()[2:], ["Added: none", "Removed: none", "Changed: none"])
	assert "OMC has changed" not in run("--root", root, "skills", script=script)
	skill(root, "ralph", "name: ralph", "description: Loop", body="New body.")
	skill(root, "new", "name: new", "description: New")
	shutil.rmtree(root / "skills" / "plan")
	same(run("--root", root, "changes", script=script, code=1).splitlines()[2:], ["Added: skill new", "Removed: skill omc-plan", "Changed: skill ralph"])
	assert "(against 1.2.3): skill new, skill omc-plan, skill ralph\n" in run("--root", root, "skills", script=script)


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

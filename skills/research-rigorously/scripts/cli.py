"""The `rr` command, run as `uv run <skill dir>/rr.py <command> ...`.

  read <input> [--launcher <rotate.py>]        read a video, article or file the owner gave, save its text
  start --plan <file> [--launcher <rotate.py>] --site-root <clone> [--site-url <url>]
  resume --topic <slug> [--crashed <n> <step> | --retry <n> | --drop-chapter <n> | --drop-term <term>]
  publish --topic <slug> [--drop-source <url>]
  remove --site-root <clone> --topic <slug> [--site-url <url>] [--dry-run] [--force]
  urlaudit <url>... | -f <file>                check that each URL resolves to real content
  exa (answer|batch|agent) ...                 the paid Exa calls
  selfcheck [--list] [-k <part of a name>]     every offline check
  live-test [--launcher <rotate.py>]           read a refused page, a PDF and a video without captions for real (never in CI)

`--state-root <dir>` (default ~/.rigor) goes with read, start, resume, publish and remove.

Exit codes:
  0  done
  1  failed: the reason is printed, and a missing program or setting is named
  2  the command line is wrong
  3  waiting: for a helper's reply, or for the owner's choice
"""

import argparse
import json
import secrets
import shutil
import sys
import time
from pathlib import Path

from . import fetch, gate, hub, site, workspace
from . import plan as plans
from . import run as runs
from .publish import GitPublisher, PublishError

DEFAULT_SITE_URL = "https://bearmancer.github.io"
DONE, FAILED, USAGE, WAITING = 0, 1, 2, 3


def _fail(message):
	print(f"error: {message}")
	return FAILED


# ---------------------------------------------------------------- read


def _sections(page):
	"""(line number, heading) of each section the input names: video chapters or headings."""
	lines = next(iter(page.texts.values())).splitlines()
	chapters = page.record.get("chapters") or []
	if not chapters:
		return [(n, line.lstrip("# ")) for n, line in enumerate(lines, 1) if line.startswith("#")]

	def seconds(line):
		if not (found := gate.TIMESTAMP.match(line)):
			return -1
		total = 0
		for part in found[0].strip("[]").split(":"):
			total = total * 60 + int(part)
		return total

	return [(next((n for n, line in enumerate(lines, 1) if seconds(line) >= (start or 0)), len(lines)), f"{fetch.clock(start or 0)} {title}") for start, title in chapters]


def _read(source, state_root, launcher, reader):
	"""(the source as the run names it, the directory it is saved in, the page)."""
	if fetch.kind_of(source) == "file":
		source = str(Path(source).expanduser().resolve())
	store = workspace.inputs_dir(state_root, fetch.key_of(source))
	handle = fetch.Reader(store, launcher=launcher, local=[source], **reader)
	try:
		# Asked again, a route that failed is tried again.
		handle.forget_failures([source])
		page = handle.read(source)
	finally:
		handle.close()
	return source, store, page


def cmd_read(args, reader):
	source, store, page = _read(args.input, args.state_root, args.launcher, reader)
	if not page.read:
		shutil.rmtree(store, ignore_errors=True)
		return _fail(f"{source}: {page.why()}")
	route = next(iter(page.texts))
	text = page.texts[route]
	print(f"input: {source}")
	print(f"saved text: {store / page.record['routes'][route]['file']}")
	length = f"{len(text.split())} words, {len(text.splitlines())} lines"
	if page.record.get("duration"):
		length += f", {fetch.clock(page.record['duration'])} long"
	print(f"length: {length}")
	if page.record.get("machine"):
		print("the text is a machine transcript")
	for line, heading in _sections(page):
		print(f"  line {line}: {heading}")
	return DONE


# ---------------------------------------------------------------- start and resume


def _layout(state_root, topic):
	layout = workspace.Layout(state_root, topic)
	if layout.old_format:
		raise ValueError(f"the run at {layout.root} was made by an earlier version and cannot go on: delete that folder and start again")
	return layout


def cmd_start(args, reader):
	try:
		plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
	except (OSError, ValueError) as exc:
		return _fail(f"the plan cannot be read: {exc}")
	if problems := plans.problems(plan):
		return _fail("the plan is not ready:\n" + "\n".join(f"  {p}" for p in problems))
	layout = _layout(args.state_root, plan["topic"])
	from . import ship

	if workspace.read_json(layout.published, {}).get("live"):
		ship.clear_state(layout)
	if layout.holds_run:
		return _fail(f"a run for {plan['topic']} exists at {layout.root}: go on with `rr resume`, or delete that folder to start over")
	launcher = Path(args.launcher).expanduser().resolve() if args.launcher else None
	site_root = Path(args.site_root).expanduser().resolve()
	if launcher and not launcher.is_file():
		return _fail(f"the launcher is missing: {launcher}")
	if not launcher and not hub.answers(hub.ADDRESS):
		return _fail(f"no Hub answers at {hub.ADDRESS}: pass --launcher <rotate.py>")
	if not (site_root / ".git").exists():
		return _fail(f"the site root {site_root} is not a git clone; clone the site repo first")
	try:
		# Level with origin, and publishable, before any helper spends work on the run.
		GitPublisher(site_root, state_root=layout.state_root).sync()
	except (PublishError, OSError) as exc:
		return _fail(f"the site clone is not ready: {exc}")
	if why := site.reserved(site_root, plan["topic"]):
		return _fail(why)
	store = None
	if plan.get("input"):
		plan["input"], store, page = _read(plan["input"], args.state_root, launcher, reader)
		if not page.read:
			return _fail(f"the input cannot be read: {page.why()}")
		if plan["mode"] == "verify" and (lines := plans.uncovered(next(iter(page.texts.values())), plan["chapters"])):
			return _fail(f"no chapter's `lines` hold line {', '.join(map(str, lines[:20]))} of the saved input")
	for number, entry in enumerate(plan["chapters"], 1):
		entry["id"] = number
	if store:
		shutil.copytree(store, layout.sources)
		shutil.rmtree(store, ignore_errors=True)
	# A new run ends an earlier removal's bookkeeping: it must not end this run.
	layout.removing.unlink(missing_ok=True)
	workspace.write_json(layout.plan, plan)
	workspace.write_json(layout.run, {"site_root": str(site_root), "site_url": args.site_url, "launcher": str(launcher) if launcher else None, "id": secrets.token_hex(4), "started": time.time()})
	count = len(plan["chapters"])
	print(f"run started: {layout.root}")
	print(f"{count} chapter(s), at most {3 * count} helpers")
	return _next(layout, reader)


def _say(outcome, entry, topic):
	head = f"chapter {entry['id']} ({entry['title']})"
	if isinstance(outcome, runs.Need):
		head += f" (step {outcome.step})"
	if isinstance(outcome, runs.Stuck):
		print(f"{head}: stuck at {outcome.step}: {outcome.why}. The page is held. Ask the owner, then run `rr resume --topic {topic}` with one of:")
		print(f'  --retry {entry["id"]}    --drop-chapter {entry["id"]}    --drop-term "<term>"')
		return
	if not isinstance(outcome, runs.Need):
		print(f"{head}: ready")
		return
	if outcome.fix:
		print(f"{head}: send its {outcome.role} the list at {outcome.fix}; the reply goes to {outcome.reply}")
		return
	if outcome.step in ("research", "write", "check"):
		who = f"start a fresh Haiku {outcome.role}"
	else:
		who = f"send its {outcome.role} (a fresh Haiku one if it is gone)"
	print(f"{head}: {who} with the brief at {outcome.brief}; it replies to {outcome.reply}")


def report(outcomes, topic):
	"""Print the next step of every chapter; WAITING while any is held."""
	for entry, outcome in outcomes:
		_say(outcome, entry, topic)
	held = [o for _e, o in outcomes if isinstance(o, (runs.Need, runs.Stuck))]
	if any(isinstance(o, runs.Need) for o in held):
		print(f"Run the helpers side by side, then: rr resume --topic {topic}. For a helper that crashed or is gone, add --crashed <chapter> <step>.")
	return WAITING if held else DONE


def _next(layout, reader, act=None):
	"""Apply `act` to the run, then print the next step of every chapter."""
	run = runs.Run(layout, **reader)
	try:
		if act:
			act(run)
		outcomes = run.evaluate()
	finally:
		run.close()
	code = report(outcomes, layout.topic)
	if code == DONE:
		print(f"every chapter is ready. Next: rr publish --topic {layout.topic}")
	return code


def _started(args):
	"""The topic's run, and whether its pages are live and only its state is still to go."""
	layout = _layout(args.state_root, args.topic)
	live = bool(workspace.read_json(layout.published, {}).get("live"))
	if not (live or layout.plan.exists()):
		raise ValueError(f"no run for {args.topic} under {layout.state_root}")
	return layout, live


def cmd_resume(args, reader, publisher):
	layout, live = _started(args)
	act = None
	if args.crashed is not None:
		number, step = args.crashed
		act = lambda run: runs.report_crash(run, int(number), step)
	elif args.retry is not None:
		act = lambda run: runs.retry(run, args.retry)
	elif args.drop_chapter is not None:
		act = lambda run: runs.drop_chapter(run, args.drop_chapter)
	elif args.drop_term is not None:
		act = lambda run: runs.drop_term(run, args.drop_term)
	if live or (act is None and layout.published.exists()):
		from . import ship

		return ship.publish(layout, reader=reader, **publisher)
	return _next(layout, reader, act)


def cmd_publish(args, reader, publisher):
	layout, _live = _started(args)
	from . import ship

	return ship.publish(layout, reader=reader, drop_source=args.drop_source, **publisher)


# ---------------------------------------------------------------- the rest


def _slug(value):
	try:
		return workspace.topic_slug(value)
	except ValueError as exc:
		raise argparse.ArgumentTypeError(str(exc)) from None


def _parser():
	ap = argparse.ArgumentParser(prog="rr", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	commands = ap.add_subparsers(dest="command", required=True)

	def command(name, *, state=True):
		sub = commands.add_parser(name)
		if state:
			sub.add_argument("--state-root")
		return sub

	sub = command("read")
	sub.add_argument("input")
	sub.add_argument("--launcher")
	sub = command("start")
	sub.add_argument("--plan", required=True)
	sub.add_argument("--launcher")
	sub.add_argument("--site-root", required=True)
	sub.add_argument("--site-url", default=DEFAULT_SITE_URL)
	sub = command("resume")
	sub.add_argument("--topic", type=_slug, required=True)
	held = sub.add_mutually_exclusive_group()
	held.add_argument("--crashed", nargs=2, metavar=("CHAPTER", "STEP"))
	held.add_argument("--retry", type=int)
	held.add_argument("--drop-chapter", type=int)
	held.add_argument("--drop-term")
	sub = command("publish")
	sub.add_argument("--topic", type=_slug, required=True)
	sub.add_argument("--drop-source")
	sub = command("remove")
	sub.add_argument("--site-root", required=True)
	sub.add_argument("--topic", type=_slug, required=True)
	sub.add_argument("--site-url", default=DEFAULT_SITE_URL)
	sub.add_argument("--dry-run", action="store_true")
	sub.add_argument("--force", action="store_true")
	sub = command("live-test", state=False)
	sub.add_argument("--launcher")
	return ap


def main(argv=None, *, reader=None, publisher=None):
	"""`reader` and `publisher` replace what reaches the network and the site; the selfcheck passes fakes."""
	argv = sys.argv[1:] if argv is None else list(argv)
	if argv[:1] == ["urlaudit"]:
		from . import urlaudit

		return urlaudit.main(argv[1:])
	if argv[:1] == ["exa"]:
		from . import exa

		return exa.main(argv[1:])
	if argv[:1] == ["selfcheck"]:
		from . import selfcheck

		return selfcheck.main(argv[1:])
	try:
		args = _parser().parse_args(argv)
	except SystemExit as exc:
		return exc.code
	reader, publisher = reader or {}, publisher or {}
	try:
		match args.command:
			case "read":
				return cmd_read(args, reader)
			case "start":
				return cmd_start(args, reader)
			case "resume":
				return cmd_resume(args, reader, publisher)
			case "publish":
				return cmd_publish(args, reader, publisher)
			case "remove":
				from . import remove

				return remove.main(args.site_root, args.topic, site_url=args.site_url, dry_run=args.dry_run, force=args.force, state_root=args.state_root, **publisher)
			case "live-test":
				from . import live_test

				return live_test.main(args.launcher, **reader)
	except (fetch.SetupError, ValueError, OSError) as exc:
		return _fail(exc)
	return USAGE

"""The one place that builds paths under the state root: one directory for each topic's run.

<topic>/plan.json        the approved plan
<topic>/run.json         the site, the launcher and the run's id
<topic>/sources/         saved page text and how each page was read
<topic>/ch<n>/           each step's brief and reply
<topic>/site/, reread/   publishing's scratch: the rendered pages and the pages read again
<topic>/publish.json     the pages' date and names, and whether they passed the live test
<topic>.topic.lock       held while the topic is published or removed
<topic>.removing         a removal whose live test is still owed
.inputs/<hash>/          what `rr read` saved, before there is a plan
"""

import json
import os
import re
import time
from pathlib import Path

DEFAULT_STATE_ROOT = Path.home() / ".rigor"
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def topic_slug(topic):
	"""One safe path component: a topic names state dirs, page files and URLs."""
	if not SLUG.fullmatch(topic):
		raise ValueError(f"topic {topic!r} is not a lowercase hyphenated slug")
	return topic


def _root(state_root=None):
	return Path(state_root).expanduser() if state_root else DEFAULT_STATE_ROOT


def publish_lock_file(state_root=None):
	"""The one publish lock, shared by every run."""
	return _root(state_root) / "publish.lock"


class Layout:
	def __init__(self, state_root, topic):
		self.state_root = _root(state_root)
		self.topic = topic_slug(topic)
		self.root = self.state_root / self.topic
		self.plan = self.root / "plan.json"
		self.run = self.root / "run.json"
		self.sources = self.root / "sources"
		self.site = self.root / "site"
		self.reread = self.root / "reread"
		self.published = self.root / "publish.json"
		# A slug holds no dot, so no topic's lock can be the publish lock.
		self.lock = self.state_root / f"{self.topic}.topic.lock"
		self.removing = self.state_root / f"{self.topic}.removing"

	def chapter(self, number):
		return self.root / f"ch{number}"

	@property
	def holds_run(self):
		"""Whether a run, or what a kill left of one, is here."""
		return any(p.exists() for p in (self.plan, self.run, self.sources, self.published)) or any(self.root.glob("ch[0-9]*"))

	@property
	def old_format(self):
		"""A run of the earlier design, which this code cannot go on with."""
		return (self.root / "run").exists()


def inputs_dir(state_root, key):
	return _root(state_root) / ".inputs" / key


def read_json(path, default=None):
	return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def write_json(path, value):
	_atomic_write(path, json.dumps(value, indent=1, ensure_ascii=False) + "\n")


def _atomic_write(path, data):
	"""`data`, text or bytes, takes the place of the file whole or not at all."""
	path.parent.mkdir(parents=True, exist_ok=True)
	tmp = path.with_name(f".{path.name}.{os.getpid()}.{time.monotonic_ns()}")
	tmp.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
	for attempt in range(20):
		try:
			tmp.replace(path)
			return
		except PermissionError:
			# Windows refuses to replace a file another thread is reading.
			if attempt == 19:
				tmp.unlink(missing_ok=True)
				raise
			time.sleep(0.05)

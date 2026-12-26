"""A run as files. A chapter's state is worked out afresh from the replies it holds: the first reply that
is missing or wanting is the next step. No record of progress exists that could disagree with the files.

For each chapter: research, source check, write, check, repair, recheck, then a reread of each item
that stands beside a removal, until the chapter holds still.
"""

import shutil
from concurrent.futures import ThreadPoolExecutor

from . import briefs, chapter, fetch, gate, replies, workspace

CRASH_LIMIT = 2
SOURCE_WORKERS = 8
# What an item breaks when only the evidence under it has moved since its verdict: it is judged again.
MOVED = ("exact-text", "words-in-quote")
# The page shows a failed source's reason in these words only: a tool's own error can hold paths and names.
RETRACTED, GONE = "it has been retracted", "it was gone when the page was published"
ABSENT, UNREAD = "the quote was not found on the page", "the page could not be read"


class Need(Exception):
	"""A helper's reply is the next thing to come."""

	def __init__(self, number, step, brief, reply, fix):
		super().__init__(f"chapter {number} needs {step}")
		self.number, self.step, self.role, self.brief, self.reply, self.fix = number, step, briefs.role_of(step), brief, reply, fix


class Stuck(Exception):
	"""The chapter cannot go on without the owner."""

	def __init__(self, number, step, why):
		super().__init__(f"chapter {number} is stuck at {step}: {why}")
		self.number, self.step, self.why = number, step, why


class Run:
	def __init__(self, layout, **reader):
		self.layout = layout
		self.plan = workspace.read_json(layout.plan)
		self.meta = workspace.read_json(layout.run)
		self.mode = self.plan["mode"]
		self.input = self.plan.get("input", "")
		local = [self.input] if self.input and fetch.kind_of(self.input) == "file" else []
		self.reader = fetch.Reader(layout.sources, launcher=self.meta.get("launcher"), local=local, **reader)
		self.context = gate.Context(self.mode, self.plan["rules"], self.input, self.plan["question"])

	def close(self):
		self.reader.close()

	@property
	def dropped_terms(self):
		return self.plan.get("dropped_terms", [])

	def terms_before(self, number):
		"""The terms the chapters ahead of this one explain."""
		out = []
		for entry in self.plan["chapters"]:
			if entry["id"] == number:
				break
			out += entry["terms"]
		return out

	def entry(self, number):
		found = next((c for c in self.plan["chapters"] if c["id"] == number), None)
		if found is None:
			raise ValueError(f"the plan has no chapter {number}")
		return found

	def input_text(self, entry):
		"""The saved text of the input, or of the chapter's section of it with its line numbers."""
		texts = self.reader.page(self.input).texts
		text = next(iter(texts.values()), "")
		if "lines" not in entry:
			return text
		first, last = entry["lines"]
		return "\n".join(f"{n}: {line}" for n, line in enumerate(text.splitlines(), 1) if first <= n <= last)

	def evaluate(self):
		"""Each chapter in plan order: (entry, the finished Chapter, or the Need or Stuck that holds it)."""
		out = []
		for entry in self.plan["chapters"]:
			ch = Chapter(self, entry)
			try:
				ch.evaluate()
			except (Need, Stuck) as waiting:
				out.append((entry, waiting))
			else:
				out.append((entry, ch))
		return out


class Chapter:
	def __init__(self, run, entry):
		self.run, self.entry, self.number = run, entry, entry["id"]
		self.dir = run.layout.chapter(self.number)
		self.facts, self.items, self.tree = {}, {}, {}
		self.marks, self.unexplained, self.kinds = {}, {}, {}
		self.order, self.seen = [], {}  # reading order; id -> (ids removed, terms dropped) when last judged
		self.removed = {}  # id -> (text, why)
		self.sided = set()  # items naming a claim a checker moved a quote of
		self.banned, self.unsettled, self.ignored = [], [], []
		self.answer = None
		self.content = []
		self.late = workspace.read_json(self.dir / "late.json", {"late": [], "known": []})
		self.counts = workspace.read_json(self.dir / "counts.json", {"crashes": {}, "crashed": 0, "retries": 0})

	@property
	def terms(self):
		return [t for t in self.entry["terms"] if t not in self.run.dropped_terms]

	def save_counts(self):
		workspace.write_json(self.dir / "counts.json", self.counts)

	def add_late(self, pairs):
		"""Take in the (url, quote) pairs publishing found gone: settling again removes what rested on them."""
		held = {(q["url"], q["quote"]) for fact in self.facts.values() for q in fact["quotes"]}
		if mine := [list(pair) for pair in pairs if pair in held]:
			self.late["late"].append(mine)
			workspace.write_json(self.dir / "late.json", self.late)

	# ---- replies

	def path(self, step, part="reply.json"):
		return self.dir / f"{step}.{part}"

	def crash(self, step):
		"""The helper of `step` is lost: its replacement fills the same place; a second loss holds the chapter."""
		self.counts["crashes"][step] = self.counts["crashes"].get(step, 0) + 1
		self.counts["crashed"] += 1
		self.path(step, "fix.md").unlink(missing_ok=True)
		self.save_counts()

	def stuck_if_crashed(self, step):
		if self.counts["crashes"].get(step, 0) >= CRASH_LIMIT:
			raise Stuck(self.number, step, f"its {briefs.role_of(step)} failed twice")

	def reply(self, step, problems_of, brief):
		"""The step's reply once it is whole; else write the brief, with the job `brief()` gives, and raise Need."""
		self.stuck_if_crashed(step)
		path, fix = self.path(step), self.path(step, "fix.md")
		if path.exists():
			try:
				value, problems = replies.load(path.read_bytes())
				problems = problems or problems_of(value)
			except Exception as exc:  # noqa: BLE001 - a reply of an unforeseen shape is a bad reply, not a dead run
				value, problems = None, [f"the reply holds a value of the wrong shape ({type(exc).__name__})"]
			if not problems:
				fix.unlink(missing_ok=True)
				self.ignored += [str(x) for x in value.get("ignored_instructions") or []]
				return value
			path.replace(self.path(step, "bad.json"))
			if fix.exists():
				self.crash(step)
				self.stuck_if_crashed(step)
			else:
				workspace._atomic_write(fix, f"The reply was not complete. Write it again, whole, to {path}. What is wrong:\n\n" + "".join(f"- {p}\n" for p in problems))
		text = briefs.build(self.run.plan, step, brief(), path)
		workspace._atomic_write(self.path(step, "brief.md"), text)
		raise Need(self.number, step, self.path(step, "brief.md"), path, fix if fix.exists() else None)

	def asked(self, step, fresh):
		"""What a step's brief asked for: as saved with the brief while a reply to it exists, else `fresh`."""
		saved = workspace.read_json(self.path(step, "asked.json"))
		return saved if saved and self.path(step).exists() else fresh

	def save_asked(self, step, value):
		workspace.write_json(self.path(step, "asked.json"), value)

	# ---- facts

	def merge(self, reply, keys):
		"""Add what a reply holds under `keys`; quotes for an id already held join that fact."""
		for key in keys:
			for new in replies.facts(reply, key)[0]:
				if held := self.facts.get(new["id"]):
					held["quotes"] += [q for q in new["quotes"] if (q["url"], q["quote"]) not in {(h["url"], h["quote"]) for h in held["quotes"]}]
				else:
					self.facts[new["id"]] = new

	def check_sources(self):
		"""Open every page, find each quote on it, look up each DOI, and mark what failed."""
		wanted = {}
		for fact in self.facts.values():
			for q in fact["quotes"]:
				if "found" not in q:
					wanted.setdefault(q["url"], []).append(q)

		def one(url):
			page = self.run.reader.read(url, [q["quote"] for q in wanted[url]])
			return page, self.run.reader.retracted(url)

		with ThreadPoolExecutor(SOURCE_WORKERS) as pool:
			for url, (page, retracted) in zip(wanted, list(pool.map(one, wanted))):
				for q in wanted[url]:
					found = page.locate(q["quote"])
					gone = [url, q["quote"]] in self.late["known"]
					q["found"] = bool(found) and not retracted and not gone
					q["locator"] = found[1] if found else ""
					q["machine"] = bool(page.record.get("machine"))
					q["why"] = f"DOI {retracted[0]} is retracted" if retracted else GONE if gone else "" if found else page.why()
					q["public"] = RETRACTED if retracted else GONE if gone else "" if found else ABSENT if page.read else UNREAD
					q["kind"] = self.kinds.get(url, q["kind"])
		self.drop_banned()

	def drop_banned(self):
		for fid, fact in list(self.facts.items()):
			if why := gate.banned_pick(fact, self.run.context):
				del self.facts[fid]
				self.banned.append(f"{fact['pick']}: {why}")

	def set_kinds(self, rows):
		for row in rows:
			self.kinds[row["url"]] = row["kind"]
			for fact in self.facts.values():
				for q in fact["quotes"]:
					if q["url"] == row["url"]:
						q["kind"] = row["kind"]

	# ---- items

	def shown(self):
		"""The items the page now shows, in reading order. A fact-check's items explain what was found."""
		out = {ref: self.items[ref] for ref in chapter.refs(self.tree)}
		if self.run.mode != "verify":
			return out
		return {ref: item._replace(box="explanation") for ref, item in out.items()}

	def signature(self, ref, shown):
		return gate.signature(shown.get(ref, self.items[ref]), self.facts, self.run.context)

	def outdated(self):
		"""The shown items whose text or evidence is no longer what their verdict was given on."""
		shown = self.shown()
		return {ref for ref in shown if ref in self.marks and self.marks[ref]["signature"] != self.signature(ref, shown)}

	def view(self):
		plan = self.run.plan
		texts = [plan["title"], plan["subject"], plan["question"], *(x for c in plan["chapters"] for x in (c["title"], c["covers"], *c["terms"]))]
		words = {w for t in texts for w in gate.number_words(t)}
		return gate.View(self.run.context, self.shown(), self.facts, self.marks, self.unexplained, words)

	def violations(self, **when):
		return gate.violations(self.view(), **when)

	def remove(self, ids, why):
		if ids:
			self.tree, gone = chapter.prune(self.tree, set(ids))
			for ref in gone:
				self.removed.setdefault(ref, (self.items[ref].text, why.get(ref) or ["it rested on a removed item"]))

	def moved_by(self, ref):
		"""What the repair leaves `ref` to break and be judged again: its evidence moved under its verdict."""
		return MOVED if ref in self.sided else ("exact-text",)

	def remove_failing(self, keep=None):
		"""Take out every item that fails, the repair being over, until the rest pass; return those left to
		judge again. `keep`: item id -> the rules it may fail and stay."""
		while True:
			bad = self.violations(repaired=True)
			out = {ref for ref, why in bad.items() if not all(w.startswith(keep(ref)) for w in why)} if keep else set(bad)
			if not out:
				return set(bad)
			self.remove(out, bad)

	# ---- a fact-check's claims

	def hide_unlisted(self):
		"""A fact-check shows an explanation only under a claim it lists."""
		if self.run.mode == "verify":
			hidden = {ref for cid, refs in self.tree["body"].items() if gate.verdict(self.facts[cid], self.run.context) not in gate.LISTED for ref in refs}
			self.tree = chapter.prune(self.tree, hidden)[0]

	def to_confirm(self):
		"""Quote id -> quote, to be checked for its side: all that count for a claim the page would list,
		once one of them has not been."""
		out = {}
		if self.run.mode != "verify":
			return out
		for cid, fact in self.facts.items():
			if fact.get("claim") and gate.verdict(fact, self.run.context) in gate.LISTED:
				counted = [q for stance in gate.STANCES for q in gate.counting(fact, stance, self.run.context)]
				quotes = {f"{cid}.{n}": q for n, q in enumerate(fact["quotes"], 1) if q in counted}
				if not all(q.get("confirmed") for q in quotes.values()):
					out.update(quotes)
		return out

	def quote(self, qid):
		cid, n = qid.rsplit(".", 1)
		return self.facts[cid]["quotes"][int(n) - 1]

	# ---- the steps

	def evaluate(self):
		mode = self.run.mode
		research = self.reply("research", lambda r: replies.research(r, mode), self.brief_research)
		self.merge(research, ("claims", "facts") if mode == "verify" else ("facts",))
		if not self.facts:
			raise Stuck(self.number, "research", "research found no facts")
		self.unsettled = [str(x) for x in research.get("unsettled") or []]
		skipped = research.get("skipped")
		self.skipped = skipped if isinstance(skipped, int) else 0
		self.check_sources()
		claims = [fid for fid, fact in self.facts.items() if fact.get("claim")]
		written = self.reply("write", lambda r: replies.write(r, mode, self.terms, claims=claims, held=self.statements()), self.brief_write)
		self.merge(written, ("facts",))
		self.check_sources()
		built = chapter.build(written["chapter"], mode, claims=claims)[0]
		self.items, self.tree = built.items, built.tree
		self.answer = built.tree["answer"]
		self.content = [] if mode == "verify" else chapter.content(built)
		self.hide_unlisted()
		self.order = list(chapter.refs(self.tree))

		missing = self.judge("check", self.order)
		known = {gate.normalize_text(f["statement"]) for f in self.facts.values()}
		missing = [m for m in missing if mode == "verify" and gate.normalize_text(m) not in known]
		# Evidence a checker moved, by a source's kind or a quote's side, is asked about again, not repaired.
		failed = {ref: why for ref, why in self.violations().items() if not all(w.startswith(self.moved_by(ref)) for w in why)}
		if failed or missing:
			self.repair(failed, missing)
		self.settle()

	def statements(self):
		return {fid: fact["statement"] for fid, fact in self.facts.items()}

	def judge(self, step, ids):
		"""One pass of the checker over `ids`; returns the claims it found missing."""
		shown = self.shown()
		fresh = {"items": {ref: self.signature(ref, shown) for ref in ids}, "removed": sorted(self.removed), "dropped": self.run.dropped_terms, "confirm": list(self.to_confirm())}
		asked = self.asked(step, fresh)
		target = {ref: shown.get(ref, self.items[ref]) for ref in asked["items"] if ref in self.items}

		confirm = {qid: self.quote(qid) for qid in asked.get("confirm", [])}

		def brief():
			self.save_asked(step, fresh)
			return self.checker_job(list(target), confirm)

		reply = self.reply(step, lambda r: replies.verdicts(r, target, self.facts, self.run.context, list(confirm)), brief)
		for row in reply["verdicts"]:
			if row["item"] in target:
				self.marks[row["item"]] = {"verdict": row["verdict"], "words": str(row.get("words") or ""), "says_who": row.get("says_who") is True, "signature": asked["items"][row["item"]]}
		self.set_kinds(reply.get("kinds") or [])
		# A quote that takes neither side counts for nothing from here on.
		takes = {row["id"]: row["takes"] for row in reply.get("wrong_sides") or []}
		for qid, q in confirm.items():
			q["stance"], q["confirmed"] = takes.get(qid, q["stance"]), True
		moved = {qid.rsplit(".", 1)[0] for qid in takes}
		self.sided |= {ref for ref, item in self.items.items() if moved & set(item.facts)}
		self.hide_unlisted()
		for ref in target:
			self.unexplained.pop(ref, None)
			self.seen[ref] = (set(asked["removed"]), set(asked["dropped"]))
		for row in reply.get("terms") or []:
			if row["item"] in target:
				self.unexplained.setdefault(row["item"], []).append(row["term"])
		return reply.get("missing") or []

	def repair(self, failed, missing):
		"""One repair of the failed items and missing claims, then the checker once more on what changed."""
		asked = self.asked("repair", {"failed": sorted(failed, key=self.order.index), "missing": missing})

		def brief():
			self.save_asked("repair", asked)
			return self.repair_job(failed, missing)

		reply = self.reply("repair", lambda r: replies.repair(r, asked["failed"], asked["missing"], held=self.statements()), brief)
		held = set(self.facts)
		self.merge(reply, ("claims", "facts"))
		self.check_sources()
		changed, nulls = [], []
		for ref in asked["failed"]:
			new = reply["items"][ref]
			if new is None:
				nulls.append(ref)
				continue
			new = {"text": new} if isinstance(new, str) else new
			old = self.items[ref]
			self.items[ref] = old._replace(text=str(new["text"]).strip(), facts=list(new.get("facts", [])), attributed=bool(new.get("attributed")), explains=str(new.get("explains") or old.explains))
			self.marks.pop(ref, None)
			self.unexplained.pop(ref, None)
			changed.append(ref)
		# A claim the checker found missing brings its explanation with it.
		for cid, entries in (reply.get("explanations") or {}).items():
			if cid in held or cid not in self.facts or gate.verdict(self.facts[cid], self.run.context) not in gate.LISTED:
				continue
			built = chapter.Built("verify")
			built.items = self.items
			refs = built.many(entries, f"explanation of {cid}", section=cid)
			refs = [ref for ref in refs if ref]
			if refs:
				self.tree["body"][cid] = refs
				self.order += refs
				changed += refs
		self.remove(nulls, failed)
		# The repair's quotes change the evidence under items it did not rewrite: they are judged again too.
		if again := sorted({*changed, *self.outdated()} & set(chapter.refs(self.tree)), key=self.order.index):
			self.judge("recheck", again)
		self.remove_failing(keep=self.moved_by)

	def neighbours_to_judge(self):
		"""The items a removal or a dropped term has changed the sense of since they were judged."""
		shown = list(self.shown())
		need = set()
		previous = -1
		places = [self.order.index(ref) for ref in shown]
		for index, ref in enumerate(shown):
			following = places[index + 1] if index + 1 < len(shown) else len(self.order)
			beside = {r for r in self.order[previous + 1 : following] if r in self.removed}
			removed, dropped = self.seen.get(ref, (set(), set()))
			new_terms = [t for t in self.run.dropped_terms if t not in dropped and gate.normalize_text(t) in gate.normalize_text(self.items[ref].text)]
			if beside - removed or new_terms:
				need.add(ref)
			previous = places[index]
		return need

	def lose(self, batch):
		for url, quote in batch:
			for fact in self.facts.values():
				for q in fact["quotes"]:
					if q["url"] == url and q["quote"] == quote:
						q.update(found=False, why=GONE, public=GONE)

	def settle(self):
		"""Reread what a removal or changed evidence has touched until it holds still, taking in what
		publishing found gone."""
		late, number = list(self.late["late"]), 1
		while True:
			# After every cut: no reread is asked for a chapter that has lost what it cannot lose.
			if lost := gate.losses(gate.Whole(self.run.mode, self.shown(), self.answer, self.terms, self.content)):
				raise Stuck(self.number, "repair", f"it loses {', '.join(lost)}")
			if (need := self.neighbours_to_judge() | self.outdated()) or self.to_confirm():
				self.judge(f"reread{number}", sorted(need, key=self.order.index))
				number += 1
			elif late:
				self.lose(late.pop(0))
			else:
				before = len(self.removed)
				self.remove_failing()
				if len(self.removed) == before:
					return
				continue
			# An item that fails only because its evidence moved is asked about again, not removed.
			self.remove_failing(keep=lambda _ref: MOVED)

	# ---- briefs

	def job(self, **extra):
		plan, entry = self.run.plan, self.entry
		out = {"topic": plan["topic"], "mode": plan["mode"], "question": plan["question"], "chapter": {k: entry[k] for k in ("title", "covers") if k in entry}}
		out["chapter"]["terms_to_explain"] = self.terms
		out["other_chapters"] = [c["title"] for c in plan["chapters"] if c["id"] != self.number]
		out["terms_explained_earlier"] = self.run.terms_before(self.number)
		if self.run.input:
			out["the_owner's_source"] = {"url": self.run.input}
			if self.run.mode == "verify":
				out["source_section"] = self.run.input_text(entry)
			else:
				page = self.run.reader.page(self.run.input)
				out["the_owner's_source"]["saved_text"] = [str(self.run.layout.sources / s["file"]) for s in page.record["routes"].values() if s["ok"]][:1]
		return {**out, **extra}

	def passage(self, q):
		texts = self.run.reader.page(q["url"]).texts.values()
		return next(filter(None, (briefs.passage(t, q["quote"]) for t in texts)), "")

	def fact_rows(self, ids=None, *, passages=False):
		rows = {}
		for fid, fact in self.facts.items():
			if ids is not None and fid not in ids:
				continue
			quotes = []
			for q in fact["quotes"]:
				row = {k: q[k] for k in ("quote", "url", "publisher", "kind", "stance", "link") if k in q}
				if passages:
					if not q["found"]:
						continue
					row["passage"] = self.passage(q)
				else:
					row["found"] = q["found"]
					if not q["found"]:
						row["failed"] = q["why"]
				quotes.append(row)
			rows[fid] = {"statement": fact["statement"], "verdict": gate.verdict(fact, self.run.context), "quotes": quotes}
			rows[fid].update({k: fact[k] for k in ("claim", "at", "pick", "length") if k in fact})
		return rows

	def brief_research(self):
		return self.job()

	def search_targets(self):
		"""What the second look searches for; nothing listed means it does not search."""
		out = [f"look again, research did not settle this: {gap}" for gap in self.unsettled]
		for fid, fact in self.facts.items():
			out += [f"find a quote that holds for {fid}: one failed ({q['why']})" for q in fact["quotes"] if not q["found"]]
			verdict = gate.verdict(fact, self.run.context)
			if verdict == "disputed":
				out.append(f"find what settles {fid}: sources disagree")
			elif not any(q["kind"] in gate.T1 and q["found"] for q in fact["quotes"]):
				out.append(f"find a primary source for {fid}")
		return out

	def brief_write(self):
		page = self.run.mode not in ("learn", "verify") and self.run.plan["chapters"][0]["id"] == self.number
		extra = {"search": self.search_targets() or "nothing: do not search", "facts": self.fact_rows()}
		if self.run.mode != "verify":
			extra["layouts_offered"] = list(chapter.LAYOUTS[self.run.mode])
			if page and len(self.run.plan["chapters"]) > 1:
				extra["note"] = "This chapter is a section of one page, and its answer opens the page."
		if self.banned:
			extra["picks_dropped_by_the_bans"] = sorted(set(self.banned))
		return self.job(**extra)

	def item_row(self, ref, item):
		row = {"id": ref, "text": item.text, "facts": item.facts}
		row.update({k: v for k, v in (("label", item.label), ("box", item.box), ("attributed", item.attributed)) if v})
		return row

	def checked_row(self, ref, item):
		"""An item as its checker takes it, with the quotes to copy from."""
		row = self.item_row(ref, item)
		return {**row, "words_from": gate.sides(item, self.facts, self.run.context)} if item.facts else row

	def claim_rows(self, confirm):
		"""The claims of the quotes to confirm, each with those quotes and the side each is given."""
		rows = {}
		for qid, q in confirm.items():
			cid = qid.rsplit(".", 1)[0]
			row = rows.setdefault(cid, {"claim": self.facts[cid]["statement"], "quotes": []})
			row["quotes"].append({"id": qid, "quote": q["quote"], "url": q["url"], "stance": q["stance"], "passage": self.passage(q)})
		return rows

	def checker_job(self, ids, confirm):
		shown = self.shown()
		used = {f for ref in ids for f in self.items[ref].facts}
		extra = {
			"terms_explained_earlier": [t for t in self.run.terms_before(self.number) if t not in self.run.dropped_terms],
			"items": [self.checked_row(ref, shown.get(ref, self.items[ref])) for ref in ids],
			"facts": self.fact_rows(used, passages=True),
			"page": [{"id": ref, "text": item.text} for ref, item in shown.items()],
		}
		if self.run.mode == "verify":
			extra["claim_list"] = [f["statement"] for f in self.facts.values() if f.get("claim")]
		if confirm:
			extra["claims_to_confirm"] = self.claim_rows(confirm)
		job = self.job(**extra)
		job.pop("other_chapters")
		job.get("the_owner's_source", {}).pop("saved_text", None)
		return job

	def repair_job(self, failed, missing):
		shown = self.shown()
		return self.job(
			failed=[{**self.item_row(ref, shown[ref]), "why": why} for ref, why in failed.items() if ref in shown],
			missing_claims=missing,
			facts=self.fact_rows(),
			page=[{"id": ref, "text": item.text} for ref, item in shown.items()],
		)


# ---------------------------------------------------------------- what the owner or the agent tells a held run


def report_crash(run, number, step):
	"""The helper of `step` crashed, or is gone. Naming the step keeps a late report off the next helper."""
	ch = Chapter(run, run.entry(number))
	try:
		ch.evaluate()
	except Need as need:
		if need.step != step:
			raise ValueError(f"chapter {number} waits for {need.step}, not {step}: that reply arrived, so no crash is counted") from None
		ch.crash(step)
		return
	except Stuck:
		return
	raise ValueError(f"chapter {number} waits for no helper")


def retry(run, number):
	"""Start a stuck chapter again at the step that failed."""
	ch = Chapter(run, run.entry(number))
	try:
		ch.evaluate()
	except Stuck as stuck:
		step = stuck.step
	except Need:
		step = None
	else:
		step = None
	if step is None:
		raise ValueError(f"chapter {number} is not stuck")
	if ch.counts["crashes"].pop(step, 0) < CRASH_LIMIT:
		if step == "research":
			ch.path(step).unlink(missing_ok=True)
		else:
			# It lost what it cannot lose after removals: repair again, with what publishing found gone as failures.
			for path in [*ch.dir.glob("repair.*"), *ch.dir.glob("recheck.*"), *ch.dir.glob("reread*")]:
				path.unlink()
			ch.late = {"late": [], "known": ch.late["known"] + [pair for batch in ch.late["late"] for pair in batch]}
			workspace.write_json(ch.dir / "late.json", ch.late)
	ch.path(step, "fix.md").unlink(missing_ok=True)
	ch.counts["retries"] += 1
	ch.save_counts()
	urls = {q["url"] for fact in ch.facts.values() for q in fact["quotes"]}
	run.reader.forget_failures(urls)


def drop_chapter(run, number):
	entry = run.entry(number)
	if len(run.plan["chapters"]) == 1:
		raise ValueError("the plan has one chapter: dropping it leaves nothing to publish")
	run.plan["chapters"].remove(entry)
	kept = {term for c in run.plan["chapters"] for term in c["terms"]}
	run.plan["dropped_terms"] = sorted({*run.dropped_terms, *(t for t in entry["terms"] if t not in kept)})
	workspace.write_json(run.layout.plan, run.plan)
	shutil.rmtree(run.layout.chapter(number), ignore_errors=True)


def drop_term(run, term):
	holders = [c for c in run.plan["chapters"] if term in c["terms"]]
	if not holders:
		raise ValueError(f"no chapter is to explain the term {term!r}")
	for entry in holders:
		entry["terms"].remove(term)
	run.plan["dropped_terms"] = sorted({*run.dropped_terms, term})
	workspace.write_json(run.layout.plan, run.plan)

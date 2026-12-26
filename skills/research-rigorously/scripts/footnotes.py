import html
import re

BACK = "&#8617;"


def esc(value):
	return html.escape(str(value), quote=True)


def safe_url(url):
	return url if re.match(r"https?://", url) else None


class Notes:
	def __init__(self, sources):
		self.sources = sources
		self.keys = []
		self.uses = {}

	def cite(self, sid, locator=""):
		if sid not in self.sources:
			return ""
		key = (sid, locator)
		if key not in self.uses:
			self.keys.append(key)
			self.uses[key] = 0
		self.uses[key] += 1
		n, k = self.keys.index(key) + 1, self.uses[key]
		ref = f"fnref-{n}" if k == 1 else f"fnref-{n}-{k}"
		return f'<sup class="fn"><a href="#fn-{n}" id="{ref}">{n}</a></sup>'

	def cite_all(self, pairs):
		return "".join(self.cite(sid, loc) for sid, loc in pairs)

	def render(self):
		if not self.keys:
			return ""
		items = []
		for n, (sid, loc) in enumerate(self.keys, 1):
			s = self.sources[sid]
			where = f", {esc(loc)}" if loc else ""
			url = safe_url(s["url"])
			link = f' <a href="{esc(url)}">{esc(url)}</a>' if url else f" {esc(s['url'])}"
			backs = "".join(f'<a class="back" href="#fnref-{n}{"" if k == 1 else f"-{k}"}" aria-label="Back to text">{BACK}</a>' for k in range(1, self.uses[(sid, loc)] + 1))
			items.append(f'<li id="fn-{n}" data-source="{esc(sid)}">{esc(s["publisher"])}{where}.{link} {backs}</li>')
		return f'<section class="notes" aria-labelledby="notes-h"><h2 id="notes-h">Notes</h2><ol class="footnotes">{"".join(items)}</ol></section>'

"""`rr live-test`: the readers on real pages, each reported by name.

It spends paid Exa and Tavily reads, so it never runs in CI or in the selfcheck, which passes fakes.
"""

import tempfile

from . import fetch

# Each page with words it is known to hold. The site refuses a plain fetch, so only a vendor reads it.
REFUSED = ("https://stackoverflow.com/questions/11227809/why-is-processing-a-sorted-array-faster-than-processing-an-unsorted-array", "Why is processing a sorted array faster than processing an unsorted array")
PDF = ("https://arxiv.org/pdf/1706.03762", "We propose a new simple network architecture, the Transformer")
# A 19 s video. YouTube can caption any video later, so its captions are ignored here.
VIDEO = ("https://www.youtube.com/watch?v=jNQXAC9IVRw", "elephants")


class _Uncaptioned(fetch.Reader):
	def video_info(self, url):
		return {k: v for k, v in super().video_info(url).items() if k not in ("subtitles", "automatic_captions")}


def _refused(page):
	if page.record["routes"].get("direct", {}).get("ok"):
		return "the page was not refused: the plain fetch read it"
	return "" if page.locate(REFUSED[1]) else page.why()


def _pdf(page):
	return "" if page.record["kind"] == "pdf" and page.locate(PDF[1]) else page.why()


def _video(page):
	return "" if page.record.get("machine") and page.locate(VIDEO[1]) else page.why()


CASES = (("a refused page", REFUSED[0], [REFUSED[1]], _refused), ("a PDF", PDF[0], [PDF[1]], _pdf), ("a video by its sound", VIDEO[0], [VIDEO[1]], _video))


def main(launcher, **reader):
	failed = 0
	for name, source, quotes, problem in CASES:
		with tempfile.TemporaryDirectory(prefix="rr-live-", ignore_cleanup_errors=True) as store:
			handle = _Uncaptioned(store, launcher=launcher, **reader)
			try:
				page = handle.read(source, quotes)
				why = problem(page)
				said = why or f"read by {', '.join(page.texts)}"
			except fetch.SetupError as exc:
				why = said = str(exc)
			finally:
				handle.close()
		failed += bool(why)
		print(f"{'FAIL' if why else 'PASS'} {name}: {source}: {said}")
	return 1 if failed else 0

"""`rr live-test`: the readers on real pages, each reported by name.

It spends paid Exa and Tavily reads, so it never runs in CI or in the selfcheck, which passes fakes.
"""

import tempfile

from . import fetch

# Each page with words it is known to hold. The site refuses a plain fetch, so only a vendor reads it.
REFUSED = ("https://stackoverflow.com/questions/11227809/why-is-processing-a-sorted-array-faster-than-processing-an-unsorted-array", "Why is processing a sorted array faster than processing an unsorted array")
PDF = ("https://arxiv.org/pdf/1706.03762", "We propose a new simple network architecture, the Transformer")
# A 38 s spoken reading that carries no captions of either sort.
VIDEO = "https://www.youtube.com/watch?v=1-l3ISmKLBM"


def _refused(page):
	if page.record["routes"].get("direct", {}).get("ok"):
		return "the page was not refused: the plain fetch read it"
	return "" if page.locate(REFUSED[1]) else page.why()


def _pdf(page):
	return "" if page.record["kind"] == "pdf" and page.locate(PDF[1]) else page.why()


def _video(page):
	if page.read and not page.record.get("machine"):
		return "the video has captions: the audio was not written out"
	return "" if page.read else page.why()


CASES = (("a refused page", REFUSED[0], [REFUSED[1]], _refused), ("a PDF", PDF[0], [PDF[1]], _pdf), ("a video without captions", VIDEO, [], _video))


def main(launcher, **reader):
	failed = 0
	for name, source, quotes, problem in CASES:
		with tempfile.TemporaryDirectory(prefix="rr-live-", ignore_cleanup_errors=True) as store:
			handle = fetch.Reader(store, launcher=launcher, **reader)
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

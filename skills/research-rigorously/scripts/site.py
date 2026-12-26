import html
import re
from pathlib import Path

from . import footnotes, render

ROOT = Path(__file__).resolve().parent.parent
THEME_FILES = ("lesson.css", "shell.js")
NOT_COURSES = {"assets", "answers", "node_modules"}
H1 = re.compile(r"(?s)<h1[^>]*>(.*?)</h1>")
TAGS = re.compile(r"<[^>]+>")
LESSON_FILE = re.compile(r"^(\d+)-ch(\d+)-.+\.html$")


def lf(data):
	return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def write_text(path, text):
	data = lf(text.encode("utf-8"))
	if path.exists() and lf(path.read_bytes()) == data:
		return False
	path.parent.mkdir(parents=True, exist_ok=True)
	path.write_bytes(data)
	return True


def sync_assets(site_root, main_root):
	"""Stage the theme files the site clone lacks; the ones it has are the site's own."""
	src = ROOT / "assets"
	changed = []
	for name in THEME_FILES:
		if (main_root / "assets" / name).exists():
			continue
		dst = site_root / "assets" / name
		data = lf((src / name).read_bytes())
		if dst.exists() and lf(dst.read_bytes()) == data:
			continue
		dst.parent.mkdir(parents=True, exist_ok=True)
		dst.write_bytes(data)
		changed.append(name)
	return changed


def is_course(folder):
	return (folder / "index.html").is_file() and (folder / "lessons").is_dir()


def reserved(site_root, topic):
	"""Why `topic` cannot name a run's pages in the clone, or empty."""
	if topic in NOT_COURSES:
		return f"{topic!r} is a folder the site keeps for itself: use another topic name"
	folder = site_root / topic
	if folder.is_file() or (not is_course(folder) and any(p.is_file() for p in folder.rglob("*"))):
		return f"{folder} exists and is not a course: use another topic name"
	return ""


def lesson_filename(lesson):
	n = int(lesson["chapter"])
	return f"{n:02d}-ch{n}-{render.slug(lesson['title'])[:60].strip('-')}.html"


def lesson_path(site_root, lesson):
	return site_root / lesson["topic"] / "lessons" / lesson_filename(lesson)


def verify_path(site_root, topic, date):
	return site_root / "answers" / f"verify-{topic}-{date}.html"


def _h1(path):
	m = H1.search(path.read_text(encoding="utf-8", errors="replace"))
	return html.unescape(TAGS.sub("", m.group(1))).strip() if m else None


def _chapter_rows(topic_dir):
	return [(int(m.group(2)), _h1(f) or f.stem, f.name) for f in sorted((topic_dir / "lessons").glob("*.html")) if (m := LESSON_FILE.match(f.name))]


KINDS = ("narrative", "explainer")

SINGLE_MODES = ("rules", "answer", "recommend")
# The site's formatter may have broken the tag over several lines.
COURSE_KIND_META = re.compile(r'<meta\s+name="course-kind"\s+content="([^"]*)"')


def read_course_kind(topic_dir):
	try:
		text = (topic_dir / "index.html").read_text(encoding="utf-8")
	except OSError:
		return None
	m = COURSE_KIND_META.search(text)
	return html.unescape(m.group(1)) if m else None


def write_topic_index(site_root, topic, title, kind, subject, record, claims_doc):
	topic_dir = site_root / topic
	index = topic_dir / "index.html"
	kind = kind or "explainer"
	if kind not in KINDS:
		raise ValueError(f"course kind must be one of {KINDS}, got {kind!r}")
	head_extra = f'<meta name="course-kind" content="{kind}">\n'
	if subject:
		head_extra += f'<meta name="subject" content="{footnotes.esc(subject)}">\n'
	head_extra += render.record_meta(record, claims_doc)
	rows = "".join(f'<tr id="ch{n}"><td>{n}</td><td><a href="lessons/{footnotes.esc(href)}">{footnotes.esc(name)}</a></td></tr>' for n, name, href in _chapter_rows(topic_dir))
	body = f'<h1>{footnotes.esc(title)}</h1>\n<table class="hub-table numbered"><tr><th>#</th><th>Title</th></tr>{rows}</table>'
	page = render.page_shell(
		title,
		body,
		asset_prefix="../",
		head_extra=head_extra,
	)
	write_text(index, page)
	return index


def write_lesson(site_root, lesson, claims_doc, sources_doc, *, topic_title, kind=None, record=None):
	path = lesson_path(site_root, lesson)
	page = render.render_lesson(
		lesson,
		claims_doc,
		sources_doc,
		asset_prefix="../../",
		nav=[("Index", "../index.html")],
		record=record,
	)
	write_text(path, page)
	write_topic_index(site_root, lesson["topic"], topic_title, kind, lesson["subject"], record, claims_doc)
	return path


def single_path(site_root, mode, topic):
	return site_root / "answers" / f"{mode}-{topic}.html"


def write_single(site_root, lesson, claims_doc, sources_doc, *, record=None):
	path = single_path(site_root, lesson["mode"], lesson["topic"])
	page = render.render_lesson(
		lesson,
		claims_doc,
		sources_doc,
		asset_prefix="../",
		nav=[("Home", "../index.html")],
		record=record,
	)
	write_text(path, page)
	return path


def write_verify(site_root, claims_doc, sources_doc, meta, parts, *, record=None):
	path = verify_path(site_root, meta["slug"], meta["date"])
	write_text(path, render.render_verify(claims_doc, sources_doc, meta, parts, asset_prefix="../", record=record))
	return path

"""Scan a complaint letter for leftovers, then render <letter>.pdf beside it.

Needs: uv pip install reportlab
Usage: uv run build_letter.py <letter.md> [police]
Exit 1 and no PDF if any check fails. The second argument `police` skips the threat check,
because a letter to the police or a Magistrate states an offence and carries no threat.
The PDF step runs on Windows only: it loads the Nirmala fonts from the Windows fonts folder.
Change `checks`, references/letter-template.md and tests/run_tests.py together: the template's example must pass the scan."""

import re
import sys
from pathlib import Path

# A pipe on Windows is cp1252, which cannot print a quoted ₹ or Devanagari.
sys.stdout.reconfigure(encoding="utf-8")
if len(sys.argv) < 2:
	sys.exit("usage: build_letter.py <letter.md> [police]")
src = Path(sys.argv[1])
if not src.is_file():
	sys.exit(f"not a file: {src}")
text = src.read_text(encoding="utf-8")

# A threat is a stated intention, or a named destination, that puts the company's liberty or reputation at stake.
# Naming the appellate authority, the regulator, an ombudsman or the Consumer Commission is a reservation, not a threat.
THREAT = (
	r"or else|else i will"
	r"|\b(?:will|shall) (?:be (?:forced|constrained|left) (?:to|with no option but to) )?(?:file|lodge|register|approach|go to|visit|complain to|report|take|name|expose)\b.{0,40}?\b(?:fir|police|cyber ?crime|criminal)\b"
	r"|\b(?:approach|complain to|report (?:this|you|the matter) to|take (?:this|the matter|it) to) (?:the )?(?:police|cyber ?crime cell)"
	r"|criminal (?:case|action|proceedings?|complaint|defamation) (?:against|will|is)"
	r"|\bjail\b|\barrest|put you (?:in|behind)|ruin|expose you|go public|name and shame|social media"
	r"|\b(?:to|in) (?:the )?(?:media|press)\b"
)
MOBILE = r"(?<!\d)(\+91[ -]?)?[6-9]\d{9}(?!\d)"
checks = {
	"bracket or brace field": r"\[[^\]]*\]|\{[^}]*\}|<[^>]+>",
	"blank line or fill-in": r"_{3,}|\.{3,}|\bXX+\b|\bTBD\b|\bTODO\b|lorem ipsum|\bN/A\b|\band so on\b",
	"AI notice": r"as an ai\b|language model|\b(?:generated|written|drafted) (?:by|with|using)\b|\bai[- ]generated\b|\bclaude\b|\bchatgpt\b|\bopenai\b|not legal advice|\bdisclaimer\b",
	"table or link": r"\||\]\(|https?://\S+\)\]",
}
if "police" not in sys.argv[2:]:
	checks["threat wording"] = THREAT
problems = [f"{label}: {m.group(0)!r} at line {text[: m.start()].count(chr(10)) + 1}" for label, pat in checks.items() for m in re.finditer(pat, text, re.I)]
for pat, msg in (
	(r"\b\d{1,2} (January|February|March|April|May|June|July|August|September|October|November|December) 20\d\d\b", "no full date like 2 December 2026"),
	(r"[\w.+-]+@[\w-]+\.[\w.]+", "no email address"),
):
	if not re.search(pat, text):
		problems.append(msg)
# A mobile sits on the same line as an email address (the sender block and the sign-off both do this).
# A ten-digit account, customer or reference number does not count, whichever line it is on.
LABELLED = r"(?:account|a/c|number|no\.?|reference|ref\.?|id|customer)\s*[:#]?\s*$"
if not any(not re.search(LABELLED, line[max(0, m.start() - 25) : m.start()], re.I) for line in text.splitlines() if "@" in line for m in re.finditer(MOBILE, line)):
	problems.append("no 10-digit mobile number on the same line as the email address")
if problems:
	print("\n".join(problems))
	sys.exit(1)

fonts = Path("C:/Windows/Fonts")
# Older Windows has one file per weight; newer Windows packs regular (0) and bold (1) into one collection.
if (fonts / "Nirmala.ttc").is_file():
	regular, bold = ("Nirmala.ttc", 0), ("Nirmala.ttc", 1)
else:
	regular, bold = ("Nirmala.ttf", 0), ("NirmalaB.ttf", 0)
if not all((fonts / name).is_file() for name, _ in (regular, bold)):
	sys.exit("Nirmala fonts not found in C:/Windows/Fonts; the PDF step runs on Windows with the Nirmala fonts installed")

from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

for alias, (name, index) in (("Body", regular), ("BodyB", bold)):
	pdfmetrics.registerFont(TTFont(alias, str(fonts / name), subfontIndex=index))
pdfmetrics.registerFontFamily("Body", normal="Body", bold="BodyB", italic="Body", boldItalic="BodyB")
body = ParagraphStyle("b", fontName="Body", fontSize=10.5, leading=15, alignment=TA_JUSTIFY, spaceAfter=6)
indent = ParagraphStyle("i", parent=body, leftIndent=14)
head = ParagraphStyle("h", parent=body, fontName="BodyB", alignment=0, spaceBefore=6)


def md(s):
	s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
	return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s).replace("\n", "<br/>")


story = []
for block in re.split(r"\n\s*\n", text.strip()):
	first = block.lstrip()
	if first.startswith("#"):
		story.append(Paragraph(md(first.lstrip("# ").strip()), head))
	elif re.match(r"(\d+[.)]|-|\*) ", first):
		story += [Paragraph(md(item), indent) for item in re.split(r"\n(?=(?:\d+[.)]|-|\*) )", first)]
	else:
		story.append(Paragraph(md(block.strip()), body))
SimpleDocTemplate(str(src.with_suffix(".pdf")), pagesize=A4, leftMargin=22 * mm, rightMargin=22 * mm, topMargin=20 * mm, bottomMargin=20 * mm, title=src.stem).build(story)
print(f"ok {src.with_suffix('.pdf')}")

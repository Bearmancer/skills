"""Scan a complaint letter for leftovers, then render <letter>.pdf beside it.
Needs: uv pip install reportlab
Usage: uv run build_letter.py <letter.md> [police]
Exit 1 and no PDF if any check fails. Second arg `police` skips the threat check (letters to police or a Magistrate)."""
import re
import sys
from pathlib import Path

from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

src = Path(sys.argv[1])
text = src.read_text(encoding="utf-8")
police = "police" in sys.argv[2:]

LEFTOVERS = {
    "bracket or brace field": r"\[[^\]]*\]|\{[^}]*\}|<[^>]+>",
    "blank line or fill-in": r"_{3,}|\.{4,}|\bXX+\b|\bTBD\b|\bTODO\b|lorem ipsum|\bN/A\b",
    "AI notice": r"as an ai\b|language model|\bgenerated (by|with)\b|\bclaude\b|\bchatgpt\b|\bopenai\b|not legal advice|\bdisclaimer\b|\bAI\b",
    "table or link": r"\||\]\(|https?://\S+\)\]",
}
THREATS = r"or else|will (file|lodge|register) (an? )?(fir|criminal|police)|criminal (case|action|proceedings?) (against|will)|\bjail\b|\barrest|put you (in|behind)|ruin|expose you|go public"
problems = [f"{label}: {m.group(0)!r} at line {text[:m.start()].count(chr(10)) + 1}" for label, pat in LEFTOVERS.items() for m in re.finditer(pat, text, re.I)]
if not police:
    problems += [f"threat wording: {m.group(0)!r} at line {text[:m.start()].count(chr(10)) + 1}" for m in re.finditer(THREATS, text, re.I)]
if not re.search(r"\b\d{1,2} (January|February|March|April|May|June|July|August|September|October|November|December) 20\d\d\b", text):
    problems.append("no full date like 2 December 2026")
if not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text):
    problems.append("no email address")
if not re.search(r"(?<!\d)(\+91[ -]?)?[6-9]\d{9}(?!\d)", text):
    problems.append("no 10-digit mobile number")
if problems:
    print("\n".join(problems))
    sys.exit(1)

fonts = Path("C:/Windows/Fonts")
pdfmetrics.registerFont(TTFont("Body", str(fonts / "Nirmala.ttf")))
pdfmetrics.registerFont(TTFont("BodyB", str(fonts / "NirmalaB.ttf")))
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

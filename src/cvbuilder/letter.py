"""Cover letter builder: a plain, formal one-page business letter.

Layout: sender block, date, recipient block, salutation, a bold underlined subject line,
justified body paragraphs and a sign-off. Calibri 11pt on A4.
"""

from __future__ import annotations

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor

INK = RGBColor(0x26, 0x26, 0x26)


def build(spec: dict, out: str) -> None:
    """Render a validated cover letter spec (dict) to a .docx file."""
    doc = Document()
    top, bottom, left, right = spec.get("margins_in", [0.6, 0.6, 0.9, 0.9])
    for s in doc.sections:
        s.page_height, s.page_width = Inches(11.69), Inches(8.27)
        s.top_margin, s.bottom_margin = Inches(top), Inches(bottom)
        s.left_margin, s.right_margin = Inches(left), Inches(right)
    st = doc.styles["Normal"]
    st.font.name, st.font.size, st.font.color.rgb = "Calibri", Pt(11), INK
    st.paragraph_format.space_after, st.paragraph_format.line_spacing = Pt(0), 1.08

    def p(text="", bold=False, underline=False, align=None, after=0, before=0):
        x = doc.add_paragraph()
        if align is not None:
            x.alignment = align
        x.paragraph_format.space_after, x.paragraph_format.space_before = Pt(after), Pt(before)
        if text:
            r = x.add_run(text)
            r.font.name, r.font.size, r.font.color.rgb = "Calibri", Pt(11), INK
            r.bold, r.underline = bold, underline
        return x

    p(spec["name"], bold=True)
    p(spec.get("town", ""))
    p("Tel: " + spec["phone"])
    p("Email: " + spec["email"], after=14)
    p(spec["date"], after=14)
    recipient = spec.get("recipient", ["The Hiring Manager", spec.get("company", "[Company Name]")])
    for i, line in enumerate(recipient):
        p(line, after=14 if i == len(recipient) - 1 else 0)
    p(spec.get("salutation", "Dear Hiring Manager,"), after=10)
    p("RE: APPLICATION FOR THE POSITION OF " + spec["job_title"].upper(), bold=True, underline=True, after=10)
    for text in spec["paragraphs"]:
        p(text, after=spec.get("para_spacing_pt", 7), align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    p(spec.get("closing", "Yours sincerely,"), before=4, after=30)
    p(spec["name"], bold=True)
    doc.save(out)

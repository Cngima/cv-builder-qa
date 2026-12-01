"""House-style CV builder.

Turns a JSON CV spec into a Word document with a fixed, consistent layout:
Calibri, three colours (sky blue #299DD4, near black #262626, mid grey #555555),
A4, a light-blue competencies grid, per-role Key Achievements and grey role separators.

The layout is written directly as WordprocessingML (the XML inside a .docx) on top of an
empty base template, so every CV comes out identical in structure no matter who writes the spec.
"""

from __future__ import annotations

import zipfile
from importlib import resources


def template_path():
    return resources.files("cvbuilder") / "data" / "base_cv_template.docx"


BLUE, INK, GREY = "299DD4", "262626", "555555"
CAL = '<w:rFonts w:ascii="Calibri" w:eastAsia="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>'
MATH = '<w:rFonts w:ascii="Cambria Math" w:eastAsia="Cambria Math" w:hAnsi="Cambria Math" w:cs="Cambria Math"/>'
FULL_W = 9746  # text width in twips for A4 with 0.75" side margins


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def esc_attr(t):
    return esc(t).replace('"', "&quot;")


HYPERLINK_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"


class Links:
    """Collects external hyperlinks while the document is built, one relationship id each."""

    def __init__(self):
        self.targets: list[tuple[str, str]] = []

    def add(self, url):
        for rid, target in self.targets:
            if target == url:
                return rid
        rid = f"rIdLink{len(self.targets) + 1}"
        self.targets.append((rid, url))
        return rid

    def relationships(self):
        return "".join(
            f'<Relationship Id="{rid}" Type="{HYPERLINK_REL}" Target="{esc_attr(url)}" TargetMode="External"/>'
            for rid, url in self.targets
        )


def hyperlink(text, url, links, size=19):
    """A clickable run (blue, underlined). Without a link registry it renders as plain text."""
    if links is None:
        return run(text, color=BLUE, size=size)
    return f'<w:hyperlink r:id="{links.add(url)}">{run(text, color=BLUE, size=size, underline=True)}</w:hyperlink>'


def run(t, color=INK, size=19, bold=False, italic=False, underline=False, font=CAL):
    rpr = font + ("<w:b/><w:bCs/>" if bold else "") + ("<w:i/><w:iCs/>" if italic else "")
    rpr += f'<w:color w:val="{color}"/>' + (f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>' if size else "")
    rpr += '<w:u w:val="single"/>' if underline else ""
    return f'<w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{esc(t)}</w:t></w:r>'


def para(runs, before=0, after=40, jc=None, keep_next=False, extra=""):
    ppr = ("<w:keepNext/>" if keep_next else "") + extra + f'<w:spacing w:before="{before}" w:after="{after}"/>'
    ppr += f'<w:jc w:val="{jc}"/>' if jc else ""
    return f"<w:p><w:pPr>{ppr}</w:pPr>{runs}</w:p>"


# ---------- building blocks ----------
def name_block(name):
    return para(run(name.upper(), size=44, bold=True), after=40, jc="center")


def tagline(t):
    return para(run(t, color=BLUE, size=20), after=40, jc="center")


def contact_line(parts, linkedin=None, links=None):
    """Contact items in order. Each is plain text or {"text": ..., "url": ...} (a clickable link).
    The legacy `linkedin` URL is still inserted as a "LinkedIn" link after the second item."""
    sep = run("  |  ", color=BLUE)
    items = [
        hyperlink(p["text"], p["url"], links) if isinstance(p, dict) else run(p, color=GREY) for p in parts
    ]
    if linkedin:
        items.insert(
            2 if len(items) >= 2 else len(items),
            f'<w:hyperlink r:id="rIdLI">{run("LinkedIn", color=BLUE, underline=True)}</w:hyperlink>',
        )
    return para(sep.join(items), after=120, jc="center")


def divider():
    return para(
        "", after=120, extra=f'<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="{BLUE}"/></w:pBdr>'
    )


def heading(t):
    return para(
        run(t.upper(), color=BLUE, size=21, bold=True),
        before=200,
        after=60,
        keep_next=True,
        extra=f'<w:pBdr><w:bottom w:val="single" w:sz="12" w:space="1" w:color="{BLUE}"/></w:pBdr>',
    )


def body_text(t, jc="both", after=40, keep_next=False):
    return para(run(t), after=after, jc=jc, keep_next=keep_next)


def scope_line(t, keep_next=False):
    return para(run(t, color=GREY, size=18, italic=True), after=40, keep_next=keep_next)


def bullet(t, lead=None):
    r = (run(lead + ": ", bold=True) if lead else "") + run(t)
    return (
        f'<w:p><w:pPr><w:pStyle w:val="ListParagraph"/><w:numPr><w:ilvl w:val="0"/><w:numId w:val="2"/></w:numPr>'
        f'<w:spacing w:after="20"/><w:jc w:val="both"/></w:pPr>{r}</w:p>'
    )


def diamond(t):
    return para(
        run("◆", color=BLUE, size=14, font=MATH) + run("  ", color=BLUE, size=14) + run(t, bold=True),
        before=100,
        after=20,
        keep_next=True,
    )


def label_line(label, items):
    return para(run(label + ":  ", color=BLUE, bold=True) + run("  |  ".join(items)), before=40, after=40, jc="both")


def role_header(title, company, dates, first=False):
    return (
        f'<w:p><w:pPr><w:keepNext/><w:tabs><w:tab w:val="right" w:pos="{FULL_W}"/></w:tabs>'
        f'<w:spacing w:before="{60 if first else 160}" w:after="20"/></w:pPr>'
        + run(title, size=None, bold=True)
        + run("  |  ", size=None, bold=True)
        + run(company, color=BLUE, size=None, bold=True)
        + f'<w:r><w:rPr>{CAL}<w:b/><w:bCs/><w:color w:val="{GREY}"/><w:sz w:val="18"/><w:szCs w:val="18"/></w:rPr>'
        f'<w:tab/><w:t xml:space="preserve">{esc(dates)}</w:t></w:r></w:p>'
    )


def role_separator():
    return para(
        "",
        before=140,
        after=0,
        extra='<w:pBdr><w:bottom w:val="single" w:sz="4" w:space="1" w:color="D0D0D0"/></w:pBdr>',
    )


def competencies(items):
    widths = [3249, 3249, 3248]

    def cell(text, w):
        b = "".join(
            f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="FFFFFF"/>' for s in ("top", "left", "bottom", "right")
        )
        content = (
            (run("◆", color=BLUE, size=14, font=MATH) + run("  ", color=BLUE, size=14) + run(text, size=18))
            if text
            else ""
        )
        return (
            f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/><w:tcBorders>{b}</w:tcBorders>'
            f'<w:shd w:val="clear" w:color="auto" w:fill="E8F5FB"/><w:tcMar><w:top w:w="60" w:type="dxa"/>'
            f'<w:left w:w="120" w:type="dxa"/><w:bottom w:w="60" w:type="dxa"/><w:right w:w="100" w:type="dxa"/></w:tcMar>'
            f'<w:vAlign w:val="center"/></w:tcPr><w:p><w:pPr><w:spacing w:before="60" w:after="60"/></w:pPr>{content}</w:p></w:tc>'
        )

    rows = []
    for i in range(0, len(items), 3):
        trio = (items[i : i + 3] + ["", ""])[:3]
        rows.append(
            "<w:tr><w:trPr><w:cantSplit/></w:trPr>" + "".join(cell(trio[j], widths[j]) for j in range(3)) + "</w:tr>"
        )
    bord = "".join(
        f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="FFFFFF"/>'
        for s in ("top", "left", "bottom", "right", "insideH", "insideV")
    )
    return (
        f'<w:tbl><w:tblPr><w:tblW w:w="{FULL_W}" w:type="dxa"/><w:jc w:val="center"/><w:tblBorders>{bord}</w:tblBorders>'
        '<w:tblCellMar><w:left w:w="10" w:type="dxa"/><w:right w:w="10" w:type="dxa"/></w:tblCellMar></w:tblPr>'
        '<w:tblGrid><w:gridCol w:w="3249"/><w:gridCol w:w="3249"/><w:gridCol w:w="3248"/></w:tblGrid>'
        + "".join(rows)
        + "</w:tbl>"
    )


# ---------- sections ----------
def experience_section(entries):
    """Experience entries. Optional fields :
    desc         grey italic line on the employer's scale ("One of Kenya's leading ...")
    scope        grey italic scope line; with "function" it renders "Scope: ...  |  Function: ..."
    summary      one-line role summary
    bullets      outcome-first duty bullets (present tense for current roles)
    achievements past-tense wins, rendered under a blue ◆ Key Achievements label
    No keep-together across the role block: roles flow across pages without gaps.
    Only the role title is kept with the line under it, so a title never sits alone at a page foot."""
    out = []
    for n, e in enumerate(entries):
        if n:
            out.append(role_separator())
        roles = e["roles"]
        for k, r in enumerate(roles):
            out.append(role_header(r["title"], r.get("company", ""), r.get("dates", ""), first=(n == 0 or k > 0)))
        if e.get("desc"):
            out.append(scope_line(e["desc"]))
        if e.get("scope") and e.get("function"):
            out.append(scope_line(f"Scope: {e['scope']}  |  Function: {e['function']}"))
        elif e.get("scope"):
            out.append(scope_line(e["scope"]))
        if e.get("summary"):
            out.append(body_text(e["summary"]))
        for b in e.get("bullets", []):
            out.append(bullet(b))
        if e.get("achievements"):
            out.append(
                para(
                    run("◆", color=BLUE, size=14, font=MATH)
                    + run("  ", color=BLUE, size=14)
                    + run("Key Achievements", bold=True),
                    before=100,
                    after=20,
                    keep_next=True,
                )
            )
            for a in e["achievements"]:
                out.append(bullet(a))
    return out


def diamond_item(it, links=None):
    """Bold title, then its text lines; an optional {"text", "url"} link follows the last line
    (or stands on its own line when there is no text)."""
    out = [diamond(it["title"])]
    lines = [it["text"]] if isinstance(it.get("text"), str) else list(it.get("text", []))
    link = it.get("link")
    for i, line in enumerate(lines):
        extra = ""
        if link and i == len(lines) - 1:
            extra = run("  ") + hyperlink(link["text"], link["url"], links)
        out.append(para(run(line) + extra, after=40, jc="both"))
    if link and not lines:
        out.append(para(hyperlink(link["text"], link["url"], links), after=40))
    return out


def section(sec, links=None):
    t = sec["type"]
    out = [heading(sec["heading"])] if sec.get("heading") else []
    if t == "experience":
        out += experience_section(sec["entries"])
    elif t == "diamond":  # achievements, education, memberships, referees
        for it in sec["items"]:
            out += diamond_item(it, links)
    elif t == "bullets":
        out += [bullet(b) for b in sec["items"]]
    elif t == "leads":  # e.g. Additional Information: [["Languages","English and Kiswahili"], ...]
        out += [bullet(v, lead=k) for k, v in sec["items"]]
    elif t == "labels":  # e.g. certifications grouped: {"Safety": [...], "Technical": [...]}
        keys = list(sec["items"].keys())
        for i, k in enumerate(keys):
            line = label_line(k, sec["items"][k])
            out.append(line.replace("<w:pPr>", "<w:pPr><w:keepNext/>", 1) if i < len(keys) - 1 else line)
    elif t == "text":
        out += [body_text(x) for x in (sec["items"] if isinstance(sec["items"], list) else [sec["items"]])]
    else:
        raise ValueError(f"Unknown section type: {t}")
    return out


def build(spec, out_docx):
    """Render a validated CV spec (dict) to a .docx file. Returns the document XML."""
    links = Links()
    B = [name_block(spec["name"])]
    if spec.get("tagline"):
        B.append(tagline(spec["tagline"]))
    B.append(contact_line(spec["contacts"], spec.get("linkedin"), links))
    B.append(divider())
    B.append(heading("PROFESSIONAL PROFILE"))
    for ptxt in spec["profile"] if isinstance(spec["profile"], list) else [spec["profile"]]:
        B.append(body_text(ptxt, after=80))
    if spec.get("competencies"):
        B.append(heading("CORE COMPETENCIES"))
        B.append(competencies(spec["competencies"]))
    if spec.get("skills"):
        B.append(heading("SKILLS SNAPSHOT"))
        B += [label_line(k, v) for k, v in spec["skills"].items()]
    for sec in spec["sections"]:
        B += section(sec, links)

    sect = (
        '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="274" w:right="1080" w:bottom="936" '
        'w:left="1080" w:header="708" w:footer="708" w:gutter="0"/><w:cols w:space="720"/></w:sectPr>'
    )
    zin = zipfile.ZipFile(str(template_path()))
    doc = zin.read("word/document.xml").decode("utf-8")
    head = doc.split("<w:body>")[0]
    xml = head + "<w:body>" + "".join(B) + sect + "</w:body></w:document>"
    rels = zin.read("word/_rels/document.xml.rels").decode("utf-8")
    extra_rels = links.relationships()
    if spec.get("linkedin"):
        extra_rels = (
            f'<Relationship Id="rIdLI" Type="{HYPERLINK_REL}" '
            f'Target="{esc_attr(spec["linkedin"])}" TargetMode="External"/>' + extra_rels
        )
    if extra_rels:
        rels = rels.replace("</Relationships>", extra_rels + "</Relationships>")
    with zipfile.ZipFile(out_docx, "w", zipfile.ZIP_DEFLATED) as z:
        for item in zin.infolist():
            if item.filename == "word/document.xml":
                z.writestr(item, xml)
            elif item.filename == "word/_rels/document.xml.rels":
                z.writestr(item, rels)
            else:
                z.writestr(item, zin.read(item.filename))
    return xml

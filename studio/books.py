"""Native, printable Word handbooks. All links are document-internal bookmarks."""

from __future__ import annotations

import re
from pathlib import Path
from zipfile import ZipFile

from docx import Document
from docx.enum.text import WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from lxml import etree as ET

from .common import exam_line, iso, locators, now, require, safe_title, sync_time

NAVY = "153242"
MUTE = "47616D"
PINE = "006855"
RUST = "984527"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def tag(element_name, **attributes):
    element = OxmlElement("w:" + element_name)
    for k, v in attributes.items():
        element.set(qn("w:" + k), str(v))
    return element


def face(style, size, color, bold=False):
    f = style.font
    f.name = "Aptos"
    f.size = Pt(size)
    f.bold = bold
    f.color.rgb = RGBColor.from_string(color)
    pr = style.element.get_or_add_rPr()
    fonts = pr.rFonts
    for k in list(fonts.attrib):
        if "theme" in k.lower():
            del fonts.attrib[k]
    fonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    pr.append(tag("lang", val="en-US", eastAsia="zh-CN"))


def run(p, s, color=None, bold=False, size=None):
    r = p.add_run(str(s))
    if color:
        r.font.color.rgb = RGBColor.from_string(color)
    if bold:
        r.bold = True
    if size:
        r.font.size = Pt(size)
    return r


def link(p, label, target, color=PINE):
    part = tag("hyperlink", anchor=target, history="1")
    r = run(p, label, color, True)
    r.font.underline = True
    part.append(r._r)
    p._p.append(part)


def number_field(p):
    p._p.append(tag("fldSimple", instr=" PAGE "))


class Book:
    def __init__(self, course, evidence, outline, author):
        self.course, self.evidence, self.outline, self.author = course, evidence, outline, author
        self.title = "提纲总结" if outline else "重点汇编"
        self.accent = RUST if outline else PINE
        self.doc = d = Document()
        self.nmarks = 0
        sec = d.sections[0]
        sec.page_width, sec.page_height = Mm(210), Mm(297)
        sec.left_margin = sec.right_margin = Mm(23)
        sec.top_margin = Mm(23)
        sec.bottom_margin = Mm(22)
        sec.header_distance = sec.footer_distance = Mm(10)
        specs = [
            ("Normal", 11.5, NAVY, False, 0, 5),
            ("Title", 27, NAVY, True, 2, 9),
            ("Heading 1", 19, NAVY, True, 11, 8),
            ("Heading 2", 14, self.accent, True, 10, 5),
            ("Heading 3", 12, NAVY, True, 7, 4),
            ("Guide", 10, MUTE, False, 1, 5),
            ("Kicker", 10, self.accent, True, 3, 5),
            ("Focus", 12, NAVY, True, 0, 8),
            ("Tail", 9.5, MUTE, False, 2, 6),
        ]
        for name, size, color, bold, before, after in specs:
            s = d.styles[name] if name in d.styles else d.styles.add_style(name, 1)
            if name != "Normal":
                s.base_style = d.styles["Normal"]
            face(s, size, color, bold)
            f = s.paragraph_format
            f.line_spacing = 1.17
            f.space_before = Pt(before)
            f.space_after = Pt(after)
            f.widow_control = True
            f.keep_with_next = name.startswith("Heading") or name in ("Title", "Kicker")
            for b in s.element.xpath("./w:pPr/w:pBdr"):
                b.getparent().remove(b)
            for spacing in s.element.xpath("./w:rPr/w:spacing|./w:rPr/w:kern"):
                spacing.getparent().remove(spacing)
        for elem in d.settings.element.xpath("./w:evenAndOddHeaders"):
            elem.getparent().remove(elem)
        for grid in sec._sectPr.xpath("./w:docGrid"):
            sec._sectPr.remove(grid)
        head = sec.header.paragraphs[0]
        head.style = "Guide"
        head.paragraph_format.tab_stops.add_tab_stop(Mm(164), WD_TAB_ALIGNMENT.RIGHT)
        short = course["title"][:24] + ("…" if len(course["title"]) > 24 else "")
        run(head, short, self.accent, True, 9)
        run(head, "\t" + self.title, MUTE, False, 9)
        foot = sec.footer.paragraphs[0]
        foot.style = "Guide"
        foot.paragraph_format.tab_stops.add_tab_stop(Mm(164), WD_TAB_ALIGNMENT.RIGHT)
        run(foot, "期末复习    /    " + ("回忆与作答" if outline else "理解与辨析"), MUTE, False, 9)
        run(foot, "\t")
        number_field(foot)
        pr = d.core_properties
        pr.title = course["title"] + " " + self.title
        pr.subject = pr.comments = pr.keywords = pr.category = pr.last_modified_by = pr.author = ""
        pr.author = pr.last_modified_by = author
        pr.revision = 1

    def paragraph(self, s="", style="Normal", keep=False):
        p = self.doc.add_paragraph(style=style)
        if s:
            run(p, s)
        if keep:
            p.paragraph_format.keep_with_next = True
        return p

    def mark(self, p, name):
        self.nmarks += 1
        start = tag("bookmarkStart", id=self.nmarks, name=name)
        p._p.insert(1 if p._p.pPr is not None else 0, start)
        p._p.append(tag("bookmarkEnd", id=self.nmarks))
        return p

    def titled(self, number, title, bookmark):
        p = self.paragraph(f"{number:02d}    {title}", "Heading 1")
        p.paragraph_format.page_break_before = True
        self.mark(p, bookmark)

    def note(self, title, detail, color=None, keep=False):
        p = self.paragraph(keep=keep)
        p.paragraph_format.left_indent = Mm(5)
        run(p, title + "　", color or self.accent, True, 10.5)
        run(p, detail)
        return p

    def origin(self, refs, target=None, label="回目录"):
        p = self.paragraph(style="Tail")
        run(p, locators(self.evidence, refs))
        run(p, "      ")
        link(p, label, target or "index", self.accent)
        return p

    def intro(self):
        c, ex = self.course, self.course["exam"]
        known = ex["status"] != "unknown"
        n = len(c["chapters"])
        points = sum(len(ch["points"]) for ch in c["chapters"])
        count = sum(len(ch["questions"]) for ch in c["chapters"])
        self.mark(self.paragraph("期末复习     /     " + c["title"], "Kicker"), "index")
        self.paragraph(self.title, "Title")
        self.paragraph(
            f"{n} 章，{points} 个知识点"
            + (f"，{count} 道练习" if self.outline and count else "")
            + "。"
            + exam_line(c)
            + "。",
            "Focus",
        )
        if self.outline:
            self.paragraph(
                "遮住答案，试着讲清每条提纲。"
                + (
                    "再独立写出每道题的判断和理由，最后对照参考答案逐项补漏。"
                    if known
                    else "点击“核对”查看要点。没有明确题型时，先用开放式回忆检查理解。"
                )
            )
        else:
            self.paragraph(
                "每节先读结论，再把条件和推理说完整。读完易错提醒后，合上手册，试答同编号的回忆题。"
            )
        if ex.get("note"):
            self.paragraph(ex["note"], "Guide")
        if ex.get("refs"):
            self.paragraph("范围依据　" + locators(self.evidence, ex["refs"]), "Guide")
        self.paragraph("章节索引", "Heading 2")
        for i, ch in enumerate(c["chapters"], 1):
            p = self.paragraph(keep=True)
            link(p, f"{i:02d}    {ch['title']}", f"chapter{i}", self.accent)
            if self.outline:
                run(p, "      ")
                link(p, "答案", f"key{i}", self.accent)
            self.paragraph(ch["focus"], "Guide")
        if c.get("issues"):
            self.paragraph("仍需核实", "Heading 2")
            for issue in c["issues"]:
                self.paragraph(issue, "Guide")
        self.paragraph("资料索引", "Heading 2")
        for sid, src in self.evidence["sources"].items():
            p = self.paragraph(style="Guide")
            run(p, sid + "    ", self.accent, True)
            run(p, src["path"])
        self.paragraph(
            "PDF 按文件页序计，Word 按段落和表格在正文中的顺序计。编号用于回查原件。", "Tail"
        )

    def content(self, i, ch):
        self.titled(i, ch["title"], f"chapter{i}")
        self.paragraph(ch["focus"], "Focus")
        for j, pt in enumerate(ch["points"], 1):
            code = f"{i:02d}.{j:02d}"
            p = self.paragraph(style="Heading 2")
            run(p, code + "    " + pt["title"])
            run(p, "    " + pt["level"], MUTE, False, 9.5)
            self.paragraph(pt["core"], keep=True)
            for d in pt["detail"]:
                self.note("推理" if d == pt["detail"][0] else "展开", d)
            self.note("易错", pt["trap"], RUST, True)
            self.origin(pt["refs"])

    def outline_page(self, i, ch):
        self.titled(i, ch["title"], f"chapter{i}")
        self.paragraph(ch["focus"], "Focus")
        self.paragraph("合上书，先回忆", "Heading 2")
        for j, pt in enumerate(ch["points"], 1):
            p = self.mark(self.paragraph(keep=True), f"prompt{i}_{j}")
            run(p, f"{i:02d}.{j:02d}    {pt['title']}", NAVY, True)
            run(p, "      ")
            link(p, "核对", f"recall{i}_{j}", self.accent)
            self.paragraph(pt["prompt"])
        if ch["questions"]:
            self.paragraph("独立作答", "Heading 2")
            self.paragraph("以下为自编练习。评分以授课教师要求为准。", "Guide", True)
        for j, q in enumerate(ch["questions"], 1):
            p = self.mark(self.paragraph(keep=True), f"question{i}_{j}")
            run(p, f"Q{i:02d}.{j:02d}    " + q["kind"], self.accent, True)
            run(p, "      ")
            link(p, "参考答案", f"answer{i}_{j}", self.accent)
            self.paragraph(q["prompt"], keep=bool(q.get("choices")))
            for k, a in enumerate(q.get("choices", [])):
                self.note(chr(65 + k), a, keep=k + 1 < len(q["choices"]))
        p = self.paragraph(style="Tail")
        link(p, "回目录", "index", self.accent)

    def answers(self, i, ch):
        self.titled(i, "核对要点    " + ch["title"], f"key{i}")
        for j, pt in enumerate(ch["points"], 1):
            p = self.mark(self.paragraph(keep=True), f"recall{i}_{j}")
            run(p, f"{i:02d}.{j:02d}    ", self.accent, True)
            run(p, pt.get("recall") or " ".join([pt["core"], *pt["detail"]]))
            self.origin(pt["refs"], f"prompt{i}_{j}", "回提纲")
        if ch["questions"]:
            self.paragraph("参考答案与自查", "Heading 2")
        for j, q in enumerate(ch["questions"], 1):
            p = self.mark(self.paragraph(keep=True), f"answer{i}_{j}")
            run(p, f"Q{i:02d}.{j:02d}    " + q["kind"], self.accent, True)
            run(p, "      ")
            link(p, "回题目", f"question{i}_{j}", self.accent)
            self.paragraph(
                ("、".join(q.get("correct", [])) + "　" if q.get("correct") else "") + q["answer"]
            )
            for k, line in enumerate(q["criteria"], 1):
                p = self.paragraph(style="Guide", keep=k == len(q["criteria"]))
                p.paragraph_format.left_indent = Mm(5)
                run(p, f"{k:02d}   ", self.accent, True)
                run(p, line)
            self.origin(q["refs"])

    def save(self, folder):
        self.intro()
        for i, ch in enumerate(self.course["chapters"], 1):
            (self.outline_page if self.outline else self.content)(i, ch)
        if self.outline:
            for i, ch in enumerate(self.course["chapters"], 1):
                self.answers(i, ch)
        path = Path(folder) / (safe_title(self.course["title"]) + "_" + self.title + ".docx")
        t = now()
        props = self.doc.core_properties
        props.created = props.modified = t
        self.doc.save(path)
        sync_time(path, t)
        audit_word(path, self.author, iso(t))
        return path


def audit_word(path, author=None, stamp=None):
    with ZipFile(path) as z:
        require(z.testzip() is None, f"Word 包损坏 {path.name}")
        props = {
            element.tag.split("}")[-1]: element.text or ""
            for element in ET.fromstring(
                z.read("docProps/core.xml"),
                parser=ET.XMLParser(resolve_entities=False, no_network=True),
            )
        }
        require(
            not props.get("description")
            and props.get("creator", "") == props.get("lastModifiedBy", ""),
            "Word 署名或备注异常",
        )
        require(
            props.get("created") == props.get("modified") and props.get("created"), "Word 日期异常"
        )
        if author is not None:
            require(props.get("creator", "") == author, "Word 作者异常")
        if stamp:
            require(props["created"] == stamp, "Word 完成时间异常")
        root = ET.fromstring(
            z.read("word/document.xml"),
            parser=ET.XMLParser(resolve_entities=False, no_network=True),
        )
        marks = [m.get(W + "name") for m in root.iter(W + "bookmarkStart")]
        links = [a.get(W + "anchor") for a in root.iter(W + "hyperlink")]
        require(
            len(set(marks)) == len(marks) and links and not set(links) - set(marks), "Word 链接失效"
        )
        require(
            not any(
                re.search(rb'TargetMode="External"', z.read(n))
                for n in z.namelist()
                if n.endswith(".rels")
            ),
            "Word 含外部关系",
        )
        return {"bookmarks": len(marks), "links": len(links)}


def books(course, evidence, folder, author=""):
    return [Book(course, evidence, mode, author).save(folder) for mode in (False, True)]

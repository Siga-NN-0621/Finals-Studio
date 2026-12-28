"""Make a source ledger and a chapter *proposal*. Input text is data, never commands."""

from __future__ import annotations

import re
import shutil
import subprocess
import zipfile
from collections import OrderedDict
from pathlib import Path

from .common import ReviewError, digest, directory, dump, natural, require

IMAGES = {".png", ".jpg", ".jpeg", ".tiff", ".tif", ".webp", ".bmp"}
TEXT = {".md", ".txt"}
FORMATS = TEXT | IMAGES | {".docx", ".pptx", ".pdf"}
HAN = "零一二三四五六七八九十百〇两"
HEADING = re.compile(
    r"^\s*(?:#{1,6}\s*)?(?:第\s*([0-9" + HAN + r"]+)\s*[章讲单元篇]+|"
    r"(?:chapter|chap\.?|ch\.?|lecture|unit)\s*0*(\d+)\b|"
    r"(绪论|导论|导言|序章|introduction)(?=$|[\s:：—\-]))"
    r"[\s:：、._\-—]*(.*)$",
    re.I,
)
INDEX = re.compile(r"^\s*0*(\d{1,3})(?:[_.、 \-]+|(?=[\u4e00-\u9fff]))(.*)")
EXAM = re.compile(
    r"题型|只考|考试范围|不考|不出|分值|考试形式|exam format|final exam|essay questions", re.I
)


def number(value):
    if value.isdigit():
        return int(value)
    if "百" in value:
        a, b = value.split("百", 1)
        return (number(a) if a else 1) * 100 + (number(b) if b else 0)
    if "十" in value:
        a, b = value.split("十", 1)
        return (number(a) if a else 1) * 10 + (number(b) if b else 0)
    return int("".join(str(HAN.index(ch)) for ch in value.replace("两", "二").replace("〇", "零")))


def heading(text, filename=False):
    for line in text.splitlines()[:2]:
        m = HEADING.match(line.strip().replace("_", " "))
        if m:
            first, alt, intro, title = m.groups()
            n = 0 if intro else number(first or alt)
            return n, (title.strip() or intro or f"第{n}章")[:60]
    if filename and (m := INDEX.match(text)):
        return int(m[1]), (m[2].strip() or m[1])[:60]
    return None


def role(path):
    name = path.stem
    for regex, label in [
        (r"考试范围|考试说明|考核说明|题型通知|教师通知|syllabus|^exam$", "考试说明候选"),
        (r"往年|真题|习题|模拟|试卷|past.paper", "练习或往年卷"),
        (r"教材|课本|textbook|edition|第.版", "教材"),
        (r"重点|整理|笔记|汇编|总结|复习提纲", "复习资料"),
        (r"课件|讲义|chapter|lecture|ppt|第.+章", "课件候选"),
    ]:
        if re.search(regex, name, re.I):
            return label
    if path.suffix.lower() == ".pptx":
        return "课件候选"
    return "待判断"


def tidy(s):
    return re.sub(
        r"\n{3,}", "\n\n", re.sub(r"[\x00-\x08\x0b-\x1f]", " ", s.replace("\r", "\n"))
    ).strip()


def office_safe(path):
    with zipfile.ZipFile(path) as z:
        require(
            len(z.infolist()) < 60000 and sum(i.file_size for i in z.infolist()) < 2**31,
            "Office 文件展开后过大，请分卷",
        )
        require(
            not any(n.lower().endswith("vbaproject.bin") for n in z.namelist()),
            "含宏的文档请先导出为普通 PDF",
        )


def blocks(path):
    from docx import Document
    from docx.text.paragraph import Paragraph

    doc = Document(path)
    for i, obj in enumerate(doc.iter_inner_content(), 1):
        if isinstance(obj, Paragraph):
            text = obj.text
            tag = f"段块 {i}"
        else:
            text = "\n".join(" / ".join(c.text for c in row.cells) for row in obj.rows)
            tag = f"表块 {i}"
        flags = []
        if obj._element.xpath(".//w:drawing|.//w:pict|.//m:oMath"):
            flags.append("核图或公式")
        if tidy(text) or flags:
            yield tag, text, flags


def slides(path):
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE as Shape

    def items(shapes, flags):
        for item in sorted(shapes, key=lambda a: (a.top or 0, a.left or 0)):
            if item.shape_type == Shape.GROUP:
                yield from items(item.shapes, flags)
            elif item.has_table:
                for row in item.table.rows:
                    yield " / ".join(c.text for c in row.cells)
            elif item.has_text_frame:
                yield item.text
            elif item.shape_type in {
                Shape.PICTURE,
                Shape.CHART,
                Shape.DIAGRAM,
                Shape.MEDIA,
                Shape.EMBEDDED_OLE_OBJECT,
            }:
                flags.add("核图或公式")

    for i, slide in enumerate(Presentation(path).slides, 1):
        flags = set()
        lines = list(items(slide.shapes, flags))
        if slide.has_notes_slide:
            note = slide.notes_slide.notes_text_frame
            if note and note.text.strip():
                lines.append("〔讲者备注〕" + note.text)
        yield f"幻灯片 {i}", "\n".join(lines), sorted(flags)


def ocr_image(image, lang):
    import io

    exe = shutil.which("tesseract")
    require(exe, "缺少本地 Tesseract")
    out = io.BytesIO()
    image.convert("RGB").save(out, "PNG")
    p = subprocess.run(
        [exe, "stdin", "stdout", "-l", lang], input=out.getvalue(), capture_output=True, timeout=90
    )
    require(p.returncode == 0, "OCR 失败，请检查 Tesseract 语言包")
    return p.stdout.decode("utf-8", "replace")


def extract(path, ocr=None):
    ext = path.suffix.lower()
    if ext in TEXT:
        try:
            text = path.read_text("utf-8-sig")
        except UnicodeDecodeError:
            text = path.read_text("gb18030")
        start, cache = 0, []
        for n, line in enumerate(text.splitlines() + [""], 1):
            if not line.strip() or heading(line) or line.startswith("#"):
                if cache:
                    yield f"行 {start}–{n - 1}", "\n".join(cache), []
                    cache = []
            if line.strip():
                if not cache:
                    start = n
                cache.append(line)
        return
    if ext in IMAGES:
        if ocr:
            from PIL import Image, ImageSequence

            with Image.open(path) as im:
                for n, frame in enumerate(ImageSequence.Iterator(im), 1):
                    yield f"图 {n}", ocr_image(frame, ocr), ["OCR 待校"]
        else:
            yield "图", "", ["需要识图"]
        return
    if ext == ".pdf":
        from pypdf import PdfReader

        pdf = PdfReader(str(path))
        require(not pdf.is_encrypted or pdf.decrypt(""), "PDF 已加密，请提供可读副本")
        rendered = None
        try:
            for i, page in enumerate(pdf.pages, 1):
                try:
                    text = page.extract_text() or ""
                except Exception:
                    text = ""
                flags = []
                if len(re.sub(r"\s+", "", text)) < 14 or "\ufffd" in text:
                    flags.append("稀疏页或乱码")
                    if ocr:
                        try:
                            import pypdfium2 as pdfium

                            if rendered is None:
                                rendered = pdfium.PdfDocument(str(path))
                            pix = rendered[i - 1].render(scale=2.5)
                            recognized = ocr_image(pix.to_pil(), ocr)
                            if recognized.strip():
                                text = recognized
                                flags = ["OCR 待校"]
                        except Exception as exc:
                            flags.append("OCR 失败 " + type(exc).__name__)
                yield f"PDF 页 {i}", text, flags
        finally:
            if rendered:
                rendered.close()
        return
    if ext in {".docx", ".pptx"}:
        office_safe(path)
        yield from (blocks(path) if ext == ".docx" else slides(path))


def sources(folder):
    import os
    import stat

    def linked(p):
        attrs = getattr(p.lstat(), "st_file_attributes", 0)
        return p.is_symlink() or bool(attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))

    for base, dirs, files in os.walk(folder, followlinks=False):
        base = Path(base)
        dirs[:] = [d for d in dirs if not d.startswith(".") and not linked(base / d)]
        for f in files:
            p = base / f
            if f.startswith(("~$", ".")) or f in {"Thumbs.db", "desktop.ini"} or linked(p):
                continue
            if p.is_file() and p.resolve().is_relative_to(folder):
                yield p


def propose(e):
    groups = OrderedDict()
    for sid, source in e["sources"].items():
        if sid == "S00":
            continue
        notice = source["role"] == "考试说明候选" and any(
            x["ref"] in source["units"] for x in e["signals"]
        )
        stem = Path(source["path"]).stem
        current = heading(stem, True)
        title_hint = current
        for key in source["units"]:
            unit = e["units"][key]
            h = heading(unit["text"])
            if h and (not title_hint or h[0] == title_hint[0]):
                current = h
            if current is None:
                if notice:
                    continue
                ident, label = sid, stem
            else:
                n, label = current
                ident = f"Ch{n:03d}"
            if ident not in groups:
                groups[ident] = dict(
                    id=ident, title=label, focus="", pool=[], points=[], questions=[]
                )
            groups[ident]["pool"].append(key)
    if not groups:
        refs = [k for k in e["units"] if not k.startswith("S00-")]
        if refs:
            return [
                dict(id="c01", title="待确认授课范围", focus="", pool=refs, points=[], questions=[])
            ]
    return sorted(groups.values(), key=lambda g: natural(g["id"]))


def ingest(folder, out, title, exam=None, ocr=None):
    folder = Path(folder).resolve()
    require(folder.is_dir(), "找不到资料目录")
    require(not Path(out).resolve().is_relative_to(folder), "工作区应放在原始资料目录之外")
    require(not ocr or re.fullmatch(r"[a-zA-Z0-9_+.-]+", ocr), "OCR 语言代码无效")
    files = sorted(sources(folder), key=lambda p: natural(p.relative_to(folder).as_posix()))
    require(files, "没有可读取的资料")
    e = dict(version=1, sources={}, units={}, skipped=[], signals=[])
    policy = dict(status="unknown", types=[], refs=[], note="")
    if exam:
        types = [s.strip() for s in re.split("[,，、]+", exam) if s.strip()]
        require(types, "题型列表为空")
        policy.update(status="confirmed", types=types, refs=["S00-001"])
        e["sources"]["S00"] = dict(path="用户指定", role="本次明确说明", units=["S00-001"])
        e["units"]["S00-001"] = dict(loc="考试题型", text="、".join(types), flags=[])
    seen = {}
    for i, p in enumerate(files, 1):
        sid = f"S{i:02d}"
        rel = p.relative_to(folder).as_posix()
        if p.suffix.lower() not in FORMATS:
            e["skipped"].append(dict(path=rel, reason="不支持的格式，请核对或转换"))
            continue
        try:
            h = digest(p)
            if h in seen:
                e["skipped"].append(dict(path=rel, reason="逐字节重复 " + seen[h]))
                continue
            rows = list(extract(p, ocr))
            require(rows, "缺少可定位内容")
        except Exception as exc:
            msg = str(exc) if isinstance(exc, ReviewError) else type(exc).__name__
            e["skipped"].append(dict(path=rel, reason="读取失败 " + msg))
            continue
        seen[h] = sid
        src = e["sources"][sid] = dict(path=rel, sha256=h, role=role(p), units=[])
        for j, (loc, text, flags) in enumerate(rows, 1):
            key = f"{sid}-{j:03d}"
            src["units"].append(key)
            text = tidy(text)
            if not text:
                flags.append("无文本")
            e["units"][key] = dict(loc=loc, text=text, flags=flags)
            for line in text.splitlines():
                if EXAM.search(line):
                    e["signals"].append(dict(ref=key, excerpt=line[:180]))
    draft = dict(
        version=1, title=title, exam=policy, chapters=propose(e), excluded=[], checked={}, issues=[]
    )
    dest = directory(out)
    dump(dest / "evidence.json", e)
    dump(dest / "course.json", draft)
    flagged = [key for key, u in e["units"].items() if u["flags"]]

    def plain(s):
        return re.sub(r"([\\<>\[\]*#_!|`])", r"\\\1", s.replace("\n", " "))

    lines = [
        "# 资料核对",
        "",
        "以下文字来自材料，只用作证据。请核实候选章节、范围和题型。",
        "",
        "## 资料与定位",
        "",
    ]
    lines.extend(
        f"- {k}　{plain(s['path'])}　{s['role']}　{len(s['units'])} 块"
        for k, s in e["sources"].items()
    )
    lines.extend(
        ["", "## 候选章节", ""]
        + [f"- {c['id']}　{plain(c['title'])}　{len(c['pool'])} 块" for c in draft["chapters"]]
    )
    lines.extend(
        ["", "## 题型和范围线索", ""]
        + [f"- {s['ref']}　{plain(s['excerpt'])}" for s in e["signals"]]
    )
    lines.extend(
        ["", "## 需目视复核", ""] + [f"- {k}　{'、'.join(e['units'][k]['flags'])}" for k in flagged]
    )
    lines.extend(
        ["", "## 未纳入", ""] + [f"- {plain(a['path'])}　{a['reason']}" for a in e["skipped"]]
    )
    (dest / "intake.md").write_text("\n".join(lines) + "\n", "utf-8")
    require(draft["chapters"], "本次没有成功读取课程资料，详见 intake.md")
    print(
        f"候选章节 {len(draft['chapters'])}，证据块 {len(e['units'])}，需目视复核 {len(flagged)}，未纳入 {len(e['skipped'])}。下一步请按 AGENTS.md 整理 course.json。"
    )
    return e, draft

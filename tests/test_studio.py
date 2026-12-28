"""Run with python -m unittest discover -s tests -v. No network, account or user documents."""

from __future__ import annotations

import contextlib
import shutil
import tempfile
import unittest
from copy import deepcopy
from io import StringIO
from pathlib import Path
from zipfile import ZipFile

from docx import Document
from pptx import Presentation
from pptx.util import Inches
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from studio.common import ReviewError, dump, read_json
from studio.intake import heading, ingest
from studio.model import load, validate
from studio.publish import build, pack, split_numbers, verify
from studio.timing import audit_map, beat_plan, free
from studio.web import read_data, shelf

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "example"


def demo():
    return load(DEMO, DEMO / "inputs")[:2]


def write_pdf(path):
    writer = PdfWriter()
    p = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    p[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 36 720 Td (Chapter 2 The long line) Tj ET")
    p[NameObject("/Contents")] = writer._add_object(stream)
    writer.add_blank_page(width=612, height=792)
    writer.write(str(path))


def fake_inputs(directory):
    d = Document()
    d.add_heading("考试说明", 1)
    d.add_paragraph("题型只有简答题和论述题，不考选择题。")
    t = d.add_table(1, 2)
    t.cell(0, 0).text = "第一章"
    t.cell(0, 1).text = "先到先服务"
    d.save(directory / "考试说明.docx")
    slides = Presentation()
    slide = slides.slides.add_slide(slides.slide_layouts[5])
    slide.shapes.title.text = "Chapter 1 Arrivals"
    tab = slide.shapes.add_table(1, 2, Inches(1), Inches(2), Inches(4), Inches(1)).table
    tab.cell(0, 0).text = "Arrival"
    tab.cell(0, 1).text = "8"
    slide.notes_slide.notes_text_frame.text = "Read the order of arrival."
    slides.save(directory / "Chapter01.pptx")
    write_pdf(directory / "Chapter02.pdf")


def unknown(c):
    c["exam"].update(status="unknown", types=[], note="尚未取得当前题型通知")
    for ch in c["chapters"]:
        ch["questions"] = []
    return c


class Isolated(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.src = self.home / "原始 资料"
        self.src.mkdir()
        self.work = self.home / "工作区"
        self.dest = self.home / "复习 包"

    def input(self, **kwargs):
        with contextlib.redirect_stdout(StringIO()):
            return ingest(self.src, self.work, "示例", **kwargs)

    def author(self, c, e):
        self.work.mkdir(exist_ok=True)
        dump(self.work / "course.json", c)
        dump(self.work / "evidence.json", e)


class Intake(Isolated):
    def test_chinese_and_english_numbers(self):
        for h, k in [
            ("第十一章 检查", 11),
            ("第一百零二讲", 102),
            ("第十二单元　标题", 12),
            ("Lecture 007 Notes", 7),
            ("Chapter01 Motion", 1),
            ("绪论", 0),
            ("09_路线", 9),
        ]:
            self.assertEqual(heading(h, True)[0], k)
        self.assertIsNone(heading("2026 课程材料", True))

    def test_office_notes_pdf_and_blank(self):
        fake_inputs(self.src)
        e, c = self.input()
        self.assertEqual(len(e["sources"]), 3)
        self.assertEqual(len(c["chapters"]), 2)
        self.assertNotIn("考试说明", [x["title"] for x in c["chapters"]])
        self.assertEqual(c["exam"]["status"], "unknown")
        self.assertTrue(e["signals"])
        self.assertTrue(
            any("先到先服务" in u["text"] and "表块" in u["loc"] for u in e["units"].values())
        )
        self.assertTrue(
            any(
                "Arrival / 8" in u["text"] and "Read the order" in u["text"]
                for u in e["units"].values()
            )
        )
        self.assertTrue(
            any(
                "The long line" in u["text"] and u["loc"] == "PDF 页 1" for u in e["units"].values()
            )
        )
        self.assertTrue(
            any("无文本" in u["flags"] and u["loc"] == "PDF 页 2" for u in e["units"].values())
        )

    def test_no_auto_confirmation_and_duplicates(self):
        a = self.src / "第1章.txt"
        a.write_text("往年只考评论题。\n\n本学期题型未公布。", encoding="utf-8")
        shutil.copyfile(a, self.src / "第1章副本.txt")
        (self.src / "图表.doc").write_bytes(b"x")
        (self.src / "坏课件.pptx").write_bytes(b"bad")
        e, c = self.input()
        self.assertEqual(len(e["skipped"]), 3)
        self.assertFalse(c["exam"]["types"])
        self.assertEqual(len(e["units"]), 2)
        self.assertIn("失败", (self.work / "intake.md").read_text("utf-8"))

    def test_user_scope_is_binding(self):
        (self.src / "第1章.txt").write_text("考试只有简答题。", encoding="utf-8")
        e, c = self.input(exam="简答题")
        self.assertEqual(c["exam"]["refs"], ["S00-001"])
        c["exam"]["types"].append("选择题")
        with self.assertRaisesRegex(ReviewError, "用户明确"):
            validate(c, e)

    def test_reject_overwrite_or_nesting(self):
        (self.src / "A.txt").write_text("教材", encoding="utf-8")
        self.input()
        with self.assertRaises(ReviewError):
            self.input()
        with self.assertRaises(ReviewError):
            ingest(self.src, self.src / "private", "A")

    def test_demo_reproduces_index(self):
        with contextlib.redirect_stdout(StringIO()):
            e, c = ingest(DEMO / "inputs", self.work, "雾港渡运学")
        self.assertEqual(e, read_json(DEMO / "evidence.json"))
        self.assertEqual(len(c["chapters"]), 3)
        self.assertEqual(c["exam"]["status"], "unknown")


class Integrity(Isolated):
    def test_missing_and_excluded(self):
        c, e = demo()
        c["chapters"][0]["points"][0]["refs"].remove("S01-001")
        c["chapters"][0]["questions"][0]["refs"].remove("S01-001")
        with self.assertRaisesRegex(ReviewError, "未交代"):
            validate(c, e)
        c["excluded"] = [dict(refs=["S01-001"], reason="重复标题")]
        self.assertEqual(validate(c, e)["excluded"], 1)
        c["excluded"][0]["refs"].append("S01-002")
        with self.assertRaisesRegex(ReviewError, "既引用又排除"):
            validate(c, e)

    def test_flags_review(self):
        c, e = demo()
        e["units"]["S01-002"]["flags"].append("核图或公式")
        with self.assertRaisesRegex(ReviewError, "原图"):
            validate(c, e)
        c["checked"]["S01-002"] = "已对照原图核对人数和顺序"
        validate(c, e)

    def test_no_unsanctioned_questions(self):
        c, e = demo()
        c["chapters"][0]["questions"][0]["kind"] = "名词解释"
        with self.assertRaisesRegex(ReviewError, "未许可"):
            validate(c, e)
        c = unknown(c)
        validate(c, e)
        c["exam"]["types"] = ["单选"]
        with self.assertRaisesRegex(ReviewError, "题型未知"):
            validate(c, e)

    def test_invalid_frames_and_references(self):
        for edit in [
            dict(refs=["S10-900"]),
            dict(caption="很长" * 90),
            dict(id="../bad"),
            dict(visual=dict(kind="bars", labels=["A", "B"], values=[2, -1], unit="人")),
        ]:
            c, e = demo()
            c["chapters"][0]["points"][0].update(edit)
            with self.subTest(edit=edit), self.assertRaises(ReviewError):
                validate(c, e)

    def test_review_cannot_assume_exam_types(self):
        c, e = demo()
        c["exam"]["status"] = "practice"
        c["exam"]["note"] = ""
        with self.assertRaisesRegex(ReviewError, "自主练习"):
            validate(c, e)

    def test_source_change(self):
        shutil.copytree(DEMO / "inputs", self.src, dirs_exist_ok=True)
        (self.src / "exam.md").write_text("不同的内容", encoding="utf-8")
        with self.assertRaisesRegex(ReviewError, "改变"):
            load(DEMO, self.src)

    def test_choice_checks(self):
        c, e = demo()
        c["exam"].update(status="practice", types=["单选题", "简答题", "论述题"], note="额外自编")
        q = c["chapters"][0]["questions"][0]
        q.update(kind="单选题", choices=["甲", "乙"], correct=["A"])
        validate(c, e)
        for bad in [["X"], ["A", "B"], []]:
            q["correct"] = bad
            with self.assertRaises(ReviewError):
                validate(c, e)

    def test_same_name_not_same_document(self):
        c, e = demo()
        d = deepcopy(c["chapters"][0])
        c["chapters"].append(d)
        with self.assertRaisesRegex(ReviewError, "重复"):
            validate(c, e)


class Publishing(Isolated):
    def test_both_docs_and_self_contained_pages(self):
        result = build(DEMO, self.dest, source=DEMO / "inputs", author="Test Reader")
        self.assertEqual(result["pages"], 8)
        self.assertGreater(result["wordLinks"], 30)
        self.assertEqual(result["movies"], 0)
        self.assertEqual(len(list(self.dest.glob("*.docx"))), 2)
        for f in self.dest.glob("*.docx"):
            core = Document(f).core_properties
            self.assertEqual(core.author, "Test Reader")
            self.assertEqual(core.created, core.modified)
            self.assertEqual(core.comments, "")
        with self.assertRaises(ReviewError):
            build(DEMO, self.dest)
        changed = self.dest / "章节动画" / "01.html"
        changed.write_bytes(changed.read_bytes() + b"X")
        with self.assertRaisesRegex(ReviewError, "改动"):
            verify(self.dest)

    def test_unknown_exam_still_has_two_books(self):
        c, e = demo()
        self.author(unknown(c), e)
        build(self.work, self.dest)
        doc = Document(next(self.dest.glob("*提纲总结.docx")))
        body = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn("题型未确认", body)
        self.assertNotIn("选择题", body)
        self.assertNotIn("独立作答", body)
        self.assertIn("核对要点", body)

    def test_mixed_and_custom_types(self):
        c, e = demo()
        c["exam"].update(
            status="practice", types=["单选题", "图示题", "论述题", "简答题"], note="自选训练"
        )
        q = c["chapters"][0]["questions"][0]
        q.update(
            kind="单选题",
            prompt="十个座位最多容纳几人？",
            choices=["十人", "十二人"],
            correct=["A"],
            answer="十人。",
            criteria=["判断座位上限"],
        )
        c["chapters"][1]["questions"][0].update(kind="图示题", prompt="画出两轮的余队变化并解释。")
        self.author(c, e)
        build(self.work, self.dest)
        doc = Document(next(self.dest.glob("*提纲总结.docx")))
        body = "\n".join(p.text for p in doc.paragraphs)
        for part in ["单选题", "图示题", "自主练习", "A　十人", "十二人"]:
            self.assertIn(part, body)

    def test_no_raw_evidence_or_executable_markup_in_player(self):
        c, e = demo()
        c["title"] = "讲义 </script><script>untrusted()</script>"
        e["units"]["S01-004"]["text"] += " PRIVATE_SENTINEL"
        self.author(c, e)
        build(self.work, self.dest)
        html = (self.dest / "随身复习.html").read_text("utf-8")
        self.assertNotIn("PRIVATE_SENTINEL", html)
        self.assertNotIn("<script>untrusted()", html)
        self.assertEqual(read_data(self.dest / "随身复习.html")["courses"][0]["title"], c["title"])

    def test_portable_bundle_and_shelf(self):
        c, e = demo()
        c["title"] = "独立练习"
        self.author(unknown(c), e)
        one, two = self.home / "A", self.home / "B"
        build(DEMO, one)
        build(self.work, two)
        out = self.home / "all.html"
        with contextlib.redirect_stdout(StringIO()):
            shelf([one, one, two], out, "")
        self.assertEqual(len(read_data(out)["courses"]), 2)
        self.assertEqual(pack(one, self.home / "small.zip")["files"], 3)
        with ZipFile(self.home / "small.zip") as z:
            self.assertIn("随身复习.html", z.namelist())
        info = pack(one, self.home / "full.zip", True)
        self.assertEqual(info["files"], 13)
        self.assertFalse(any(p.suffix == ".zip" for p in one.iterdir()))

    def test_sample_without_finishing_other_chapters(self):
        c, e = demo()
        c["chapters"][1]["focus"] = ""
        c["chapters"][1]["points"] = []
        c["chapters"][0]["questions"] = []
        self.author(c, e)
        result = build(self.work, self.dest, proof=1)
        self.assertEqual(result["sampleOnly"], 1)
        self.assertEqual(result["pages"], 4)
        self.assertIn("样章", read_data(self.dest / "index.html")["courses"][0]["title"])
        with self.assertRaises(ReviewError):
            build(self.work, self.home / "fail")
        self.assertEqual(c, read_json(self.work / "course.json"))
        with self.assertRaisesRegex(ReviewError, "超出范围"):
            load(self.work, proof=0)

    def test_make_books_without_animation(self):
        from studio.__main__ import run

        c, e = demo()
        for chapter in c["chapters"]:
            for point in chapter["points"]:
                point.pop("visual")
                point.pop("caption")
        self.author(c, e)
        result = run("books", work=self.work, source=None, out=self.dest, author="")
        self.assertEqual(len(result["books"]), 2)
        self.assertEqual(len(list(self.dest.iterdir())), 2)
        with self.assertRaises(ReviewError):
            validate(c, e)

    def test_select_and_timing(self):
        self.assertEqual(split_numbers("3,1-2,2", 3), [1, 2, 3])
        for value in ("0", "2-1", "1,8"):
            with self.assertRaises(ReviewError):
                split_numbers(value, 3)
        c, _ = demo()
        pts = c["chapters"][0]["points"]
        for fps in (12, 24, 30, 60):
            tm = free(pts, "lesson", fps)
            audit_map(tm, 3)
            self.assertGreater(tm["frames"], 18 * fps)
        marks = [
            dict(beat=i, frame=i * 15, origin="peak", strength=0.7, error_ms=0) for i in range(81)
        ]
        data = dict(fps=30, marks=marks, phase=0, bpm=120, warnings=[])
        tm = beat_plan(pts, data, 30)
        audit_map(tm, 3)
        self.assertTrue(all(row["land"] % 15 == 0 for row in tm["cues"]))
        data["marks"] = marks[:8]
        self.assertIsNone(beat_plan(pts, data, 30))


if __name__ == "__main__":
    unittest.main()

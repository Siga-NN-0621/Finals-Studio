"""Repository self-checks. No private material or browser is required."""

import re
import unittest
from pathlib import Path

from studio.common import read_json
from studio.model import load
from studio.timing import plan
from studio.web import content, payload, read_data, render

ROOT = Path(__file__).resolve().parents[1]


class Repository(unittest.TestCase):
    def test_local_links(self):
        files = list(ROOT.glob("*.md"))
        for folder in ("docs", "skills"):
            files.extend((ROOT / folder).rglob("*.md"))
        for path in files:
            for target in re.findall(r"\]\(([^)]+)\)", path.read_text("utf-8")):
                if target.startswith(("https://", "#")):
                    continue
                url = target.split("#")[0]
                dest = (path.parent / url).resolve()
                with self.subTest(page=path.name, link=target):
                    self.assertTrue(dest.is_relative_to(ROOT) and dest.exists(), target)

    def test_skill_routes(self):
        routing = (ROOT / "AGENTS.md").read_text("utf-8")
        skills = sorted((ROOT / "skills").glob("*/SKILL.md"))
        self.assertGreaterEqual(len(skills), 9)
        for path in skills:
            data = path.read_text("utf-8")
            self.assertTrue(data.startswith("---\nname: " + path.parent.name + "\ndescription: "))
            self.assertIn(path.relative_to(ROOT).as_posix(), routing)

    def test_example_is_the_current_silent_build(self):
        example = ROOT / "example"
        c, e, _ = load(example, example / "inputs")
        maps, audio, report = plan(c, 30)
        self.assertFalse(audio or report)
        view, tracks = content(c, e, maps, audio)
        p = example / "Start.html"
        saved = read_data(p)
        expected = payload([view], tracks)
        self.assertEqual(expected, saved)
        page = p.read_text("utf-8")
        start, end = render(expected).split("<!--STUDIO_META-->")
        self.assertTrue(page.startswith(start) and page.endswith(end))
        self.assertEqual(
            set(read_json(example / "course.json")["exam"]["types"]), {"简答题", "论述题"}
        )

    def test_example_has_no_external_media(self):
        for p in (ROOT / "example").rglob("*"):
            if p.is_file():
                self.assertIn(p.suffix.lower(), {".md", ".json", ".gif", ".png", ".html"})
        html = (ROOT / "example/Start.html").read_text("utf-8")
        self.assertNotRegex(html, r"<(?:iframe|audio|video|script|img)\b[^>]*\s+src=")


if __name__ == "__main__":
    unittest.main()

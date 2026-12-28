"""Build single-file lessons, the linked course room and the portable multi-course reader."""

from __future__ import annotations

import base64
import hashlib
import html
import json
import re
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from . import __version__
from .common import embedded, exam_line, require, write_html

ROOT = Path(__file__).parent
MODES = ("lesson", "ambient")
FOLDERS = {"lesson": "章节动画", "ambient": "氛围动画"}
MOVIES = {"lesson": "章节视频", "ambient": "氛围视频"}
TOKEN = re.compile(r"@@(DATA|MOTION|TITLE|PLAYER)@@")
DATA = re.compile(r'<script type="application/json" id="course-data">([^<]*)</script>')


@lru_cache(maxsize=4)
def asset(name):
    return (ROOT / name).read_text("utf-8")


def render(payload):
    title = payload["courses"][0]["title"] if len(payload["courses"]) == 1 else "多科复习室"
    if payload["fixed"]:
        title += "　" + payload["courses"][0]["chapters"][0]["title"]
    parts = {
        "TITLE": html.escape(title + " · Finals Studio"),
        "MOTION": asset("motion.js"),
        "PLAYER": asset("player.js"),
        "DATA": embedded(payload),
    }
    return TOKEN.sub(lambda m: parts[m[1]], asset("player.html"))


def source_note(e, refs):
    groups = {}
    for key in refs:
        sid = key.split("-")[0]
        title = Path(e["sources"][sid]["path"]).name
        groups.setdefault(sid + " " + title, []).append(e["units"][key]["loc"])
    return "回查　" + "　".join(k + "　" + "、".join(values) for k, values in groups.items())


def identity(data):
    return hashlib.sha256(embedded(data).encode("utf-8")).hexdigest()[:20]


def payload(courses, tracks, initial="lesson", fixed=False):
    uid = identity([courses, initial, fixed])
    return dict(
        uid=uid, version=__version__, initial=initial, fixed=fixed, courses=courses, tracks=tracks
    )


def content(c, e, maps, tracks):
    ids = {k: hashlib.sha256(b).hexdigest() for k, b in tracks.items()}
    encoded = {ids[k]: base64.b64encode(b).decode("ascii") for k, b in tracks.items()}
    chapters = []
    for i, (src, time) in enumerate(zip(c["chapters"], maps, strict=True), 1):
        ch = dict(order=i, title=src["title"], focus=src["focus"], time=deepcopy(time))
        for mode in MODES:
            edition = ch["time"][mode]
            if "track" in edition:
                edition["track"] = ids[edition["track"]]
        for block, keys in [
            ("points", "id title level core detail trap prompt caption visual voice recall"),
            ("questions", "kind prompt answer criteria choices correct points"),
        ]:
            ch[block] = [
                {
                    **{k: row[k] for k in keys.split() if k in row},
                    "source": source_note(e, row["refs"]),
                }
                for row in src[block]
            ]
        chapters.append(ch)
    view = dict(
        title=c["title"],
        policy=exam_line(c),
        note=c["exam"].get("note", ""),
        issues=c.get("issues", []),
        chapters=chapters,
    )
    return view, encoded


def write_pages(dest, view, tracks, books, author, video=False):
    # The portable reader has no file links. A single chapter also plays in isolation.
    write_html(dest / "随身复习.html", render(payload([view], tracks)), author)
    linked = deepcopy(view)
    linked["books"] = [
        dict(title=label, file=quote(p.name))
        for label, p in zip(["重点汇编", "提纲总结"], books, strict=True)
    ]
    for mode in MODES:
        folder = dest / FOLDERS[mode]
        folder.mkdir()
        if video:
            (dest / MOVIES[mode]).mkdir()
        for i, ch in enumerate(view["chapters"], 1):
            timing = ch["time"][mode]
            one = {**view, "chapters": [{**ch, "time": {mode: timing}}]}
            audio = {timing["track"]: tracks[timing["track"]]} if timing.get("track") else {}
            page = payload([one], audio, mode, True)
            write_html(folder / f"{i:02}.html", render(page), author)
            if video and (video is True or i in video):
                linked["chapters"][i - 1]["time"][mode]["movie"] = quote(
                    MOVIES[mode] + f"/{i:02}.mp4"
                )
    write_html(dest / "index.html", render(payload([linked], tracks)), author)


def read_data(path):
    s = path.read_text("utf-8")
    m = DATA.search(s)
    require(m, f"{path.name} 没有课程数据")
    info = json.loads(m.group(1))
    require(info.get("version") == __version__, "请用同一版本生成各门课程")
    require(
        info.get("uid") == identity([info["courses"], info["initial"], info["fixed"]]),
        "页面数据校验失败",
    )
    for key, raw in info["tracks"].items():
        require(
            hashlib.sha256(base64.b64decode(raw, validate=True)).hexdigest() == key, "内嵌音轨损坏"
        )
    return info


def shelf(folders, out, author, without_voice=False, silent=False):
    out = Path(out).resolve()
    require(not out.exists() and out.suffix.lower() == ".html", "请选择尚不存在的 HTML 文件")
    courses, tracks, known = [], {}, set()
    for folder in folders:
        p = Path(folder)
        if p.is_dir():
            p = p / "随身复习.html"
        packet = read_data(p)
        require(not packet["fixed"], "合并时请使用整门课的随身复习文件")
        for course in packet["courses"]:
            course.pop("books", None)
            for ch in course["chapters"]:
                for mode in MODES:
                    ch["time"][mode].pop("movie", None)
                    if silent or (without_voice and mode == "lesson"):
                        ch["time"][mode].pop("track", None)
                    key = ch["time"][mode].get("track")
                    if key:
                        tracks[key] = packet["tracks"][key]
            code = identity(course)
            if code in known:
                continue
            known.add(code)
            courses.append(course)
    require(courses, "没有可合并的课程")
    out.parent.mkdir(parents=True, exist_ok=True)
    write_html(out, render(payload(courses, tracks)), author)
    require(len(read_data(out)["courses"]) == len(courses), "合并回读失败")
    print(f"{len(courses)} 门课，去重后 {len(tracks)} 条音轨。{out}")

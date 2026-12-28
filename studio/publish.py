"""Publish into a new directory. An interrupted movie export can resume from its local plan."""

from __future__ import annotations

import re
from base64 import b64decode
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from . import __version__
from .common import (
    digest,
    directory,
    dump,
    exam_line,
    iso,
    now,
    read_json,
    require,
    sync_time,
)
from .model import load
from .timing import audit_map, plan
from .web import FOLDERS, MODES, MOVIES, content, read_data, write_pages

MANIFEST = "manifest.json"
PROGRESS = "render-plan.json"


def split_numbers(raw, n):
    if not raw:
        return list(range(1, n + 1))
    values = set()
    for part in raw.split(","):
        require(re.fullmatch(r"\d+(?:-\d+)?", part), "章节选项示例 1,3-5")
        start, end = (int(i) for i in (part.split("-") if "-" in part else [part, part]))
        require(1 <= start <= end <= n, f"章节序号范围为 1 至 {n}")
        values.update(range(start, end + 1))
    return sorted(values)


def checklist(c, e, stats, maps, report, selected, filename):
    lines = [
        "# 复习包核对记录",
        "",
        exam_line(c) + "。",
        "",
        f"共 {stats['chapters']} 章，{stats['points']} 个知识点，{stats['questions']} 道自编练习。",
        f"引用 {stats['cited']} 块证据，说明排除 {stats['excluded']} 块。{stats['skipped']} 个文件未纳入。",
        "以下清单记录覆盖范围。引用存在不代表讲解内容已经逐字校对。",
        "",
        "## 分章进度",
        "",
        "| 章 | 要点 | 练习 | 讲解秒数 | 氛围秒数 | MP4 |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for j, (ch, times) in enumerate(zip(c["chapters"], maps, strict=True), 1):
        sec = [round(times[m]["frames"] / times[m]["fps"], 2) for m in MODES]
        lines.append(
            f"| {j:02d} | {len(ch['points'])} | {len(ch['questions'])} | {sec[0]} | {sec[1]} | {'两版' if j in selected else '未选'} |"
        )
    lines += ["", "## 声音", ""]
    lines.append("讲解版采用本地旁白。" if "track" in maps[0]["lesson"] else "讲解版仅有字幕。")
    if report:
        lines.append(
            f"氛围版使用本地配乐。节拍估计 {report['bpm']:.3f} BPM，起拍偏移 {report['phase']:.4f} 秒。"
        )
        if report["repeated"]:
            lines.append("已按要求循环音频并重新分析。")
        inferred = sum(row["origin"] == "pulse" for m in maps for row in m["ambient"]["cues"])
        lines.append(f"{inferred} 个主动作按节拍推断，其余采用检测到的瞬态。请试听头、中、尾。")
        lines += ["- " + x for x in report["warnings"]]
    else:
        lines.append("氛围版未提供配乐，按阅读时长安排画面。")

    def plain(x):
        return re.sub(r"([\\<>\[\]*#!|_])", r"\\\1", x.replace("\n", " "))

    for name, entries in [
        ("待核实", c.get("issues", [])),
        ("未纳入的文件", [s["path"] + "　" + s["reason"] for s in e.get("skipped", [])]),
        ("排除依据", ["、".join(s["refs"]) + "　" + s["reason"] for s in c.get("excluded", [])]),
        ("目视核实", [r + "　" + s for r, s in c.get("checked", {}).items()]),
    ]:
        if entries:
            lines += ["", "## " + name, ""] + ["- " + plain(s) for s in entries]
    lines += [
        "",
        "## 使用",
        "",
        "本机打开 index.html 可查文档和已生成的视频。单独复制随身复习.html 即可离线看动画、读笔记、做自测。",
        "本复习包含课程内容和可能内嵌的音频。传给他人前，请核对材料和配乐授权。",
    ]
    filename.write_text("\n".join(lines) + "\n", "utf-8")


def hashes(dest):
    return {
        p.relative_to(dest).as_posix(): digest(p)
        for p in sorted(dest.rglob("*"))
        if p.is_file() and p.name not in {MANIFEST, PROGRESS} and not p.name.startswith(("~$", "."))
    }


def save_index(dest, info):
    info["hashes"] = hashes(dest)
    info["finished"] = iso(now())
    dump(dest / MANIFEST, info)
    sync_time(dest / MANIFEST, datetime.fromisoformat(info["finished"].replace("Z", "+00:00")))


def is_inside(dest, rel):
    p = dest / rel
    require(
        not Path(rel).is_absolute()
        and ".." not in Path(rel).parts
        and p.resolve().is_relative_to(dest)
        and not p.is_symlink(),
        "文件超出发布目录",
    )
    return p


def check_hashes(dest, index):
    require(index.get("version") == __version__, "请使用原版本的复习工具")
    for rel, h in index["hashes"].items():
        p = is_inside(dest, rel)
        require(p.is_file() and digest(p) == h, f"文件缺失或被改动 {rel}")


def build(
    work,
    out,
    *,
    author="",
    source=None,
    fps=30,
    width=1280,
    music=None,
    voice_dir=None,
    bpm=None,
    offset=None,
    repeat=False,
    video=False,
    chapters=None,
    browser=None,
    encoder="auto",
    proof=None,
):
    from .books import books

    require(not chapters or proof is None, "校样与筛选成片不能同时使用")
    c, e, stats = load(work, source, proof=proof)
    require(not chapters or video, "--chapters 只筛选 MP4，请同时提供 --video")
    dest = Path(out).resolve()
    require(not dest.is_relative_to(Path(work).resolve()), "发布目录请放在编辑工作区之外")
    if source:
        require(not dest.is_relative_to(Path(source).resolve()), "发布目录请放在原始资料之外")
    selected = split_numbers(chapters, len(c["chapters"])) if video else []
    dest = directory(dest)
    maps, tracks, report = plan(c, fps, music, bpm, offset, repeat, voice_dir)
    for ch, times in zip(c["chapters"], maps, strict=True):
        for tm in times.values():
            audit_map(tm, len(ch["points"]))
    docs = books(c, e, dest, author)
    view, audio = content(c, e, maps, tracks)
    if proof is not None:
        view["chapters"][0]["title"] = f"校样　{view['chapters'][0]['title']}"
    write_pages(dest, view, audio, docs, author, selected)
    checklist(c, e, stats, maps, report, selected, dest / "核对记录.md")
    dump(dest / "timing.json", dict(audio=report, chapters=maps))
    info = dict(
        version=__version__,
        stats=stats,
        author=author,
        width=width,
        selected=selected,
        proof=proof,
        documents=[x.name for x in docs],
    )
    if selected:
        info["hashes"] = hashes(dest)
        dump(dest / PROGRESS, info)
        return resume(dest, browser, encoder)
    save_index(dest, info)
    return verify(dest)


def resume(dest, browser=None, encoder="auto"):
    from .video import render_movies

    dest = Path(dest).resolve()
    require(
        (dest / PROGRESS).is_file() and not (dest / MANIFEST).exists(), "没有尚待完成的渲染计划"
    )
    info = read_json(dest / PROGRESS)
    check_hashes(dest, info)
    deck = read_data(dest / "随身复习.html")
    view = deck["courses"][0]
    require(len(deck["courses"]) == 1, "请针对一门课程恢复渲染")
    selected = info["selected"]
    require(
        all(type(i) is int and 1 <= i <= len(view["chapters"]) for i in selected),
        "渲染计划的章节号无效",
    )
    expected = {(i, mode) for i in selected for mode in MODES}
    for folder in MOVIES.values():
        is_inside(dest, folder)
    render_movies(
        dest, view, deck["tracks"], info["author"], info["width"], browser, encoder, expected
    )
    save_index(dest, info)
    (dest / PROGRESS).unlink()
    return verify(dest)


def verify(dest, deep=False, browser=None):
    from .books import audit_word

    dest = Path(dest).resolve()
    require((dest / MANIFEST).is_file(), "没有成品清单。若视频导出中断，请运行 resume。")
    info = read_json(dest / MANIFEST)
    check_hashes(dest, info)
    checks = {"files": len(info["hashes"]), "wordLinks": 0, "pages": 0, "movies": 0, "frames": 0}
    if info.get("proof") is not None:
        checks["sampleOnly"] = info["proof"]
    expected = {"index.html", "随身复习.html", "timing.json", "核对记录.md", *info["documents"]}
    require(len(set(info["documents"])) == 2, "需要两本 Word")
    for rel in info["documents"]:
        checks["wordLinks"] += audit_word(is_inside(dest, rel), info["author"])["links"]
    master = read_data(dest / "index.html")
    portable = read_data(dest / "随身复习.html")
    require(len(master["courses"]) == 1 and len(portable["courses"]) == 1, "总入口课程数量异常")
    checks["pages"] += 2
    view = master["courses"][0]
    require([unquote(x["file"]) for x in view["books"]] == info["documents"], "文档入口异常")
    times = read_json(dest / "timing.json")["chapters"]
    chapters = portable["courses"][0]["chapters"]
    require(
        len(view["chapters"]) == len(chapters) == len(times) == info["stats"]["chapters"],
        "清单章节数不符",
    )
    require(sum(len(c["points"]) for c in chapters) == info["stats"]["points"], "要点数不符")
    require(sum(len(c["questions"]) for c in chapters) == info["stats"]["questions"], "练习数不符")
    for i, ch in enumerate(chapters, 1):
        for mode in MODES:
            page = f"{FOLDERS[mode]}/{i:02}.html"
            expected.add(page)
            packet = read_data(dest / page)
            single = packet["courses"][0]["chapters"][0]
            tm = ch["time"][mode]
            require(
                packet["fixed"]
                and packet["initial"] == mode
                and single == {**ch, "time": {mode: tm}},
                "单章动画与总入口不一致",
            )
            checks["pages"] += 1
            audit_map(tm, len(ch["points"]))
            for k in ("fps", "frames", "cues", "hits"):
                require(times[i - 1][mode][k] == tm[k], "导出时间表不一致")
            if "track" in tm:
                for deck in (master, portable, packet):
                    require(
                        tm["track"] in deck["tracks"] and b64decode(deck["tracks"][tm["track"]]),
                        "缺少内嵌音频",
                    )
            linked = view["chapters"][i - 1]["time"][mode]
            if i in info["selected"]:
                from .video import audit_video

                movie = f"{MOVIES[mode]}/{i:02}.mp4"
                require(unquote(linked["movie"]) == movie, "MP4 入口异常")
                expected.add(movie)
                audit_video(dest / movie, tm, info["width"], info["author"], deep)
                checks["movies"] += 1
                checks["frames"] += tm["frames"]
            else:
                require("movie" not in linked, "发现无效视频链接")
    require(expected == set(info["hashes"]), "成品清单包含缺项或额外文件")
    if deep:
        from .quality import exercise

        checks["browser"] = exercise(dest, info, browser)
    return checks


def pack(dest, out, full=False):
    dest = Path(dest).resolve()
    verify(dest)
    info = read_json(dest / MANIFEST)
    out = Path(out).resolve()
    require(
        not out.exists() and out.suffix.lower() == ".zip" and not out.is_relative_to(dest),
        "请在发布目录外指定新的 ZIP",
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    paths = [*info["hashes"], MANIFEST] if full else [*info["documents"], "随身复习.html"]
    with ZipFile(out, "x", allowZip64=True) as z:
        for rel in paths:
            f = is_inside(dest, rel)
            z.write(
                f, rel, compress_type=ZIP_STORED if f.suffix in (".mp4", ".docx") else ZIP_DEFLATED
            )
    with ZipFile(out) as z:
        require(z.testzip() is None and set(z.namelist()) == set(paths), "ZIP 检查失败")
    sync_time(out, now())
    return {"files": len(paths), "bytes": out.stat().st_size}

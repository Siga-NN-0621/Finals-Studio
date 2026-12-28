"""Deterministic time maps for the two editions. Times are integer video frames."""

from __future__ import annotations

import math
import tempfile
from pathlib import Path

from .common import require
from .model import width


def narration(p):
    return p.get("voice") or p["core"]


def reading(p, mode):
    # A diagram needs time beyond the literal reading speed of its labels.
    seconds = max(5.5, width(p["caption"]) / 8.4, width(p["title"]) / 6)
    if mode == "lesson":
        seconds = max(seconds + 1.75, width(narration(p)) / 8.8 + 0.5)
    return seconds


def free(points, mode, fps, voices=None):
    start, rows = 0, []
    for p in points:
        span = math.ceil(reading(p, mode) * fps)
        if voices:
            span = max(span, math.ceil((len(voices[p["id"]]) / 48000 + 0.6) * fps))
        end = start + span
        rows.append(dict(start=start, land=start + round(span * 0.52), end=end, origin="reading"))
        start = end
    return dict(fps=fps, frames=start, cues=rows, hits=[])


def beat_plan(points, analysis, fps):
    require(analysis["fps"] == fps, "音频分析与导出帧率不一致")
    marks = [m for m in analysis["marks"] if m["beat"] % 1 == 0]
    start, rows = 0, []
    for p in points:
        min_end = start + math.ceil(reading(p, "ambient") * fps)
        candidates = [m for m in marks if m["frame"] >= min_end and m["beat"] % 4 == 0]
        if not candidates:
            candidates = [m for m in marks if m["frame"] >= min_end]
        if not candidates:
            return None
        boundary = candidates[0]
        end = boundary["frame"]

        def phase(m, start=start, end=end):
            return (m["frame"] - start) / (end - start)

        picks = [m for m in marks if 0.27 <= phase(m) <= 0.76]
        if not picks:
            return None

        def score(m):
            return m["strength"] + 0.16 * (m["beat"] % 2 == 0) - 1.9 * (phase(m) - 0.53) ** 2

        action = max(picks, key=score)
        rows.append(
            dict(
                start=start,
                land=action["frame"],
                end=end,
                origin=action["origin"],
                strength=action["strength"],
                error_ms=action["error_ms"],
                endOrigin=boundary["origin"],
            )
        )
        start = end
    return dict(
        fps=fps,
        frames=start,
        cues=rows,
        hits=[[m["frame"], m["strength"]] for m in marks if m["frame"] < start],
        bpm=analysis["bpm"],
        phase=analysis["phase"],
        warnings=analysis["warnings"],
    )


def plan(course, fps, music=None, bpm=None, offset=None, repeat=False, voice_dir=None):
    require(12 <= fps <= 60, "帧率范围为 12 至 60")
    require(music or (bpm is None and offset is None and not repeat), "请先提供 --music")
    tracks, maps, report = {}, [], {}
    measured = None
    if music:
        from .audio import check_audio, loop_file, music_bytes
        from .beats import scan

        music = check_audio(music)
        measured = scan(music, fps, bpm, offset)
        report = {
            k: measured[k] for k in ("sha256", "bpm", "phase", "length", "warnings", "manual")
        }
        report["repeated"] = False
    if voice_dir:
        from .audio import read_voices, speech_bytes
    with tempfile.TemporaryDirectory(prefix="finals-audio-") as tmp:
        if measured:
            ambient = [beat_plan(ch["points"], measured, fps) for ch in course["chapters"]]
            if None in ambient:
                require(repeat, "音乐不够长。请换较长的自有音频，或明确加 --repeat 允许循环。")
                length = (
                    max(
                        sum(
                            reading(p, "ambient") + 4 * measured["period"] + 0.2
                            for p in ch["points"]
                        )
                        for ch in course["chapters"]
                    )
                    + 3
                )
                require(length < 899, "循环后超过 15 分钟，请把这一章分段")
                music = loop_file(music, measured["length"], Path(tmp), length)
                measured = scan(music, fps, bpm, offset)
                report.update(
                    repeated=True,
                    bpm=measured["bpm"],
                    phase=measured["phase"],
                    warnings=measured["warnings"],
                )
                ambient = [beat_plan(ch["points"], measured, fps) for ch in course["chapters"]]
                require(None not in ambient, "音乐没有足够的有效拍点，请复查节拍或换一段配乐")
            tracks["music"] = music_bytes(music, max(t["frames"] for t in ambient) / fps)
        for i, ch in enumerate(course["chapters"]):
            points = ch["points"]
            voices = read_voices(points, voice_dir) if voice_dir else None
            lesson = free(points, "lesson", fps, voices)
            mood = ambient[i] if measured else free(points, "ambient", fps)
            if voices:
                name = "voice-" + ch["id"]
                tracks[name] = speech_bytes(points, lesson, voices)
                lesson["track"] = name
            if measured:
                mood["track"] = "music"
            maps.append(dict(lesson=lesson, ambient=mood))
    return maps, tracks, report


def audit_map(time, npoints):
    fps = time["fps"]
    require(12 <= fps <= 60 and time["frames"] > 0, "动画帧率或总时长异常")
    require(len(time["cues"]) == npoints, "画面数量与知识点不符")
    cursor = 0
    for cue in time["cues"]:
        require(
            cue["start"] == cursor and cue["start"] < cue["land"] < cue["end"],
            "时间轴不连续或缺少落点",
        )
        require((cue["end"] - cursor) / fps >= 5, "留给阅读的时间不足")
        require(abs(cue.get("error_ms", 0)) <= 500 / fps + 0.001, "动作落点取整超过半帧")
        cursor = cue["end"]
    require(cursor == time["frames"], "最后一幕没有到达终点")

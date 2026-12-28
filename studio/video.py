"""Offline canvas → H.264 MP4, with a portable FFmpeg fallback and full-decode audit."""

from __future__ import annotations

import base64
import os
import shutil
import struct
import subprocess
import tempfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .audio import HIDDEN, exe
from .common import ReviewError, iso, now, require, sync_time
from .web import MODES, MOVIES, asset

EPOCH = 2082844800
SENTINEL = "2001-02-03T04:05:06Z"


@contextmanager
def offline_browser(path=None):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as api:
        if path:
            path = str(Path(path).resolve())
            require(Path(path).is_file(), "找不到指定浏览器")
        elif not Path(api.chromium.executable_path).is_file():
            known = [
                Path(os.environ.get(x, ".")) / p
                for x, p in [
                    ("ProgramFiles", "Google/Chrome/Application/chrome.exe"),
                    ("ProgramFiles(x86)", "Microsoft/Edge/Application/msedge.exe"),
                    ("LOCALAPPDATA", "Google/Chrome/Application/chrome.exe"),
                ]
            ]
            known.append(Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"))
            path = next((str(p) for p in known if p.is_absolute() and p.is_file()), None)
            path = path or shutil.which("chromium") or shutil.which("google-chrome")
        browser = api.chromium.launch(
            headless=True,
            executable_path=path,
            args=["--disable-background-networking", "--disable-component-update"],
        )
        try:
            ctx = browser.new_context(offline=True, accept_downloads=False, service_workers="block")
            yield ctx
        finally:
            browser.close()


def boxes(f, begin, end):
    i = begin
    while i + 8 <= end:
        f.seek(i)
        size, kind = struct.unpack(">I4s", f.read(8))
        header = 8
        if size == 1:
            size = struct.unpack(">Q", f.read(8))[0]
            header = 16
        elif size == 0:
            size = end - i
        require(size >= header and i + size <= end, "MP4 原子结构异常")
        yield kind, i + header, i + size
        if kind in (b"moov", b"trak", b"mdia", b"udta", b"meta", b"ilst", b"\xa9day"):
            yield from boxes(f, i + header + (4 if kind == b"meta" else 0), i + size)
        i += size


def dates(file, dt=None):
    pairs = []
    with file.open("r+b" if dt else "rb") as f:
        for name, pos, end in boxes(f, 0, file.stat().st_size):
            if name in (b"mvhd", b"mdhd", b"tkhd"):
                f.seek(pos)
                fmt = ">QQ" if f.read(1) == b"\x01" else ">II"
                if dt:
                    stamp = int(dt.timestamp()) + EPOCH
                    f.seek(pos + 4)
                    f.write(struct.pack(fmt, stamp, stamp))
                f.seek(pos + 4)
                pairs.append(struct.unpack(fmt, f.read(struct.calcsize(fmt))))
            elif dt and name == b"data" and end - pos == 8 + len(SENTINEL):
                f.seek(pos + 8)
                if f.read(end - pos - 8) == SENTINEL.encode("ascii"):
                    f.seek(pos + 8)
                    f.write(iso(dt).encode("ascii"))
    return pairs


def audit_video(file, time, width, author, deep=False):
    import av

    with av.open(str(file)) as clip:
        require(
            len(clip.streams.video) == 1 and len(clip.streams.audio) == int("track" in time),
            f"音视频轨数异常 {file.name}",
        )
        video = clip.streams.video[0]
        require(
            video.codec_context.name == "h264"
            and video.width == width
            and video.height == width * 9 // 16,
            f"编码或尺寸不符 {file.name}",
        )
        require(
            video.frames == time["frames"] and abs(float(video.average_rate) - time["fps"]) < 0.001,
            f"帧数或帧率异常 {file.name}",
        )
        expected = time["frames"] / time["fps"]
        require(abs(float(video.duration * video.time_base) - expected) < 0.002, "视频时长异常")
        info = clip.metadata
        require(
            info.get("artist", "") == author
            and not info.get("description")
            and not info.get("comment"),
            "视频署名或备注异常",
        )
        stamp = datetime.fromisoformat(info["date"].replace("Z", "+00:00"))
        require(info.get("creation_time", "")[:19] == iso(stamp)[:19], "视频时间字段不一致")
        pairs = dates(file)
        target = int(stamp.timestamp()) + EPOCH
        require(
            len(pairs) == 3 + 2 * int("track" in time)
            and all(p == (target, target) for p in pairs),
            "MP4 内部日期不一致",
        )
        if "track" in time:
            sound = clip.streams.audio[0]
            require(
                sound.codec_context.name == "aac"
                and abs(float(sound.duration * sound.time_base) - expected) < 0.055,
                f"音画时长不符 {file.name}",
            )
        if deep:
            count = 0
            samples = 0
            loud = 0.0
            probes = {x[k] for x in time["cues"] for k in ("start", "land")} | {time["frames"] - 1}
            for decoded in clip.decode():
                if isinstance(decoded, av.VideoFrame):
                    require(
                        abs(decoded.time - count / time["fps"]) < 0.002,
                        f"视频时间不连续 {file.name} {count}",
                    )
                    if count in probes:
                        patch = decoded.reformat(width=160, height=90, format="gray").to_ndarray()
                        require(float(patch.std()) > 6, "关键帧疑似纯色")
                    count += 1
                elif isinstance(decoded, av.AudioFrame):
                    samples += decoded.samples
                    loud = max(loud, float(abs(decoded.to_ndarray()).max()))
            require(count == time["frames"], f"解码不完整 {file.name}")
            if "track" in time:
                require(samples and loud > 0.0001, f"有声版没有有效声音 {file.name}")
    return dict(frames=time["frames"], audio="track" in time, width=width, decoded=deep)


def capture(page, chapter, mode, width, raw, avc):
    tm = chapter["time"][mode]
    page.evaluate(
        asset("record.js").strip().removesuffix(";"),
        dict(chapter=chapter, mode=mode, width=width, height=width * 9 // 16, useAvc=avc),
    )
    step = 60 if avc else 6
    with raw.open("wb") as f:
        for k in range(0, tm["frames"], step):
            parts = page.evaluate("end=>window.capture(end)", min(k + step, tm["frames"]))
            for packet in [parts] if avc else parts:
                f.write(base64.b64decode(packet))


def mux(raw, path, tm, track, author, avc):
    fps = tm["fps"]
    duration = tm["frames"] / fps
    args = [exe(), "-nostdin", "-v", "error", "-y"]
    if avc:
        args += ["-fflags", "+genpts", "-r", str(fps), "-f", "h264"]
    else:
        args += ["-framerate", str(fps), "-f", "mjpeg"]
    args += ["-i", str(raw)]
    if track:
        args += ["-i", str(track)]
    args += ["-map", "0:v:0", "-map_metadata", "-1"]
    if avc:
        args += ["-c:v", "copy"]
    else:
        args += [
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "veryfast",
            "-crf",
            "16",
            "-threads",
            "4",
        ]
    if track:
        effect = f"atrim=end={duration:.8f},asetpts=PTS-STARTPTS"
        if "bpm" in tm:
            effect += f",afade=t=out:st={max(0, duration - 0.72):.7f}:d=0.72"
        args += ["-map", "1:a:0", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-af", effect]
    args += [
        "-movflags",
        "+faststart",
        "-metadata",
        "artist=" + author,
        "-metadata",
        "comment=",
        "-metadata",
        "description=",
        "-metadata",
        "creation_time=" + SENTINEL,
        "-metadata",
        "date=" + SENTINEL,
        "-video_track_timescale",
        str(fps * 1000),
        str(path),
    ]
    result = subprocess.run(args, capture_output=True, creationflags=HIDDEN)
    require(
        result.returncode == 0, "FFmpeg 转码失败 " + result.stderr.decode("utf-8", "replace")[-600:]
    )
    t = now()
    dates(path, t)
    sync_time(path, t)


def render_movies(dest, view, tracks, author, width, browser=None, encoder="auto", only=None):
    require(width in {640, 960, 1280, 1600, 1920}, "请选择 640、960、1280、1600 或 1920 宽度")
    with (
        tempfile.TemporaryDirectory(prefix="finals-video-") as tmp,
        offline_browser(browser) as ctx,
    ):
        tmp = Path(tmp)
        # File origin gives access to WebCodecs. This page only contains this package's renderer.
        stage = tmp / "stage.html"
        stage.write_text(
            '<!doctype html><meta charset="utf-8"><script>' + asset("motion.js") + "</script>",
            "utf-8",
        )
        page = ctx.new_page()
        avc = encoder != "ffmpeg"
        for i, ch in enumerate(view["chapters"], 1):
            for mode in MODES:
                if only is not None and (i, mode) not in only:
                    continue
                tm = ch["time"][mode]
                target = dest / MOVIES[mode] / f"{i:02}.mp4"
                target.parent.mkdir(exist_ok=True)
                if target.exists():
                    try:
                        audit_video(target, tm, width, author, True)
                        continue
                    except Exception as exc:
                        raise ReviewError(
                            f"已存在的成片与计划不同，请保留原文件并改用新目录 {target}"
                        ) from exc
                print(f"渲染 {i:02} {mode}　{tm['frames']} 帧", flush=True)
                raw = tmp / "frames.bin"
                audio = None
                if "track" in tm:
                    audio = tmp / "audio.mp3"
                    audio.write_bytes(base64.b64decode(tracks[tm["track"]], validate=True))
                part = tmp / "final.mp4"
                while True:
                    page.goto(stage.as_uri())
                    try:
                        capture(page, ch, mode, width, raw, avc)
                        mux(raw, part, tm, audio, author, avc)
                        audit_video(part, tm, width, author)
                        break
                    except Exception as exc:
                        if not avc or encoder != "auto":
                            raise
                        print("切换到 FFmpeg 编码。原因", str(exc)[:190], flush=True)
                        avc = False
                require(not target.exists(), "成片路径已被占用")
                shutil.move(str(part), target)
                raw.unlink()

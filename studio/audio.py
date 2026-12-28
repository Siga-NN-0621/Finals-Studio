"""Offline audio conversion. Only handles media explicitly supplied on disk."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

from .common import require
from .timing import narration

EXTS = (".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac", ".opus")
RATE = 48000
HIDDEN = 0x08000000 if os.name == "nt" else 0


def exe():
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        require(shutil.which("ffmpeg"), "请安装 imageio-ffmpeg 或 FFmpeg")
        return shutil.which("ffmpeg")


def check_audio(file):
    p = Path(file).resolve()
    require(p.is_file() and p.suffix.lower() in EXTS, "请选择本地可读的普通音频文件")
    return p


def ff(args, data=None):
    result = subprocess.run(
        [exe(), "-nostdin", "-v", "error", "-protocol_whitelist", "file,pipe", *args],
        input=data,
        capture_output=True,
        creationflags=HIDDEN,
    )
    require(
        result.returncode == 0, "音频转换失败 " + result.stderr.decode("utf-8", "replace")[-380:]
    )
    return result.stdout


def encode_mp3(args, data=None):
    # A seekable file lets FFmpeg write the encoder-delay trim into the Xing header.
    with tempfile.TemporaryDirectory(prefix="finals-encode-") as tmp:
        target = Path(tmp) / "track.mp3"
        ff([*args, str(target)], data)
        return target.read_bytes()


def music_bytes(path, length):
    return encode_mp3(
        [
            "-i",
            str(path),
            "-t",
            f"{length:.7f}",
            "-map",
            "0:a:0",
            "-map_metadata",
            "-1",
            "-c:a",
            "libmp3lame",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-b:a",
            "160k",
        ]
    )


def loop_file(path, duration, tmp, length):
    """Repeat only when explicitly requested. Soften the join, then reanalyse."""
    clip = tmp / "piece.wav"
    out = tmp / "long.wav"
    ff(
        [
            "-i",
            str(path),
            "-map",
            "0:a:0",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-af",
            f"afade=t=in:d=0.035,afade=t=out:st={duration - 0.06:.6f}:d=0.06",
            "-map_metadata",
            "-1",
            str(clip),
        ]
    )
    ff(
        [
            "-stream_loop",
            "-1",
            "-i",
            str(clip),
            "-t",
            str(round(length, 5)),
            "-map_metadata",
            "-1",
            str(out),
        ]
    )
    return out


def read_voices(points, directory):
    source = Path(directory).resolve()
    require(source.is_dir(), "找不到旁白目录")
    result = {}
    for p in points:
        key = p["id"]
        files = [
            x
            for x in source.iterdir()
            if x.is_file() and x.stem == key and x.suffix.lower() in EXTS
        ]
        require(
            len(files) == 1 and files[0].resolve().is_relative_to(source),
            f"{key} 应提供且仅提供一条本地旁白",
        )
        raw = ff(
            [
                "-i",
                str(check_audio(files[0])),
                "-t",
                "301",
                "-map",
                "0:a:0",
                "-ar",
                "48000",
                "-ac",
                "1",
                "-f",
                "s16le",
                "pipe:1",
            ]
        )
        data = np.frombuffer(raw, dtype="<i2")
        require(
            RATE * 0.1 <= len(data) <= RATE * 300 and np.max(np.abs(data.astype(float))) > 50,
            f"{key} 旁白过短、过长或静音",
        )
        result[key] = data
    return result


def speech_bytes(points, time, voices):
    pcm = np.zeros(round(time["frames"] * RATE / time["fps"]), dtype="<i2")
    for p, cue in zip(points, time["cues"], strict=True):
        voice = voices[p["id"]]
        start = round((cue["start"] / time["fps"] + 0.24) * RATE)
        pcm[start : start + len(voice)] = voice
    return encode_mp3(
        [
            "-f",
            "s16le",
            "-ar",
            "48000",
            "-ac",
            "1",
            "-i",
            "pipe:0",
            "-map_metadata",
            "-1",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "112k",
        ],
        pcm.tobytes(),
    )


def speak(course, folder, voice=""):
    """Opt-in offline preview narration. The default build never requests a speech engine."""
    from .common import directory, now, sync_time

    out = directory(folder)
    if os.name == "nt":
        import win32com.client

        engine = win32com.client.Dispatch("SAPI.SpVoice")
        options = list(engine.GetVoices())
        if voice:
            options = [v for v in options if voice.lower() in v.GetDescription().lower()]
        else:
            options = sorted(options, key=lambda v: "chinese" not in v.GetDescription().lower())
        require(options, "找不到指定的系统语音")
        engine.Voice = options[0]
        print("本地语音", engine.Voice.GetDescription())
    else:
        tool = shutil.which("espeak-ng") or shutil.which("espeak")
        require(tool, "请安装本地 espeak-ng，或直接使用录好的旁白")
    for ch in course["chapters"]:
        for p in ch["points"]:
            target = out / (p["id"] + ".wav")
            if os.name == "nt":
                stream = win32com.client.Dispatch("SAPI.SpFileStream")
                stream.Open(str(target), 3, False)
                try:
                    engine.AudioOutputStream = stream
                    engine.Speak(narration(p), 16)  # plain text, no XML or external audio
                finally:
                    stream.Close()
            else:
                subprocess.run(
                    [tool, "-v", voice or "cmn", "-w", str(target), "--stdin"],
                    input=narration(p).encode("utf-8"),
                    check=True,
                )
            with wave.open(str(target), "rb") as f:
                require(f.getnframes() > 0, "旁白没有生成")
            sync_time(target, now())

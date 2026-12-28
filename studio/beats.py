"""Find pulse and nearby transients in a local audio file. Writes timing data, never audio."""

import hashlib
import math
import os
import shutil
import subprocess
from itertools import pairwise

import numpy as np
from scipy import ndimage, signal
from scipy.fft import rfft, rfftfreq

from .common import ReviewError

FPS_AUDIO = 48000
RATE = 200


def decode(file):
    try:
        from imageio_ffmpeg import get_ffmpeg_exe

        ff = get_ffmpeg_exe()
    except ImportError:
        ff = shutil.which("ffmpeg")
    if not ff:
        raise ReviewError("Install imageio-ffmpeg or put FFmpeg on PATH.")
    proc = subprocess.run(
        [
            ff,
            "-nostdin",
            "-v",
            "error",
            "-protocol_whitelist",
            "file,pipe",
            "-i",
            str(file.resolve()),
            "-t",
            "900",
            "-map",
            "0:a:0",
            "-c:a",
            "pcm_f32le",
            "-ac",
            "2",
            "-ar",
            str(FPS_AUDIO),
            "-f",
            "f32le",
            "-",
        ],
        stdout=subprocess.PIPE,
        check=True,
        creationflags=0x08000000 if os.name == "nt" else 0,
    )
    y = np.frombuffer(proc.stdout, "<f4").reshape(-1, 2)
    if len(y) >= FPS_AUDIO * 900:
        raise ReviewError("Use a track shorter than 15 minutes for beat analysis.")
    if len(y) < FPS_AUDIO * 4:
        raise ReviewError("Provide at least four seconds, preferably several complete phrases.")
    mono = y.mean(1)
    if np.mean(mono**2) < 0.01 * np.mean(y[:, 0] ** 2):
        mono = y[:, 0].copy()
    if not np.isfinite(mono).all() or float(np.max(np.abs(mono))) < 1e-5:
        raise ReviewError("The track is silent or contains invalid samples.")
    return mono


def spectral(y):
    y = signal.resample_poly(y, 1, 2)
    rate = FPS_AUDIO // 2
    size = 1536
    xs = np.lib.stride_tricks.sliding_window_view(np.pad(y, size // 2), size)[:: rate // RATE]
    freqs = rfftfreq(size, d=1 / rate)
    edges = np.searchsorted(freqs, [25, 65, 130, 240, 445, 860, 1480, 2650, 4900, 7900, 11000])
    slices = [slice(i, j) for i, j in pairwise(edges)]
    window = signal.windows.hann(size, sym=False).astype("float32")

    def spectrum(s):
        return np.abs(rfft(s * window, axis=-1)) * (2 / size)

    ref = np.maximum(
        np.percentile(spectrum(xs[:: max(1, len(xs) // 5400)]), 90, axis=0).astype("float32"),
        0.0005,
    )
    curves = []
    levels = []
    prev = np.zeros((1, len(freqs)), dtype="float32")
    for i in range(0, len(xs), 2000):
        m = spectrum(xs[i : i + 2000])
        levels.append(np.stack([np.sqrt(np.sum(m[:, s] ** 2, axis=1)) for s in slices]))
        z = np.log1p(m / ref * 3)
        rises = np.maximum(np.diff(z, axis=0, prepend=prev), 0)
        curves.append(np.stack([rises[:, s].mean(axis=1) for s in slices]))
        prev = z[-1:].copy()
    flux = ndimage.gaussian_filter1d(np.concatenate(curves, axis=1), 1.15, axis=-1)
    flux = np.minimum(flux / np.maximum(np.percentile(flux, 98, axis=1, keepdims=True), 0.006), 2)
    x = flux.mean(0) + 0.55 * flux[:2].mean(0) + 0.2 * flux[-3:].mean(0)
    x = np.maximum(x - ndimage.gaussian_filter1d(x, 8) * 0.81, 0)
    power = np.concatenate(levels, axis=1)
    grouped = np.stack(
        [np.sqrt((power[k:upper] ** 2).sum(0)) for k, upper in [(0, 3), (3, 7), (7, 10)]]
    )
    db = 20 * np.log10(np.maximum(grouped, 1e-7))
    bands = np.clip(
        (db - np.maximum(np.percentile(db, 99, axis=1, keepdims=True), -60) + 25) / 25, 0, 1
    )
    return np.arange(len(x)) / RATE, x, bands


def fit(t, x, bpm=None):
    xx = x - x.mean()
    corr = signal.correlate(xx, xx, mode="full", method="fft")[len(xx) - 1 :]
    if corr[0] <= 1e-7:
        raise ReviewError("No useful change in sound. Use manual action markers.")
    corr /= corr[0]
    lags = np.arange(
        math.floor(60 * RATE / 160), min((len(corr) - 1) // 4 + 1, math.ceil(60 * RATE / 55) + 1)
    )
    val = corr[lags] + 0.36 * corr[lags * 2] + 0.25 * corr[lags * 4]
    top = signal.find_peaks(val)[0]
    top = sorted(top.tolist() or [int(np.argmax(val))], key=lambda k: -val[k])
    choices = [
        {"bpm": round(float(RATE * 60 / lags[k]), 3), "correlation": round(float(corr[lags[k]]), 4)}
        for k in top[:6]
    ]
    rough = lags[top[0]] / RATE
    if bpm:
        if not 30 <= bpm <= 300:
            raise ReviewError("BPM must be in [30, 300].")
        period = 60 / bpm
    else:

        def quality(p):
            return abs(np.sum(np.exp((2j * np.pi / p) * t) * x))

        grid = np.linspace(rough - 0.004, rough + 0.004, 101)
        period = float(max(grid, key=quality))
    div = period * RATE
    bins = round(div)
    hist = np.bincount(np.rint(np.mod(t * RATE, div)).astype(int) % bins, weights=x, minlength=bins)
    hist = ndimage.gaussian_filter1d(hist, 1.4, mode="wrap")
    shift = int(np.argmax(hist)) / RATE
    if shift > 0.5 * period:
        shift -= period
    return period, shift, choices


def scan(path, fps, bpm=None, offset=None):
    y = decode(path)
    length = len(y) / FPS_AUDIO
    t, x, bands = spectral(y)
    period, phase, candidates = fit(t, x, bpm)
    if offset is not None:
        phase = offset
    if not -0.5 * period <= phase < length:
        raise ReviewError("Offset is outside the audio range.")
    frames = math.ceil(length * fps)
    width = min(0.044, 0.17 * period)
    points = []
    for k in range(math.ceil(2 * (length - phase) / period)):
        ideal = phase + period * k / 2
        if ideal >= length:
            break
        if ideal < -width:
            continue
        center = max(0, round(ideal * RATE))
        ix = np.arange(
            max(0, center - math.ceil(width * RATE)),
            min(center + math.ceil(width * RATE) + 1, len(t)),
        )
        ix = ix[abs(t[ix] - ideal) <= width + 1e-8]
        if not len(ix):
            continue
        winner = ix[
            np.argmax(x[ix] * np.exp(-0.5 * ((t[ix] - ideal) / min(0.023, 0.09 * period)) ** 2))
        ]
        audible = bool(x[winner] >= 0.19)
        actual = float(t[winner]) if audible else max(0.0, float(ideal))
        actual = min(length - 1 / FPS_AUDIO, actual)
        f = min(frames - 1, round(actual * fps))
        entry = dict(
            beat=k / 2,
            grid=round(ideal, 6),
            t=round(actual, 6),
            frame=int(f),
            origin="peak" if audible else "pulse",
            strength=round(float(min(1.0, x[winner] / 1.18)), 3),
            bands=[round(float(q), 3) for q in bands[:, winner]],
            error_ms=round(1000 * (f / fps - actual), 4),
        )
        points.append(entry)
    alerts = []
    if candidates[0]["correlation"] < 0.15:
        alerts.append("Weak global rhythm. Check locally and use manual markers.")
    if sum(a["origin"] == "peak" for a in points if a["beat"] % 1 == 0) < 0.55 * len(points) / 2:
        alerts.append(
            "Many missing onsets. Inspect tempo drift, first beat or a sparse arrangement."
        )
    if any(a["frame"] >= b["frame"] for a, b in pairwise(points)):
        alerts.append("Successive events share frames. Check FPS and tempo.")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return dict(
        file=path.name,
        sha256=digest.hexdigest(),
        length=round(length, 7),
        fps=fps,
        frames=frames,
        bpm=round(60 / period, 6),
        period=round(period, 8),
        phase=round(phase, 7),
        tempo_candidates=candidates,
        manual=dict(bpm=bpm, offset=offset),
        warnings=alerts,
        marks=points,
    )

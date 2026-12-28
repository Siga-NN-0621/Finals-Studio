"""Shared IO, metadata and human-readable labels. Never writes to course inputs."""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path


class ReviewError(ValueError):
    """An actionable input or review issue."""


def require(ok, message):
    if not ok:
        raise ReviewError(message)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as src:
        for buf in iter(lambda: src.read(1 << 20), b""):
            h.update(buf)
    return h.hexdigest()


def read_json(file):
    def distinct(pairs):
        result = {}
        for k, v in pairs:
            require(k not in result, f"{file.name} 字段重复 {k}")
            result[k] = v
        return result

    return json.loads(Path(file).read_text("utf-8-sig"), object_pairs_hook=distinct)


def dump(file, value):
    text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)
    Path(file).write_text(text + "\n", "utf-8", newline="\n")


def embedded(value):
    """Safe inside <script type=application/json> for untrusted course strings."""
    return (
        json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )


def directory(path):
    path = Path(path).resolve()
    require(
        not path.exists() or (path.is_dir() and not any(path.iterdir())),
        f"请使用空目录，保留上一次成果。路径 {path}",
    )
    path.mkdir(parents=True, exist_ok=True)
    return path


def now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def sync_time(file, t):
    """Set completion time. On Windows set creation time as well."""
    stamp = t.timestamp()
    if os.name == "nt":
        import ctypes as ct
        from ctypes import wintypes as wt

        api = ct.WinDLL("kernel32", use_last_error=True)
        create = api.CreateFileW
        create.restype = wt.HANDLE
        create.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.LPVOID, wt.DWORD, wt.DWORD, wt.HANDLE]
        api.SetFileTime.argtypes = [wt.HANDLE] + [ct.POINTER(wt.FILETIME)] * 3
        api.CloseHandle.argtypes = [wt.HANDLE]
        handle = create(str(file.resolve()), 0x100, 7, None, 3, 0, None)
        if handle == wt.HANDLE(-1).value:
            raise ct.WinError(ct.get_last_error())
        ticks = (int(stamp) + 11644473600) * 10000000
        value = wt.FILETIME(ticks & 0xFFFFFFFF, ticks >> 32)
        try:
            if not api.SetFileTime(handle, ct.byref(value), None, ct.byref(value)):
                raise ct.WinError(ct.get_last_error())
        finally:
            api.CloseHandle(handle)
    else:
        os.utime(file, (stamp, stamp))
    info = file.stat()
    require(abs(info.st_mtime - stamp) < 1.1, f"修改时间回读失败 {file.name}")
    if os.name == "nt":
        require(
            abs(getattr(info, "st_birthtime", info.st_ctime) - stamp) < 1.1,
            f"创建时间回读失败 {file.name}",
        )


def write_html(file, text, author):
    require(text.count("<!--STUDIO_META-->") == 1, "HTML 缺少元数据位置")
    t = now()
    fields = {
        "author": author,
        "creator": author,
        "last-modified-by": author,
        "created": iso(t),
        "modified": iso(t),
        "description": "",
    }
    tags = "\n".join(
        f'<meta name="{k}" content="{html.escape(v, quote=True)}">' for k, v in fields.items()
    )
    file.write_text(text.replace("<!--STUDIO_META-->", tags), encoding="utf-8", newline="\n")
    require(tags in file.read_text("utf-8")[:8192], f"HTML 属性回读失败 {file.name}")
    sync_time(file, t)


def natural(s):
    return [int(t) if t.isdigit() else t.casefold() for t in re.split(r"([0-9]+)", str(s))]


def locators(evidence, refs):
    return "、".join(f"{key.split('-')[0]} {evidence['units'][key]['loc']}" for key in refs)


def exam_line(course):
    ex = course["exam"]
    if ex["status"] == "unknown":
        return "题型未确认，按知识点自测"
    mode = "已确认题型" if ex["status"] == "confirmed" else "自主练习题型"
    return mode + "　" + "、".join(ex["types"])


def safe_title(title):
    clean = re.sub(r'[\x00-\x1f<>:"/\\|?*]', "_", title).strip(". ")[:55]
    return clean or "课程"

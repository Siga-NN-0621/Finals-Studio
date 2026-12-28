"""Run from the repository root: python -m studio --help"""

from __future__ import annotations

import argparse
import json
import sys
from importlib.util import find_spec
from pathlib import Path

from . import __version__
from .common import ReviewError
from .model import load


def parser():
    cli = argparse.ArgumentParser(
        prog="python -m studio", description="Finals Studio · 依据课程材料制作复习包"
    )
    cli.add_argument("--version", action="version", version=__version__)
    subs = cli.add_subparsers(dest="action", required=True)

    def cmd(name, help_, arg=None, out=False, author=False):
        p = subs.add_parser(name, help=help_, description=help_)
        if arg:
            p.add_argument(arg, type=Path)
        if out:
            p.add_argument("--out", type=Path, required=True, help="新目录或新文件，避免覆盖原件")
        if author:
            p.add_argument("--author", default="", help="文件作者，未指定则留空")
        return p

    def rendering(p):
        p.add_argument("--browser", type=Path, help="本机 Chrome 或 Edge 可执行文件")
        p.add_argument("--encoder", choices=("auto", "avc", "ffmpeg"), default="auto")

    cmd("doctor", "检查可用模块")
    p = cmd("ingest", "整理本地文件，生成候选章节和证据索引", "source", True)
    p.add_argument("--title", required=True)
    p.add_argument("--exam", help="用户明确确认的完整题型列表，逗号分隔")
    p.add_argument(
        "--ocr", metavar="LANG", help="对图片和文字稀少的 PDF 页启用本地 OCR，例如 chi_sim+eng"
    )
    p = cmd("check", "检查知识点、题型、引用、覆盖和画面", "work")
    p.add_argument("--source", type=Path, help="同时核对原始资料哈希")
    p = cmd("books", "只做两本 Word，省略动画字段", "work", True, True)
    p.add_argument("--source", type=Path, help="同时核对原始资料哈希")
    p = cmd("speak", "可选，使用本机离线语音生成每个知识点的预听文件", "work", True)
    p.add_argument("--voice", default="", help="Windows 声音名的一部分，或 eSpeak NG 语言名")
    p = cmd("build", "制作 Word、单章动画、复习室、随身 HTML 和可选视频", "work", True, True)
    p.add_argument("--source", type=Path, help="同时核对原始资料哈希")
    p.add_argument("--music", type=Path, help="使用本地获准音频，仅用于氛围版")
    p.add_argument("--bpm", type=float)
    p.add_argument("--offset", type=float, help="起拍偏移秒数")
    p.add_argument("--repeat", action="store_true", help="音乐不够长时允许循环，重新分析后再卡点")
    p.add_argument("--voice-dir", type=Path, help="按知识点 ID 命名的讲解录音目录")
    p.add_argument("--video", action="store_true", help="同时渲染两版 MP4")
    scope = p.add_mutually_exclusive_group()
    scope.add_argument("--proof", type=int, help="只检查并生成一个样章，允许其他章节未完稿")
    scope.add_argument(
        "--chapters", help="只导出指定序号的 MP4，例 1,3-5。Word 和 HTML 始终覆盖全课"
    )
    p.add_argument("--width", type=int, default=1280, choices=[640, 960, 1280, 1600, 1920])
    p.add_argument("--fps", type=int, default=30, help="帧率 12 至 60")
    rendering(p)
    p = cmd("resume", "继续已开始的视频导出", "dest")
    rendering(p)
    p = cmd("verify", "检查成品和链接", "dest")
    p.add_argument("--deep", action="store_true", help="完整解码视频，离线测试 HTML 播放与自测")
    p.add_argument("--browser", type=Path)
    p = cmd("shelf", "把多门课合成便携的单个 HTML", out=True, author=True)
    p.add_argument("folders", type=Path, nargs="+")
    p.add_argument("--without-voice", action="store_true", help="只保留配乐，章节版只用字幕")
    p.add_argument("--silent", action="store_true", help="去掉所有音轨，制作更小的离线副本")
    p = cmd("pack", "按需打包，两本 Word 加随身 HTML", "dest", True)
    p.add_argument("--full", action="store_true", help="连同所有 MP4 和单章 HTML 打包")
    return cli


def run(action, **args):
    if action == "doctor":
        names = [
            "docx",
            "pptx",
            "pypdf",
            "numpy",
            "scipy",
            "imageio_ffmpeg",
            "playwright",
            "av",
            "pypdfium2",
        ]
        if sys.platform == "win32":
            names.append("win32com")
        return {"python": sys.version.split()[0], "modules": {n: bool(find_spec(n)) for n in names}}
    if action == "ingest":
        from .intake import ingest

        ingest(args.pop("source"), **args)
        return
    if action == "check":
        return load(**args)[2]
    if action == "books":
        from .books import books
        from .common import directory, require

        c, e, stats = load(args["work"], args["source"], documents_only=True)
        out = args["out"].resolve()
        for base in [args["work"], args["source"]]:
            require(not base or not out.is_relative_to(base.resolve()), "请把两本书保存到独立目录")
        return {
            "books": [p.name for p in books(c, e, directory(out), args["author"])],
            "stats": stats,
        }
    if action == "speak":
        from .audio import speak

        speak(load(args["work"])[0], args["out"], args["voice"])
        return
    if action == "shelf":
        from .web import shelf

        shelf(**args)
        return
    from . import publish

    return getattr(publish, action)(**args)


if __name__ == "__main__":
    try:
        result = run(**vars(parser().parse_args()))
        if result is not None:
            print(json.dumps(result, indent=2, ensure_ascii=False))
    except ModuleNotFoundError as exc:
        sys.exit(
            f"缺少 {exc.name}。基础依赖见 requirements.txt，视频和播放测试见 media.txt，OCR 与系统语音见 README。"
        )
    except (ReviewError, OSError, ValueError) as exc:
        sys.exit(f"未完成。{exc}")

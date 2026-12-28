"""Validate authored course content and evidence coverage before any publication."""

from __future__ import annotations

import math
import re
import unicodedata as ud
from pathlib import Path

from .common import ReviewError, digest, read_json, require

KINDS = {
    "flow": (2, 5),
    "cycle": (3, 6),
    "fork": (3, 5),
    "contrast": (2, 2),
    "bars": (2, 5),
    "timeline": (2, 5),
    "network": (3, 6),
    "stage": (0, 0),
}
COLORS = {"ink", "dim", "accent", "gold", "coral", "pale", "deep", "white"}
SHAPES = {"circle", "ring", "rect", "line", "arrow", "path", "text"}
LEVELS = {"重点", "理解", "补充"}
BAD = re.compile(r"[\x00-\x08\x0b-\x1f\ud800-\udfff\ufffe\uffff]")
IDENT = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,35}")
REF = re.compile(r"S\d{2,}-\d{3,}")


def width(s):
    return sum(2 if ud.east_asian_width(c) in "WFA" else 1 for c in s)


def text(s, where, limit=4000, optional=False):
    require(
        isinstance(s, str) and (optional or s.strip()) and not BAD.search(s),
        f"{where} 请填写有效文字",
    )
    require(width(s) <= limit, f"{where} 过长，最多 {limit} 个半角字符或约 {limit // 2} 个汉字")
    return s


def items(value, where, minimum=1):
    require(isinstance(value, list) and len(value) >= minimum, f"{where} 至少需要 {minimum} 项")
    return value


def unique_strings(values, where, minimum=1, limit=4000):
    for s in items(values, where, minimum):
        text(s, where, limit)
    require(len(set(values)) == len(values), f"{where} 含重复项")
    return values


def obj(item, where):
    require(isinstance(item, dict), f"{where} 应为对象")
    return item


def num(v, low, high, loc):
    require(
        type(v) in (int, float) and math.isfinite(v) and low <= v <= high,
        f"{loc} 需要 {low} 至 {high} 之间的有限数值",
    )


def visual(v, where):
    kind = obj(v, where).get("kind")
    require(kind in KINDS, f"{where} 图形应选用 {', '.join(KINDS)}")
    low, high = KINDS[kind]
    labels = unique_strings(
        v.get("labels", []), where + ".labels", low, 16 if kind != "contrast" else 20
    )
    require(len(labels) <= high, f"{where} 标签过多，最多 {high} 个")
    if kind == "bars":
        values = items(v.get("values"), where + ".values")
        require(len(values) == len(labels), f"{where} 数值和标签需一一对应")
        for n in values:
            num(n, 0, 1e8, where)
        require(max(values) > 0, f"{where} 需要正的最大值")
        text(v.get("unit"), where + ".unit", 12)
    elif kind == "contrast":
        pair = unique_strings(v.get("notes"), where + ".notes", 2, 28)
        require(len(pair) == 2, f"{where} 需要两条比较说明")
    elif kind == "stage":
        actors = items(v.get("actors"), where + ".actors")
        require(len(actors) <= 120, f"{where} 同屏对象过多")
        for a in actors:
            shape = obj(a, where).get("shape")
            require(
                shape in SHAPES and a.get("color", "accent") in COLORS, f"{where} 形状或颜色无效"
            )
            for k, high in (("x", 1000), ("y", 600)):
                num(a.get(k), 0, high, where + "." + k)
            for k in ("w", "h", "r", "size", "stroke"):
                if k in a:
                    num(a[k], 0, 1000, where + "." + k)
            for k in ("dx", "dy"):
                if k in a:
                    num(a[k], -1000, 1000, where + "." + k)
            for k in ("start", "end", "opacity"):
                if k in a:
                    num(a[k], 0, 1, where + "." + k)
            require(a.get("start", 0) < a.get("end", 0.78), f"{where} 动作时间顺序错误")
            if shape == "text":
                text(a.get("text"), where + ".text", 36)
            if shape == "path":
                d = text(a.get("d"), where + ".d", 1600)
                require(
                    re.fullmatch(r"[Mm][MmLlHhVvQqCcSsTtAaZz\d., +\-]*", d),
                    f"{where} 只允许 SVG 几何路径",
                )
            for flag in ("fill", "loop"):
                if flag in a:
                    require(type(a[flag]) is bool, f"{where}.{flag} 应是布尔值")


def verify_inputs(evidence, source):
    base = Path(source).resolve()
    require(base.is_dir(), "原始资料目录不存在")
    known = set()
    for sid, s in evidence["sources"].items():
        if sid == "S00":
            continue
        p = (base / s["path"]).resolve()
        require(p.is_relative_to(base) and p.is_file(), f"{sid} 原始资料缺失")
        require(digest(p) == s["sha256"], f"{sid} 原始资料改变，请重新核对")
        known.add(s["path"])
    from .intake import sources

    known.update(a["path"] for a in evidence["skipped"])
    fresh = {p.relative_to(base).as_posix() for p in sources(base)} - known
    require(not fresh, f"出现新资料，请重新整理 {sorted(fresh)[:5]}")


def validate(course, evidence, *, documents_only=False, proof=False):
    c, e = course, evidence
    require(
        obj(c, "course").get("version") == 1 and obj(e, "evidence").get("version") == 1,
        "需要格式版本 1",
    )
    text(c.get("title"), "title", 100)
    units = obj(e.get("units"), "units")
    records = obj(e.get("sources"), "sources")
    require(units and records, "缺少证据")
    actual = set()
    for key, src in records.items():
        require(re.fullmatch(r"S\d{2,}", key), f"资料编号异常 {key}")
        text(src.get("path"), key + ".path", 1000)
        for ref in unique_strings(src.get("units"), key + ".units"):
            require(
                ref in units and REF.fullmatch(ref) and ref.split("-")[0] == key,
                f"证据表不匹配 {ref}",
            )
            unit = obj(units[ref], ref)
            text(unit.get("loc"), ref + ".loc", 120)
            text(unit.get("text"), ref + ".text", 5000000, True)
            items(unit.get("flags"), ref + ".flags", 0)
            actual.add(ref)
    require(set(units) == actual, "存在游离的证据块")
    used, excluded = set(), set()
    checked = obj(c.get("checked", {}), "checked")
    for r, note in checked.items():
        require(r in units, f"复核记录指向未知证据 {r}")
        text(note, "复核记录 " + r)

    def refs(entry, where, exclude=False, exam=False):
        rs = unique_strings(entry.get("refs"), where + ".refs")
        for r in rs:
            require(r in units, f"{where} 未知证据 {r}")
            if not exclude:
                require(exam or not r.startswith("S00-"), f"{where} 题型声明不能用作知识证据")
                require(
                    (units[r]["text"].strip() and not units[r]["flags"]) or r in checked,
                    f"{where} 先查看 {r} 原图或原页，在 checked 记录核实情况",
                )
                used.add(r)
            else:
                require(r not in excluded, f"{r} 重复排除")
                excluded.add(r)
        return rs

    ex = obj(c.get("exam"), "exam")
    status = ex.get("status")
    require(
        status in {"unknown", "confirmed", "practice"},
        "exam.status 需为 unknown、confirmed 或 practice",
    )
    types = unique_strings(ex.get("types"), "exam.types", 0 if status == "unknown" else 1, 44)
    text(ex.get("note", ""), "exam.note", 800, True)
    if status == "unknown":
        require(not types, "题型未知时只做按主题自测，不填写题型")
    if status == "confirmed" or ex.get("refs"):
        refs(ex, "exam", exam=True)
    if status == "practice":
        text(ex.get("note"), "自主练习依据")
    if "S00-001" in units:
        require(
            status == "confirmed"
            and set(types) == set(units["S00-001"]["text"].split("、"))
            and "S00-001" in ex.get("refs", []),
            "题型必须与用户明确指定的范围一致",
        )
    ids, seen_types, qids = set(), set(), set()
    total = 0
    for ch in items(c.get("chapters"), "chapters"):
        cid = obj(ch, "chapter").get("id", "")
        require(IDENT.fullmatch(cid) and cid not in ids, f"章节编号无效或重复 {cid}")
        ids.add(cid)
        text(ch.get("title"), cid + ".title", 96)
        text(ch.get("focus"), cid + ".focus", 260)
        local = set()
        for p in items(ch.get("points"), cid + ".points"):
            pid = obj(p, cid).get("id", "")
            require(IDENT.fullmatch(pid) and pid not in ids, f"知识点编号应全课唯一 {pid}")
            ids.add(pid)
            local.add(pid)
            total += 1
            for k, limit in (("title", 40), ("core", 260), ("trap", 340), ("prompt", 230)):
                text(p.get(k), pid + "." + k, limit)
            unique_strings(p.get("detail"), pid + ".detail", 1, 850)
            text(p.get("voice", ""), pid + ".voice", 520, True)
            text(p.get("recall", ""), pid + ".recall", 540, True)
            require(p.get("level") in LEVELS, f"{pid} level 需为重点、理解或补充")
            refs(p, pid)
            if not documents_only:
                text(p.get("caption"), pid + ".caption", 68)
                visual(p.get("visual"), pid + ".visual")
        for i, q in enumerate(
            items(ch.get("questions"), cid + ".questions", int(bool(types) and not proof)), 1
        ):
            where = f"{cid} 第{i}题"
            kind = obj(q, where).get("kind")
            require(kind in types, f"{where} 出现未许可的题型 {kind}")
            seen_types.add(kind)
            text(q.get("prompt"), where + " 题干", 1300)
            require(q["prompt"] not in qids, f"{where} 题干重复")
            qids.add(q["prompt"])
            links = unique_strings(q.get("points"), where + ".points")
            require(set(links) <= local, f"{where} 请链接本章真实知识点")
            refs(q, where)
            text(q.get("answer"), where + " 参考答案", 4000)
            unique_strings(q.get("criteria"), where + ".criteria", 1, 680)
            if "选择" in kind or kind in ("单选", "多选", "MCQ") or "choices" in q:
                choices = unique_strings(q.get("choices"), where + " 选项", 2, 440)
                require(len(choices) <= 10, f"{where} 选项过多")
                correct = unique_strings(q.get("correct"), where + " 正确选项")
                require(
                    set(correct) <= set("ABCDEFGHIJ"[: len(choices)]), f"{where} 正确选项超出范围"
                )
                if "单" in kind:
                    require(len(correct) == 1, f"{where} 单选必须只有一项")
                if "多" in kind:
                    require(len(correct) > 1, f"{where} 多选需要至少两项")
    require(proof or seen_types == set(types), f"有题型未练到 {sorted(set(types) - seen_types)}")
    for skip in items(c.get("excluded", []), "excluded", 0):
        text(obj(skip, "excluded").get("reason"), "排除理由", 500)
        refs(skip, "excluded", exclude=True)
    require(not used & excluded, f"证据既引用又排除 {sorted(used & excluded)[:8]}")
    missing = actual - used - excluded
    require(
        proof or not missing,
        f"还有 {len(missing)} 块资料未交代，请引用或写明排除理由 {sorted(missing)[:10]}",
    )
    issues = unique_strings(c.get("issues", []), "issues", 0, 800)
    unhandled = [a for a in e.get("skipped", []) if not a["reason"].startswith("逐字节重复")]
    require(not unhandled or issues, "存在未读文件，请在 issues 说明影响")
    return dict(
        chapters=len(c["chapters"]),
        points=total,
        questions=len(qids),
        cited=len(used),
        excluded=len(excluded),
        issues=len(issues),
        skipped=len(e.get("skipped", [])),
    )


def load(work, source=None, *, documents_only=False, proof=None):
    path = Path(work)
    c, e = read_json(path / "course.json"), read_json(path / "evidence.json")
    if source:
        verify_inputs(e, source)
    try:
        if proof is not None:
            require(type(proof) is int and 1 <= proof <= len(c["chapters"]), "校样章序号超出范围")
            c["chapters"] = [c["chapters"][proof - 1]]
            c["title"] = f"样章 {proof:02d}　" + c["title"]
            c["issues"] = [
                f"本校样只检查原课程第 {proof} 个章节。其他章节、完整题型覆盖和全课证据去向仍待核对。",
                *c.get("issues", []),
            ]
        result = validate(c, e, documents_only=documents_only, proof=proof is not None)
    except (TypeError, KeyError, AttributeError) as exc:
        raise ReviewError(f"检查 JSON 字段类型 {exc}") from exc
    return c, e, result

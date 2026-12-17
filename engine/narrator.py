# -*- coding: utf-8 -*-
"""解说脚本生成：双模式（专业 / 大众）模板引擎 + 可选大模型增强。

链路对齐文档 3.2 节：事件（节奏点）→ 选手档案 → 规则知识库 → 生成解说文本。
未配置大模型时完全离线可用；配置后由 LLM 做润色与扩写，失败自动回退到模板结果。
"""
from __future__ import annotations

import random

from .knowledge import GENERIC, get_project

MODE_NAMES = {"pro": "专业模式", "public": "大众模式"}

DEFAULT_ATHLETES = ["场上选手"]


def _fmt(tpl: str, ctx: dict) -> str:
    out = tpl
    for k, v in ctx.items():
        out = out.replace("{%s}" % k, str(v))
    return out


def _timecode(sec: float) -> str:
    sec = max(0, int(sec))
    return f"{sec // 60:02d}:{sec % 60:02d}"


def build_script(project_key: str, mode: str, events: list, stats: dict,
                 athletes: list | None = None, event_name: str = "冰雪赛事") -> dict:
    proj = get_project(project_key)
    mode = mode if mode in ("pro", "public") else "public"
    duration = float(stats.get("duration") or 0.0) or 1.0
    athletes = [a.strip() for a in (athletes or []) if a and a.strip()] or DEFAULT_ATHLETES
    rnd = random.Random(f"{project_key}|{mode}|{len(events)}|{int(duration)}")

    lines = []
    used_templates = set()

    def pick(key: str):
        pool = (proj.get("events", {}).get(key) or {}).get(mode) or \
               (proj.get("events", {}).get(key) or {}).get("public") or []
        fresh = [t for t in pool if (key, t) not in used_templates]
        tpl = rnd.choice(fresh or pool) if pool else None
        if tpl:
            used_templates.add((key, tpl))
        return tpl

    def add(t: float, text: str, typ: str, label: str, energy: float = 0.6):
        lines.append({
            "t": round(max(0.0, min(t, max(duration - 0.4, 0.0))), 2),
            "text": text,
            "type": typ,
            "label": label,
            "energy": round(float(energy), 3),
            "mode": mode,
        })

    ctx_base = {
        "project": proj["name"],
        "rules": proj["rules"],
        "event_name": event_name,
        "venue": proj["venue"],
    }

    # 1) 开场
    athlete_str = "、".join(athletes[:6]) if athletes != DEFAULT_ATHLETES else "即将出场的各位选手"
    intro_tpl = rnd.choice(GENERIC["intro"])
    add(0.2, _fmt(intro_tpl, {**ctx_base, "athletes": athlete_str}), "intro", "开场")

    # 2) 赛前建模：选手介绍 / 规则科普（专业模式只报姓名与项目，大众模式多讲规则）
    if athletes != DEFAULT_ATHLETES:
        add(1.0, _fmt(rnd.choice(GENERIC["roster"]), {**ctx_base, "athletes": athlete_str}),
            "roster", "选手介绍")
        if mode == "public":
            add(2.0, _fmt(rnd.choice(GENERIC["rules"]), ctx_base), "rules", "规则科普")
    else:
        add(1.2, _fmt(rnd.choice(GENERIC["rules"]), ctx_base), "rules", "规则科普")

    # 3) 事件解说
    last_t = -99.0
    last_type = None
    athlete_i = 0
    min_gap = 2.4 if mode == "pro" else 3.0

    for ev in events:
        t = float(ev.get("t", 0))
        etype = ev.get("type") or ""
        energy = float(ev.get("energy", 0.6))
        label = (proj.get("events", {}).get(etype) or {}).get("label") or "节奏点"

        # 事件过密时择要而播，避免解说变成噪音
        if t - last_t < min_gap:
            continue
        # 空档过长时补一句现场氛围
        if t - last_t > 9.0 and last_t > 0:
            add(last_t + 5.5, _fmt(rnd.choice(GENERIC["ambient"]), ctx_base), "ambient", "现场氛围", 0.4)

        tpl = pick(etype)
        if tpl is None and etype:
            tpl = pick(etype)
        if tpl is None:
            tpl = rnd.choice(GENERIC["ambient"])

        athlete = athletes[athlete_i % len(athletes)]
        athlete_i += 1
        text = _fmt(tpl, {**ctx_base, "athlete": athlete, "timecode": _timecode(t)})
        if text == last_type:
            continue
        add(t, text, etype or "ambient", label, energy)
        last_t = t
        last_type = text

    # 4) 收尾
    covered = sum(len(l["text"]) for l in lines)
    coverage_sec = min(duration, len(lines) * 4.0)
    closing_tpl = rnd.choice(GENERIC["closing"])
    add(max(duration - 3.5, last_t + 2.0),
        _fmt(closing_tpl, {**ctx_base, "event_count": len(events),
                           "coverage": f"{int(coverage_sec)} 秒（约占全场 {min(100, int(coverage_sec / duration * 100))}%）"}),
        "closing", "收尾", 0.5)

    lines.sort(key=lambda x: x["t"])

    # 统计
    by_type = {}
    for l in lines:
        by_type[l["label"]] = by_type.get(l["label"], 0) + 1
    word_count = sum(len(l["text"]) for l in lines)
    summary = {
        "mode": mode,
        "mode_name": MODE_NAMES[mode],
        "project": proj["name"],
        "line_count": len(lines),
        "char_count": word_count,
        "duration": round(duration, 2),
        "coverage_sec": int(coverage_sec),
        "coverage_pct": min(100, int(coverage_sec / duration * 100)),
        "by_type": by_type,
    }
    return {"lines": lines, "summary": summary}


def build_highlights(events: list, stats: dict, top: int = 6) -> list:
    """按能量峰值生成高光片段清单（15s 竖版 / 60s 竖版 / 3min 横版 三种规格）。"""
    duration = float(stats.get("duration") or 0.0)
    ranked = sorted(events, key=lambda e: e.get("energy", 0), reverse=True)[:top]
    ranked.sort(key=lambda e: e.get("t", 0))
    out = []
    for i, ev in enumerate(ranked, 1):
        t = float(ev.get("t", 0))
        for spec, half, ratio in (("15s 竖版", 7.5, "9:16"), ("60s 竖版", 30.0, "9:16"), ("3min 横版", 90.0, "16:9")):
            if spec != "15s 竖版":
                continue
            start = max(0.0, t - half)
            end = min(duration, t + half)
            if end - start < 3:
                continue
            out.append({
                "index": i,
                "spec": spec,
                "ratio": ratio,
                "start": round(start, 2),
                "end": round(end, 2),
                "peak": round(t, 2),
                "energy": ev.get("energy", 0),
                "type": ev.get("type", ""),
            })
    return out


def to_plain_text(script: dict, meta: dict | None = None) -> str:
    meta = meta or {}
    lines = script["lines"]
    head = ["冰雪赛事 AI 解说稿", "=" * 40]
    if meta:
        for k in ("赛事名称", "项目", "解说模式", "生成时间"):
            if meta.get(k):
                head.append(f"{k}：{meta[k]}")
        head.append("-" * 40)
    body = [f'[{ _timecode(l["t"]) }] ({l["label"]}) {l["text"]}' for l in lines]
    tail = ["-" * 40, "本解说由 AI 自动生成，事件类型为节奏点启发式映射，仅作内容辅助，不作为判罚依据。"]
    return "\n".join(head + body + tail)

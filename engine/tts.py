# -*- coding: utf-8 -*-
"""语音合成：优先 edge-tts（自然度更好，需联网），失败由前端浏览器语音兜底。"""
from __future__ import annotations

import asyncio
import hashlib
import os

VOICES = [
    {"id": "zh-CN-YunyangNeural", "name": "云扬 · 男声·专业播报", "default": True},
    {"id": "zh-CN-YunjianNeural", "name": "云健 · 男声·激情解说"},
    {"id": "zh-CN-XiaoxiaoNeural", "name": "晓晓 · 女声·亲切自然"},
    {"id": "zh-CN-XiaoyiNeural", "name": "晓伊 · 女声·活力"},
    {"id": "zh-CN-liaoning-XiaobeiNeural", "name": "晓北 · 女声·东北口音"},
]


def _cache_name(text: str, voice: str, rate: str) -> str:
    raw = f"{text}|{voice}|{rate}".encode("utf-8")
    return hashlib.md5(raw).hexdigest() + ".mp3"


async def _synth(text: str, voice: str, rate: str, out_path: str) -> None:
    import edge_tts
    communicate = edge_tts.Communicate(text, voice, rate=rate)
    await communicate.save(out_path)


def synthesize(text: str, out_dir: str, voice: str = "zh-CN-YunyangNeural", rate: str = "+0%") -> dict:
    """合成单句语音，返回 {ok, url/error, cached}。不抛异常，保证主流程不中断。"""
    text = (text or "").strip()
    if not text:
        return {"ok": False, "error": "文本为空"}
    os.makedirs(out_dir, exist_ok=True)
    name = _cache_name(text, voice, rate)
    path = os.path.join(out_dir, name)
    if os.path.exists(path) and os.path.getsize(path) > 512:
        return {"ok": True, "file": name, "cached": True}
    try:
        asyncio.run(_synth(text, voice, rate, path))
    except Exception as exc:  # noqa: BLE001 网络不可用等
        return {"ok": False, "error": f"语音合成不可用（{type(exc).__name__}），已自动切换为浏览器语音"}
    if not os.path.exists(path) or os.path.getsize(path) < 512:
        return {"ok": False, "error": "语音合成结果异常，已切换为浏览器语音"}
    return {"ok": True, "file": name, "cached": False}

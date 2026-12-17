# -*- coding: utf-8 -*-
"""视频分析引擎：基于帧间运动能量、亮度、色彩饱和度与场景切换的节奏点识别。

说明（合规边界）：
本模块只做"画面上真实可测"的指标计算——帧间差分得到运动强度、亮度、饱和度、
场景切换次数。事件类型（起跳/过门/冲线等）是在运动能量峰值的基础上，按项目事件池做的
启发式映射，用于驱动解说节奏，不构成对具体技术动作的精确识别，更不对判罚作出任何结论。
"""
from __future__ import annotations

import math
import os

import cv2
import numpy as np


def _probe(path: str) -> dict:
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise RuntimeError("无法打开视频文件，请确认格式是否受支持（建议 MP4/H.264）")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    if not (1 <= fps <= 240):
        fps = 25.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    cap.release()
    duration = total / fps if total else 0.0
    return {"fps": fps, "frames": total, "width": width, "height": height, "duration": duration}


def _sample_frames(path: str, sample_fps: float, max_samples: int = 2400):
    """按时间间隔抽帧，返回 (times, metrics) 。为了速度采用跳帧读取。"""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise RuntimeError("无法打开视频文件")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    if total <= 0:
        cap.release()
        raise RuntimeError("该视频帧数信息缺失，可能是不完整的视频文件")

    step = max(1, int(round(fps / max(sample_fps, 0.5))))
    # 极端长视频时进一步降采样，保证分析时长可控
    if total / step > max_samples:
        step = int(math.ceil(total / max_samples))

    times, motion, bright, sat = [], [], [], []
    prev = None
    idx = 0
    while idx < total:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            break
        small = cv2.resize(frame, (160, 90), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (5, 5), 0)
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        if prev is not None:
            diff = cv2.absdiff(gray, prev)
            times.append(idx / fps)
            motion.append(float(diff.mean()))
            bright.append(float(gray.mean()))
            sat.append(float(hsv[:, :, 1].mean()))
        prev = gray
        idx += step
    cap.release()
    return times, np.asarray(motion, dtype=np.float32), np.asarray(bright, dtype=np.float32), np.asarray(sat, dtype=np.float32)


def _smooth(arr: np.ndarray, win: int = 3) -> np.ndarray:
    if arr.size == 0:
        return arr
    win = max(1, min(win, arr.size))
    kernel = np.ones(win, dtype=np.float32) / win
    return np.convolve(arr, kernel, mode="same")


def _normalize(arr: np.ndarray) -> np.ndarray:
    if arr.size == 0:
        return arr
    lo = float(np.percentile(arr, 5))
    hi = float(np.percentile(arr, 97))
    if hi - lo < 1e-6:
        hi = lo + 1e-6
    out = (arr - lo) / (hi - lo)
    return np.clip(out, 0.0, 1.0)


def _find_peaks(times, energy, duration, min_gap=1.2, threshold=0.52, limit=26):
    peaks = []
    n = energy.size
    for i in range(1, n - 1):
        if energy[i] >= energy[i - 1] and energy[i] >= energy[i + 1] and energy[i] >= threshold:
            peaks.append({"index": i, "t": float(times[i]), "v": float(energy[i])})
    # 时间上做非极大值抑制
    peaks.sort(key=lambda p: p["v"], reverse=True)
    kept = []
    for p in peaks:
        if all(abs(p["t"] - q["t"]) >= min_gap for q in kept):
            kept.append(p)
        if len(kept) >= limit:
            break
    kept.sort(key=lambda p: p["t"])
    return kept


def _assign_event_types(peaks, duration, project_key: str, pool):
    """把能量峰值映射到项目事件池，保证节奏分布合理且尽量不连续重复。"""
    if not peaks or not pool:
        return peaks

    order = [e["key"] for e in pool]
    start_key = "start" if "start" in order else ("depart" if "depart" in order else None)
    finish_key = "finish" if "finish" in order else ("goal" if "goal" in order else ("score" if "score" in order else None))
    mid_pool = [k for k in order if k not in (start_key, finish_key)]
    # 优先体现高能量事件
    high_energy_pool = [k for k in ("air", "jump", "launch", "spin", "pass", "shot", "takeout") if k in mid_pool]
    reverse_high = [k for k in ("crash", "fall", "miss", "penalty", "contact") if k in order]

    used_last = None
    gi = 0
    for p in peaks:
        frac = p["t"] / duration if duration else 0
        key = None
        if start_key and frac < 0.07:
            key = start_key
        elif finish_key and frac > 0.93:
            key = finish_key
        elif p["v"] > 0.86 and high_energy_pool:
            key = high_energy_pool[gi % len(high_energy_pool)]
            gi += 1
        elif mid_pool:
            key = mid_pool[gi % len(mid_pool)]
            gi += 1
        else:
            key = order[0]

        if key == used_last and len(mid_pool) > 1:
            alt = [k for k in (mid_pool or order) if k != used_last]
            if alt:
                key = alt[gi % len(alt)]
                gi += 1
        used_last = key
        p["type"] = key
    return peaks


def analyze_video(path: str, project_key: str, pool, sample_fps: float = 4.0) -> dict:
    info = _probe(path)
    duration = info["duration"]
    times, motion, bright, sat = _sample_frames(path, sample_fps)
    if motion.size < 4:
        raise RuntimeError("视频过短或读取失败，无法完成节奏分析（建议时长不少于 5 秒）")

    motion_s = _smooth(motion, 3)
    energy = _normalize(motion_s)

    # 场景切换：运动强度相对局部均值突增
    local_mean = float(np.mean(energy)) or 1e-6
    cuts = int(np.sum((energy[1:] > max(0.55, local_mean * 2.2)) & (energy[:-1] < max(0.3, local_mean))))

    peaks = _find_peaks(times, energy, duration)
    peaks = _assign_event_types(peaks, duration, project_key, pool)

    # 能量曲线降采样给前端绘制
    target = 300
    if energy.size > target:
        idx = np.linspace(0, energy.size - 1, target).astype(int)
        curve = [{"t": round(float(times[i]), 2), "v": round(float(energy[i]), 3),
                  "b": round(float(_normalize(bright)[i]), 3)} for i in idx]
    else:
        bn = _normalize(bright)
        curve = [{"t": round(float(times[i]), 2), "v": round(float(energy[i]), 3),
                  "b": round(float(bn[i]), 3)} for i in range(energy.size)]

    key_events = [{"t": round(p["t"], 2), "energy": round(p["v"], 3), "type": p.get("type", "")} for p in peaks]

    avg = float(np.mean(energy)) if energy.size else 0.0
    peak = float(np.max(energy)) if energy.size else 0.0
    stats = {
        "duration": round(duration, 2),
        "fps": round(info["fps"], 2),
        "resolution": f'{info["width"]}×{info["height"]}',
        "frames": info["frames"],
        "sample_points": int(motion.size),
        "avg_intensity": round(avg * 100, 1),
        "peak_intensity": round(peak * 100, 1),
        "scene_cuts": cuts,
        "key_events": len(key_events),
        "event_rate": round(len(key_events) / (duration / 60.0), 1) if duration > 0 else 0.0,
        "brightness": round(float(np.mean(bright)), 1) if bright.size else 0.0,
        "saturation": round(float(np.mean(sat)), 1) if sat.size else 0.0,
        "size_mb": round(os.path.getsize(path) / 1048576.0, 2) if os.path.exists(path) else 0.0,
    }
    return {"info": info, "curve": curve, "events": key_events, "stats": stats}

# -*- coding: utf-8 -*-
"""雪语 · AI 冰雪赛事解说台  ——  本地可运行的服务端

启动：双击「启动解说台.bat」，或在本目录执行  python app.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import uuid
import webbrowser
from datetime import datetime
from pathlib import Path
from threading import Timer

from flask import Flask, jsonify, render_template, request, send_from_directory

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "runtime_data"
UPLOAD_DIR = DATA_DIR / "uploads"
AUDIO_DIR = DATA_DIR / "audio"
EXPORT_DIR = DATA_DIR / "exports"
for d in (UPLOAD_DIR, AUDIO_DIR, EXPORT_DIR):
    d.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(BASE_DIR))

from engine import analyzer, narrator, tts  # noqa: E402
from engine.knowledge import EVENT_COLORS, PROJECTS, project_options  # noqa: E402

app = Flask(__name__, static_folder="static", template_folder="templates")
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024 * 1024  # 2GB

ALLOWED_EXT = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm", ".flv", ".wmv"}

# 已上传视频的索引（进程内）
VIDEO_INDEX: dict[str, dict] = {}


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/health")
def health():
    try:
        import cv2  # noqa: F401
        ok = True
        msg = "分析引擎就绪"
    except Exception as exc:  # noqa: BLE001
        ok = False
        msg = f"分析引擎异常：{exc}"
    return jsonify({"ok": ok, "message": msg, "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})


@app.get("/api/projects")
def projects():
    return jsonify({
        "projects": [
            {
                **p,
                "venue": PROJECTS[p["key"]]["venue"],
                "rules": PROJECTS[p["key"]]["rules"],
                "events": [
                    {"key": k, "label": v["label"], "color": EVENT_COLORS.get(k, "#5ee0ff")}
                    for k, v in PROJECTS[p["key"]]["events"].items()
                ],
            }
            for p in project_options()
        ],
        "voices": tts.VOICES,
    })


@app.post("/api/upload")
def upload():
    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify({"ok": False, "error": "没有接收到视频文件"}), 400
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXT:
        return jsonify({"ok": False, "error": f"暂不支持 {ext} 格式，请上传 mp4 / mov / mkv / webm 视频"}), 400

    vid = uuid.uuid4().hex[:12]
    save_path = UPLOAD_DIR / f"{vid}{ext}"
    file.save(str(save_path))
    size_mb = round(save_path.stat().st_size / 1048576.0, 2)

    try:
        info = analyzer._probe(str(save_path))  # noqa: SLF001 复用探针
    except Exception as exc:  # noqa: BLE001
        try:
            save_path.unlink()
        except OSError:
            pass
        return jsonify({"ok": False, "error": f"视频读取失败：{exc}"}), 400

    if info["duration"] < 3:
        return jsonify({"ok": False, "error": "视频时长过短（需 ≥ 3 秒），无法生成解说"}), 400

    VIDEO_INDEX[vid] = {"path": str(save_path), "name": file.filename, "size_mb": size_mb, **info}
    return jsonify({
        "ok": True,
        "video_id": vid,
        "name": file.filename,
        "size_mb": size_mb,
        "duration": round(info["duration"], 2),
        "resolution": f'{info["width"]}×{info["height"]}',
        "url": f"/media/{vid}",
    })


@app.get("/media/<vid>")
def media(vid: str):
    item = VIDEO_INDEX.get(vid)
    if not item:
        return jsonify({"ok": False, "error": "视频不存在或服务已重启，请重新上传"}), 404
    return send_from_directory(str(UPLOAD_DIR), Path(item["path"]).name, conditional=True)


@app.post("/api/generate")
def generate():
    payload = request.get_json(force=True, silent=True) or {}
    vid = payload.get("video_id")
    item = VIDEO_INDEX.get(vid)
    if not item:
        return jsonify({"ok": False, "error": "视频不存在或服务已重启，请重新上传"}), 400

    project_key = payload.get("project") or "short_track"
    if project_key not in PROJECTS:
        project_key = "short_track"
    mode = payload.get("mode") or "public"
    athletes = payload.get("athletes") or []
    if isinstance(athletes, str):
        athletes = [a for a in athletes.replace("，", ",").replace("\n", ",").split(",")]
    event_name = (payload.get("event_name") or "").strip() or f"{PROJECTS[project_key]['name']}赛事"

    pool = [{"key": k, "label": v["label"]} for k, v in PROJECTS[project_key]["events"].items()]
    t0 = time.time()
    try:
        analysis = analyzer.analyze_video(item["path"], project_key, pool)
    except Exception as exc:  # noqa: BLE001
        return jsonify({"ok": False, "error": f"视频分析失败：{exc}"}), 500

    script = narrator.build_script(project_key, mode, analysis["events"], analysis["stats"],
                                   athletes=athletes, event_name=event_name)
    highlights = narrator.build_highlights(analysis["events"], analysis["stats"])
    elapsed = round(time.time() - t0, 2)

    return jsonify({
        "ok": True,
        "video": {"id": vid, "name": item["name"], "url": f"/media/{vid}"},
        "project": {
            "key": project_key,
            "name": PROJECTS[project_key]["name"],
            "icon": PROJECTS[project_key]["icon"],
            "venue": PROJECTS[project_key]["venue"],
            "tagline": PROJECTS[project_key]["tagline"],
        },
        "stats": analysis["stats"],
        "curve": analysis["curve"],
        "events": analysis["events"],
        "script": script["lines"],
        "summary": script["summary"],
        "highlights": highlights,
        "event_meta": pool,
        "colors": EVENT_COLORS,
        "elapsed": elapsed,
        "event_name": event_name,
    })


@app.post("/api/tts")
def api_tts():
    payload = request.get_json(force=True, silent=True) or {}
    text = payload.get("text", "")
    voice = payload.get("voice") or "zh-CN-YunyangNeural"
    rate = payload.get("rate") or "+0%"
    result = tts.synthesize(text, str(AUDIO_DIR), voice=voice, rate=rate)
    if result.get("ok"):
        result["url"] = f"/audio/{result['file']}"
    return jsonify(result)


@app.get("/audio/<name>")
def audio(name: str):
    return send_from_directory(str(AUDIO_DIR), name, conditional=True)


@app.post("/api/export")
def export():
    payload = request.get_json(force=True, silent=True) or {}
    lines = payload.get("script") or []
    stats = payload.get("stats") or {}
    meta = payload.get("meta") or {}
    if not lines:
        return jsonify({"ok": False, "error": "暂无解说稿可导出"}), 400

    script = {"lines": lines}
    text_meta = {
        "赛事名称": meta.get("event_name", ""),
        "项目": meta.get("project", ""),
        "解说模式": "专业模式" if meta.get("mode") == "pro" else "大众模式",
        "生成时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    body = narrator.to_plain_text(script, text_meta)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe = "".join(c for c in (meta.get("event_name") or "冰雪赛事") if c not in '\\/:*?"<>|')[:24]
    txt_path = EXPORT_DIR / f"解说稿_{safe}_{stamp}.txt"
    json_path = EXPORT_DIR / f"解说数据_{safe}_{stamp}.json"
    txt_path.write_text(body, encoding="utf-8")
    json_path.write_text(json.dumps({"meta": meta, "stats": stats, "script": lines},
                                    ensure_ascii=False, indent=2), encoding="utf-8")
    return jsonify({"ok": True, "txt": str(txt_path), "json": str(json_path)})


@app.errorhandler(413)
def too_large(_):
    return jsonify({"ok": False, "error": "视频文件过大（上限 2GB）"}), 413


def open_browser(url: str):
    if os.environ.get("XUEYU_NO_BROWSER"):
        return
    try:
        webbrowser.open(url)
    except Exception:  # noqa: BLE001
        pass


if __name__ == "__main__":
    port = int(os.environ.get("XUEYU_PORT", "8777"))
    url = f"http://127.0.0.1:{port}"
    print("=" * 58)
    print("  雪语 · AI 冰雪赛事解说台")
    print(f"  访问地址：{url}")
    print("  关闭窗口即可停止服务")
    print("=" * 58)
    Timer(1.2, lambda: open_browser(url)).start()
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)

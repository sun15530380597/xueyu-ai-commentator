# -*- coding: utf-8 -*-
"""雪语 · AI 冰雪赛事解说台 —— 生产环境入口（公网部署用）

与 app.py 的区别：
1. 不自动打开浏览器；
2. 监听 0.0.0.0，端口优先读取云平台注入的 PORT 环境变量（未注入时回退 8000）；
3. 同时导出 `app` 与 `application`，兼容 gunicorn / uWSGI / WSGI 平台约定。

用法：
    gunicorn -c gunicorn.conf.py wsgi:app
    python wsgi.py            # 仅用于本机模拟线上环境
"""
from __future__ import annotations

import os

from app import app  # noqa: F401  Flask 实例（app.py 内部已完成目录初始化与引擎导入）

# 平台通用约定：部分 PaaS 以 wsgi:application 作为默认入口
application = app


if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT") or os.environ.get("XUEYU_PORT") or "8000")
    print("=" * 58)
    print("  雪语 · AI 冰雪赛事解说台（生产模式）")
    print(f"  监听地址：http://{host}:{port}")
    print("=" * 58)
    app.run(host=host, port=port, debug=False, threaded=True)

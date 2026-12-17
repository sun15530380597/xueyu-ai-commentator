# -*- coding: utf-8 -*-
"""gunicorn 生产配置：gunicorn -c gunicorn.conf.py wsgi:app

⚠ 关键约束：本应用把「已上传视频索引（VIDEO_INDEX）」保存在进程内存中。
   因此 worker 数必须固定为 1，并发能力靠线程（gthread）提供。
   若把 workers 调大，上传后切换进程会出现 /media/<vid> 404。
"""
import os

# 监听地址：云平台通常通过 PORT 环境变量注入端口
bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"

# 单进程 + 多线程：保证内存索引一致
workers = 1
threads = int(os.environ.get("XUEYU_THREADS", "8"))
worker_class = "gthread"

# 视频分析可能耗时较长，超时放宽到 10 分钟
timeout = int(os.environ.get("XUEYU_TIMEOUT", "600"))
graceful_timeout = 30
keepalive = 5

# 大文件上传：不限制请求体（真正的 2GB 上限由 Flask 的 MAX_CONTENT_LENGTH 控制）
limit_request_line = 0
limit_request_field_size = 0

# 日志输出到标准输出，交给 docker logs / journalctl / 平台日志收集
accesslog = "-"
errorlog = "-"
loglevel = os.environ.get("XUEYU_LOGLEVEL", "info")
access_log_format = '%({x-forwarded-for}i)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s "%(f)s" %(D)sus'

# 预加载应用，缩短响应首个请求的延迟
preload_app = True

# 进程名便于 ps / top 识别
proc_name = "xueyu-ai-commentator"

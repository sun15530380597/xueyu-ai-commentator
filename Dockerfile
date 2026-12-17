# 雪语 · AI 冰雪赛事解说台 —— 容器镜像
# 构建：docker build -t xueyu-ai-commentator .
# 运行：docker run -d -p 8000:8000 -v xueyu_data:/app/runtime_data --name xueyu xueyu-ai-commentator
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Shanghai \
    PORT=8000 \
    XUEYU_NO_BROWSER=1 \
    XUEYU_THREADS=8 \
    XUEYU_TIMEOUT=600

WORKDIR /app

# opencv-python-headless 所需的少量系统库（不含任何图形界面依赖）
RUN apt-get update \
 && apt-get install -y --no-install-recommends libglib2.0-0 libstdc++6 \
 && rm -rf /var/lib/apt/lists/*

COPY requirements-prod.txt ./
RUN pip install --upgrade pip && pip install -r requirements-prod.txt

COPY . .

# 运行数据目录（上传视频 / 合成音频 / 导出稿件），建议挂载为持久卷
RUN mkdir -p runtime_data/uploads runtime_data/audio runtime_data/exports

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os,urllib.request;urllib.request.urlopen(f\"http://127.0.0.1:{os.environ.get('PORT','8000')}/api/health\", timeout=4)" || exit 1

CMD ["sh", "-c", "exec gunicorn -c gunicorn.conf.py wsgi:app"]

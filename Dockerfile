FROM python:3.12-slim AS base
# TZ dạng POSIX để "hôm nay" và "tháng này" tính theo giờ Việt Nam
ENV PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TZ="<+07>-7" \
    STUDIO_WAN_PYTHON=/usr/local/bin/python STUDIO_SECRET_FILE=/app/secret/master.key
WORKDIR /app
COPY requirements-docker.txt .
RUN pip install --no-cache-dir -r requirements-docker.txt

# Chỉ để chạy kiểm thử: docker build --target test -t muse-studio-test .
FROM base AS test
RUN pip install --no-cache-dir httpx==0.29.0 pytest==9.2.0
COPY pytest.ini ./
COPY backend ./backend
COPY frontend ./frontend
COPY tests ./tests

FROM base AS app
RUN useradd --system --uid 10001 studio && mkdir -p storage secret && chown studio storage secret && chmod 700 secret
COPY backend ./backend
COPY frontend ./frontend
USER studio
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/health', timeout=4)"]
CMD ["python", "backend/docker_run.py"]

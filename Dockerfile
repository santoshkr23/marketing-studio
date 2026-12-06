FROM node:22-bookworm-slim AS renderer-deps
WORKDIR /src/renderer
COPY renderer/package*.json ./
RUN npm ci --no-audit --no-fund

FROM python:3.12-slim-bookworm AS api
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
RUN groupadd --gid 10001 studio && useradd --uid 10001 --gid studio --create-home studio \
    && install -d -o studio -g studio /data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY studio ./studio
COPY migrations ./migrations
USER studio
CMD ["uvicorn", "studio.api:app", "--host", "0.0.0.0", "--port", "8090"]

FROM api AS worker
USER root
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright ARTIFACTS_DIR=/data CHROMIUM_PATH=/usr/bin/chromium
RUN apt-get update && apt-get install -y --no-install-recommends \
    chromium ffmpeg espeak-ng fonts-noto-core fonts-noto-cjk fonts-noto-color-emoji ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir piper-tts==1.9.0 \
    && playwright install ffmpeg && chmod -R a+rX /opt/playwright
COPY --from=renderer-deps /usr/local/bin/node /usr/local/bin/node
COPY --from=renderer-deps --chown=studio:studio /src/renderer/node_modules /app/renderer/node_modules
COPY renderer/*.jsx /app/renderer/
USER studio
CMD ["celery", "-A", "studio.jobs", "worker", "-Q", "render", "--concurrency=1", "--loglevel=WARNING"]

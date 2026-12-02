FROM python:3.11-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    DISPLAY=:99

RUN apt-get update && apt-get install -y --no-install-recommends \
        chromium xvfb x11vnc novnc websockify ffmpeg \
        fonts-liberation fonts-noto-color-emoji \
        procps tini ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY core/ core/
COPY tasks/ tasks/
COPY run.py entrypoint.sh ./
RUN chmod +x entrypoint.sh && mkdir -p /data/recordings

EXPOSE 6080 5900 9222

ENTRYPOINT ["/usr/bin/tini", "--", "./entrypoint.sh"]

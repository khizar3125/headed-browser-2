#!/bin/bash
set -e

RES=${RESOLUTION:-1920x1080x24}

# Mobile device profiles get a portrait screen so recordings come out phone-shaped
case "${DEVICE:-desktop-linux}" in
  pixel-7)    RES=412x975x24 ;;
  galaxy-s23) RES=360x840x24 ;;
  iphone-14)  RES=390x904x24 ;;
esac

W=$(echo "$RES" | cut -dx -f1)
H=$(echo "$RES" | cut -dx -f2)
SIZE=${W}x${H}

echo "[entrypoint] Xvfb starting ($RES)..."
Xvfb :99 -screen 0 "$RES" -ac +extension RANDR &
sleep 2

echo "[entrypoint] VNC + noVNC starting (noVNC -> http://localhost:6080/vnc.html)..."
x11vnc -display :99 -forever -shared -rfbport 5900 -nopw -quiet &
websockify --web /usr/share/novnc 6080 localhost:5900 &

echo "[entrypoint] Chromium starting (CDP :9222)..."
chromium \
  --remote-debugging-port=9222 \
  --user-data-dir=/data/chrome-profile \
  --window-size=${W},$((H - 40)) \
  --no-first-run --no-default-browser-check \
  --disable-blink-features=AutomationControlled \
  --disable-dev-shm-usage --no-sandbox \
  about:blank &

for i in $(seq 1 30); do
  if curl -s http://localhost:9222/json/version >/dev/null 2>&1; then
    echo "[entrypoint] Chrome CDP ready."
    break
  fi
  sleep 1
done

mkdir -p /data/recordings
if [ "${RECORD:-1}" = "1" ]; then
  echo "[entrypoint] Screen recording -> /data/recordings (1 hour segments)..."
  ffmpeg -y -f x11grab -framerate 15 -video_size "$SIZE" -i :99 \
    -c:v libx264 -preset veryfast -crf 26 -pix_fmt yuv420p \
    -f segment -segment_time 3600 -reset_timestamps 1 \
    /data/recordings/session_%02d.mp4 &
fi

echo "[entrypoint] Ready. noVNC: :6080 | CDP: :9222 | VNC: :5900"
tail -f /dev/null

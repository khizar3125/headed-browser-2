#!/bin/bash
# No-root sandbox bootstrap: user-level rootfs + Xvfb + Tor + free solvers.
# Debian/Ubuntu amd64, Python 3.10+. No root access required.
set -e
cd "$(dirname "$0")/.."

export APT_OPTS="-o Dir::State::Lists=$HOME/apt/lists -o Dir::Cache=$HOME/apt/cache -o Debug::NoLocking=1"
ROOTFS="$HOME/rootfs"
ARCH_DIR="$ROOTFS/usr/lib/x86_64-linux-gnu"

echo "==> [1/6] Python deps"
python3 -m pip install --user -r requirements.txt pysocks
python3 -m patchright install chromium

echo "==> [2/6] apt index (user dirs)"
mkdir -p "$HOME/apt/lists" "$HOME/apt/cache/archives" "$ROOTFS"
apt-get $APT_OPTS update

echo "==> [3/6] Packages + recursive deps download & extract"
PKGS="xvfb x11-xkb-utils xkb-data x11-utils x11-xserver-utils xfonts-base \
fonts-dejavu-core fonts-liberation fontconfig ffmpeg xdotool tor proot \
libnss3 libnspr4 libglib2.0-0 libdbus-1-3 libatk1.0-0 libatk-bridge2.0-0 \
libcups2 libdrm2 libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 \
libxrandr2 libgbm1 libpango-1.0-0 libcairo2 libasound2 libatspi2.0-0 \
libxshmfence1 libexpat1 libxcb1 libx11-6 libxext6 libxi6 libxtst6 \
libpangocairo-1.0-0 libcairo-gobject2 libgdk-pixbuf-2.0-0"

resolve() {
  apt-cache $APT_OPTS depends --recurse --no-recommends --no-suggests \
    --no-conflicts --no-breaks --no-replaces --no-enhances "$1" 2>/dev/null \
    | grep '^\w' | grep -v '<' | sort -u
}

for p in $PKGS; do
  if ! apt-cache $APT_OPTS show "$p" >/dev/null 2>&1; then
    alt="${p}t64"
    if apt-cache $APT_OPTS show "$alt" >/dev/null 2>&1; then
      echo "    [$p] not found -> t64 variant: $alt"
      p="$alt"
    else
      echo "    [warn] $p not found in any repo, skipping"
      continue
    fi
  fi
  resolve "$p"
done | sort -u > /tmp/deps.txt
wc -l /tmp/deps.txt

cd "$HOME/apt/cache/archives"
while read -r p; do
  apt-get $APT_OPTS download "$p" >/dev/null 2>&1 || echo "    [warn] download fail: $p"
done < /tmp/deps.txt
for d in *.deb; do dpkg -x "$d" "$ROOTFS/"; done

echo "==> [4/6] Chhote fixes"
cd "$ARCH_DIR"
for l in libblas liblapack; do
  [ -e lib${l}.so.3 ] || ln -s lib${l}-*.so.* lib${l}.so.3 2>/dev/null || true
done

mkdir -p "$ROOTFS/etc/fonts" "$HOME/.fonts" "$HOME/.fontcache"
sed "s|ROOTFS_HOME|$HOME|g" > "$ROOTFS/etc/fonts/fonts.conf" <<'EOF'
<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">
<fontconfig>
  <dir>ROOTFS_HOME/rootfs/usr/share/fonts</dir>
  <dir>ROOTFS_HOME/.fonts</dir>
  <cachedir>ROOTFS_HOME/.fontcache</cachedir>
  <alias><family>sans-serif</family><prefer><family>DejaVu Sans</family></prefer></alias>
  <alias><family>serif</family><prefer><family>DejaVu Serif</family></prefer></alias>
  <alias><family>monospace</family><prefer><family>DejaVu Sans Mono</family></prefer></alias>
  <alias><family>sans</family><prefer><family>DejaVu Sans</family></prefer></alias>
  <alias><family>Arial</family><prefer><family>Liberation Sans</family></prefer></alias>
  <alias><family>Times New Roman</family><prefer><family>Liberation Serif</family></prefer></alias>
  <include ignore_missing="yes">ROOTFS_HOME/rootfs/etc/fonts/conf.d</include>
</fontconfig>
EOF

echo "==> [5/6] Xvfb start"
export LD_LIBRARY_PATH="$ARCH_DIR/pulseaudio:$ARCH_DIR:$ROOTFS/usr/lib"
export FONTCONFIG_FILE="$ROOTFS/etc/fonts/fonts.conf"
pkill -9 Xvf[b] 2>/dev/null || true; sleep 1
setsid "$ROOTFS/usr/bin/proot" \
  -b "$ROOTFS/usr/bin/xkbcomp:/usr/bin/xkbcomp" \
  -b "$ROOTFS/usr/share/X11/xkb:/usr/share/X11/xkb" \
  -b "$ROOTFS/usr/share/fonts:/usr/share/fonts" \
  -b "$ROOTFS/usr/lib/xorg:/usr/lib/xorg" \
  "$ROOTFS/usr/bin/Xvfb" :99 -screen 0 1920x1080x24 -nolisten tcp \
  >/tmp/xvfb.log 2>&1 < /dev/null &
sleep 4
python3 -c "import socket; s=socket.socket(socket.AF_UNIX); s.connect('/tmp/.X11-unix/X99'); print('xvfb-ok'); s.close()"

echo "==> [6/6] Smoke test: Chrome launch (CDP :9222)"
python3 - <<'EOF'
import sys; sys.path.insert(0, ".")
from core.sandbox import start_chrome
from core.stealth_chrome import wait_for_cdp
start_chrome()
print("cdp:", "OK" if wait_for_cdp(timeout=60) else "FAIL")
EOF

echo ""
echo "Done! Now run:"
echo "  ./sandbox_run.sh run.py --task tasks/example_task.py --sandbox"
echo "  PROXY_URL=socks5://127.0.0.1:9050 ./sandbox_run.sh run.py --task tasks/example_task.py --sandbox"
echo "Tor start: LD_LIBRARY_PATH=$LD_LIBRARY_PATH $ROOTFS/usr/bin/tor --DataDirectory /tmp/tor-data --SocksPort 9050 &"

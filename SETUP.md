# SETUP.md — Full no-root sandbox setup, from zero, with every command

> **Automated version:** `bash scripts/bootstrap_sandbox.sh` runs all of these steps
> in one go. The manual step-by-step commands are below (for debugging and
> understanding).

This guide is for AI agents / people who have **no root access**
(no sudo, no Docker daemon) — like a cloud sandbox. It builds the user-level
rootfs, headed Chrome on Xvfb, the Tor proxy, and the free CAPTCHA solvers —
everything with **just commands**.

> On a root environment (your PC / Docker) just `pip install -r requirements.txt`
> + `python run.py --task tasks/example_task.py --launch --record` is enough.
> The Docker path is in README.md. The path below is for a **no-root sandbox**.

Tested on: **Debian 13 (trixie), amd64, Python 3.12, user `appuser`**.

---

## Step 0 — Clone the repo + Python deps

```bash
git clone https://github.com/khizar3125/headed-chrome.git
cd headed-chrome

python3 -m pip install --user -r requirements.txt

# Download the Chromium browser (goes into patchright's cache)
python3 -m patchright install chromium
```

The Chrome binary lands here: `~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome`

---

## Step 1 — User-level rootfs (system libraries without sudo)

Trick: download `.deb` files with `apt-get download` and extract them into
`~/rootfs` with `dpkg -x`. No packages actually get installed on the system.

```bash
mkdir -p ~/apt/lists ~/apt/cache/archives ~/rootfs

# Refresh the Debian/Ubuntu repo indexes into user dirs
apt-get -o Dir::State::Lists=$HOME/apt/lists \
        -o Dir::Cache=$HOME/apt/cache \
        -o Debug::NoLocking=1 update
```

### Step 1a — Top-level packages

```bash
PKGS="xvfb x11-xkb-utils xkb-data x11-utils x11-xserver-utils xfonts-base \
fonts-dejavu-core fonts-liberation fontconfig ffmpeg xdotool tor proot \
libnss3 libnspr4 libglib2.0-0 libdbus-1-3 libatk1.0-0 libatk-bridge2.0-0 \
libcups2 libdrm2 libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 \
libxrandr2 libgbm1 libpango-1.0-0 libcairo2 libasound2 libatspi2.0-0 \
libxshmfence1 libexpat1 libxcb1 libx11-6 libxext6 libxi6 libxtst6 \
libpangocairo-1.0-0 libcairo-gobject2 libgdk-pixbuf-2.0-0"
```

> **Note (t64 naming):** on some distros, after the 64-bit time_t transition,
> package names change (e.g. `libasound2` -> `libasound2t64`).
> If a package is not found, look for the t64 variant with `apt-cache search <name>`.

### Step 1b — Resolve all recursive deps + download + extract

```bash
# 1) Resolve the recursive dependency tree
RESOLVED=""
for p in $PKGS; do
  RESOLVED="$RESOLVED $(apt-cache -o Dir::State::Lists=$HOME/apt/lists \
    -o Debug::NoLocking=1 depends --recurse --no-recommends --no-suggests \
    --no-conflicts --no-breaks --no-replaces --no-enhances \
    "$p" | grep '^\w' | grep -v '<' | sort -u | tr '\n' ' ')"
done
RESOLVED=$(echo $RESOLVED | tr ' ' '\n' | sort -u | tr '\n' ' ')

# 2) Download every .deb (including ones already installed on the system,
#    because we will run from the rootfs)
cd ~/apt/cache/archives
for p in $RESOLVED; do
  apt-get -o Dir::State::Lists=$HOME/apt/lists \
          -o Dir::Cache=$HOME/apt/cache \
          -o Debug::NoLocking=1 download "$p" 2>/dev/null
done

# 3) Extract all .debs into ~/rootfs
for d in *.deb; do
  dpkg -x "$d" $HOME/rootfs/
done
```

### Step 1c — Small fixes that are required

```bash
# blas/lapack symlinks (some packages use version-suffixed names)
cd ~/rootfs/usr/lib/x86_64-linux-gnu
for l in libblas liblapack; do
  [ -e lib${l}.so.3 ] || ln -s lib${l}-*.so.* lib${l}.so.3 2>/dev/null
done
cd - >/dev/null
```

### Step 1d — fonts.conf (REQUIRED for Chrome — without it the Chrome renderer
crashes with `SkFontMgr_FontConfigInterface.cpp:163 Not implemented`)

```bash
mkdir -p ~/rootfs/etc/fonts
cat > ~/rootfs/etc/fonts/fonts.conf <<'EOF'
<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">
<fontconfig>
  <dir>ROOTFS_HOME/rootfs/usr/share/fonts</dir>
  <dir>HOME_HOME/.fonts</dir>
  <cachedir>HOME_HOME/.fontcache</cachedir>
  <alias><family>sans-serif</family><prefer><family>DejaVu Sans</family></prefer></alias>
  <alias><family>serif</family><prefer><family>DejaVu Serif</family></prefer></alias>
  <alias><family>monospace</family><prefer><family>DejaVu Sans Mono</family></prefer></alias>
  <alias><family>sans</family><prefer><family>DejaVu Sans</family></prefer></alias>
  <alias><family>Arial</family><prefer><family>Liberation Sans</family></prefer></alias>
  <alias><family>Times New Roman</family><prefer><family>Liberation Serif</family></prefer></alias>
  <include ignore_missing="yes">ROOTFS_HOME/rootfs/etc/fonts/conf.d</include>
</fontconfig>
EOF
sed -i "s|ROOTFS_HOME|$HOME|g; s|HOME_HOME|$HOME|g" ~/rootfs/etc/fonts/fonts.conf
mkdir -p ~/.fonts ~/.fontcache
```

---

## Step 2 — Start Xvfb (with proot bind-mounts)

Xvfb needs `proot` bind-mounts to run without root
(xkbcomp, xkb data, fonts, xorg modules):

```bash
cat > /tmp/start_xvfb.sh <<'EOF'
#!/bin/bash
export LD_LIBRARY_PATH=$HOME/rootfs/usr/lib/x86_64-linux-gnu/pulseaudio:$HOME/rootfs/usr/lib/x86_64-linux-gnu:$HOME/rootfs/usr/lib
pkill -9 Xvf[b] 2>/dev/null
sleep 1
setsid $HOME/rootfs/usr/bin/proot \
  -b $HOME/rootfs/usr/bin/xkbcomp:/usr/bin/xkbcomp \
  -b $HOME/rootfs/usr/share/X11/xkb:/usr/share/X11/xkb \
  -b $HOME/rootfs/usr/share/fonts:/usr/share/fonts \
  -b $HOME/rootfs/usr/lib/xorg:/usr/lib/xorg \
  $HOME/rootfs/usr/bin/Xvfb :99 -screen 0 1920x1080x24 -nolisten tcp \
  >/tmp/xvfb.log 2>&1 < /dev/null &
sleep 4
python3 -c "import socket; s=socket.socket(socket.AF_UNIX); s.connect('/tmp/.X11-unix/X99'); print('xvfb-ok'); s.close()"
EOF
chmod +x /tmp/start_xvfb.sh
/tmp/start_xvfb.sh        # output: xvfb-ok
```

> If you get an XKB error (missing keycodes), check that
> `$HOME/rootfs/usr/share/X11/xkb` exists and is being bind-mounted.

---

## Step 3 — Tor (free IP change)

```bash
cat > /tmp/run_tor.sh <<'EOF'
#!/bin/bash
export LD_LIBRARY_PATH=$HOME/rootfs/usr/lib/x86_64-linux-gnu/pulseaudio:$HOME/rootfs/usr/lib/x86_64-linux-gnu:$HOME/rootfs/usr/lib
pkill -9 -x to[r] 2>/dev/null
sleep 1
mkdir -p /tmp/tor-data
setsid $HOME/rootfs/usr/bin/tor --DataDirectory /tmp/tor-data \
  --SocksPort 9050 >/tmp/tor.log 2>&1 < /dev/null &
EOF
chmod +x /tmp/run_tor.sh
/tmp/run_tor.sh
sleep 25 && grep -m1 "Bootstrapped 100" /tmp/tor.log && echo "tor-ready"
```

IP check (curl may be blocked in the sandbox — use Python):

```bash
pip install --user pysocks   # the bootstrap script installs this too
python3 - <<'EOF'
import socks, socket
import urllib.request
socks.set_default_proxy(socks.SOCKS5, "127.0.0.1", 9050)
socket.socket = socks.socksocket
print("egress-ip:", urllib.request.urlopen("https://api.ipify.org").read().decode())
EOF
```

---

## Step 4 — Run (everything automatic)

`core/sandbox.py` handles it all: starting Xvfb, launching headed Chrome
(CDP :9222), auto-dismissing the ToS modal, proxy env, zombie cleanup.

```bash
# Without a proxy (the sandbox's own IP)
./sandbox_run.sh run.py --task tasks/example_task.py --sandbox

# With the Tor proxy (a different IP)
PROXY_URL=socks5://127.0.0.1:9050 ./sandbox_run.sh run.py --task tasks/example_task.py --sandbox

# Force headless (if Xvfb is not running)
CHROME_HEADLESS=1 ./sandbox_run.sh run.py --task tasks/example_task.py --sandbox
```

- **Recording:** `data/recordings/sandbox_session_*.mp4` (CDP screencast -> ffmpeg)

Fingerprint check (in headed mode everything should be natural):

```bash
python3 - <<'EOF'
from patchright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://localhost:9222")
    pg = b.contexts[0].pages[0]
    pg.goto("http://example.com")
    print(pg.evaluate("() => [navigator.userAgent, screen.width, screen.height, navigator.webdriver]"))
EOF
```

Expected: no `Headless` in the UA, `screen = [1920, 1080]`, `webdriver = False`.

---

## Step 5 — Device profiles (desktop Windows + mobile phones)

The same commands, different devices — via `--device` or `DEVICE=`:

```bash
# Windows fingerprint (Windows UA + client hints), 1920x1080
./sandbox_run.sh run.py --task tasks/example_task.py --sandbox --device desktop-windows

# Mobile: Pixel 7 — phone-shaped portrait screen, mobile UA, real touch events
./sandbox_run.sh run.py --task tasks/example_task.py --sandbox --device pixel-7

# Other mobile profiles
./sandbox_run.sh run.py --task tasks/example_task.py --sandbox --device galaxy-s23
./sandbox_run.sh run.py --task tasks/example_task.py --sandbox --device iphone-14
```

What changes in mobile mode:

- The Xvfb screen and Chrome window become portrait (e.g. 412x915) — the screen
  recording comes out as a phone-shaped video.
- UA + client hints become the phone's (Pixel 7, Android 14, mobile=True).
- Touch emulation turns on: `bot.tap(sel)`, `bot.tap_at(x, y)`, `bot.swipe(dx, dy)`,
  and scrolling becomes human flicks.
- Each device class keeps its own persistent profile
  (`data/chrome-profile/profile-desktop` / `data/chrome-profile/profile-mobile`).
- Logins, cookies and the signed-in Google session survive across runs: if Chrome is
  already up, the runner reuses it instead of relaunching (set `FORCE_CHROME_RESTART=1`
  to force a fresh start). This is what keeps "Continue with Google" from asking for a
  verification code on every run.

Verify a device profile live:

```bash
python3 - <<'EOF'
from patchright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://localhost:9222")
    pg = b.contexts[0].pages[0]
    print(pg.evaluate("() => [navigator.userAgent, navigator.platform, navigator.maxTouchPoints, [innerWidth, innerHeight]]"))
EOF
```

Expected on `pixel-7`: UA contains `Linux; Android 14; Pixel 7 ... Mobile Safari`,
`maxTouchPoints = 5`, viewport around `[412, ~800]`.

---

## Step 6 — Live shared browser (watch + human takeover)

For anything the agent cannot solve alone (rare image puzzles, phone/SMS codes,
camera challenges), a human can watch the same browser live and take over:

```bash
# stand-alone (safe default: loopback only)
python3 live.py

# together with a task
./sandbox_run.sh run.py --task tasks/example_task.py --sandbox --live

# share across machines / networks / the internet:
python3 live.py --host 0.0.0.0
```

The server prints host-aware links (LAN IP and, on a cloud VPS, the PUBLIC IP are
auto-detected). Typical cloud setup: agent runs on the server
(`python3 live.py --host 0.0.0.0`), open TCP 8765 in the cloud firewall/security
group, and the human opens `http://<server-public-ip>:8765/live/<token>` on a phone
on mobile data — a completely different internet, it just works like any website.
Docker: publish with `-p 8765:8765`.

On that page:
**Watch live** (frame stream, no plugins) · **Take control** (your clicks/typing/
scrolling/dragging drive Chrome, the agent pauses) · **Give control back** (the
agent resumes). Dragging works on the stream image: press, move, release — for
sliders, drag-puzzles and drag-and-drop UIs.

The agent side: `bot.ask_human("message")` raises a 🆘 banner in the viewer;
`bot.wait_for_agent_control()` (set automatically by `--live`) pauses the agent
while a human is in control. No extra dependencies — stdlib only.

---

## Step 7 — CAPTCHA / puzzle handling

Free chain (no API keys, free-only by design): reCAPTCHA audio (local faster-whisper) ->
ddddocr OCR (`bot.ocr_captcha`) -> **AI-in-loop** (the operator solves it)
-> manual takeover. There is no paid fallback in this project. Automatic checkbox
click-through is NOT implemented — a human clicks the checkbox.

AI-in-loop (the task pauses in the background, fresh agent-packs — screenshots +
`pack.json` tile-map + prompt text — arrive in `data/challenge/` every 6s,
the operator AI inspects them with its own vision and solves):

```bash
# Terminal 1: run the task (it waits when a challenge appears)

# Terminal 2: operator commands
python3 agent_solve.py status                  # detect + screenshots + tile-map + prompt
python3 agent_solve.py recaptcha --tiles 4,5   # reCAPTCHA grid (1-based) + Verify
python3 agent_solve.py hcaptcha --tiles 2,6    # hCaptcha grid + Submit
python3 agent_solve.py grid --grid ".tile" --tiles 1,5,9 --submit   # any custom grid
python3 agent_solve.py rotate --angle 120      # AWS/rotate puzzle (human drag)
python3 agent_solve.py slider --px 180         # slider captcha (dx pixels)
python3 agent_solve.py click --x 700 --y 420   # any absolute human click
python3 agent_solve.py audio                   # run the reCAPTCHA audio solver
python3 agent_solve.py reload                  # new challenge
python3 agent_solve.py type "AB12" --input "#captcha"
```

Agent flow: `status` -> inspect `data/challenge/latest_*.png` with your vision ->
run the command with the right tiles/answer -> verify with `status` again.
The background task resumes automatically once the challenge clears.

Local test with a mock challenge: `python3 -m http.server 8788 -d testserver`
-> `http://127.0.0.1:8788/challenge.html` (grid `.tile`, ducks = tiles 1, 5, 9).

### faster-whisper / PyAV version pin (audio solver)

`faster-whisper` 1.2.1 crashes with PyAV >= 14 (`av.open()` rejects the
`metadata_errors` kwarg). `requirements.txt` pins `av==13.1.0`, which works —
do not upgrade `av` past 13.x, and do not apply the old sed patch below
(it edits the installed package and is no longer needed).

---

## Step 8 — Proxy / vault / macros / alerts / one-command install

**Proxy + geo-match (VPN-style):**

```bash
python run.py --task tasks/example_task.py --sandbox --proxy http://user:pass@host:port
# no proxy of your own? find a free one:
python3 -c "from core.geo_proxy import find_working_proxy; print(find_working_proxy(country='JP'))"
# env var form also works:  PROXY_URL=socks5://host:port
```
The browser's timezone/locale/geolocation auto-match the proxy's country
(verified live: Chrome routed through a US server, saw the US IP, geo matched).
Note: free proxies die within minutes — probe right before use.

**Multi-account vault (isolated identities):**

```bash
python vault.py create work1 desktop-windows
python run.py --task tasks/example_task.py --sandbox --account work1
python vault.py list
```
Each identity has its own profile (cookies/logins) + stable fingerprint seed
(canvas/WebGL/audio/hardware noise).

**Macro recorder:**

```python
bot.macro_start()               # record
# ...do things (works during human takeover too)...
bot.macro_stop("my-flow")       # save data/macros/my-flow.json
bot.macro_play("my-flow")       # replay, human-like
bot.macro_list()
```

**Phone alerts (Telegram, free):** create a bot with @BotFather, send it any
message, then `python alerts_setup.py <bot_token>`. After that `bot.ask_human()`
and `bot.notify()` ping your phone with the live link.

**One-command server install (fresh Ubuntu/Debian):**

```bash
bash install.sh              # everything: deps + venv + Chrome + .env + smoke check
bash install.sh --systemd    # + boot-start & auto-restart service
```

## Step 9 — VPN extension (free, cleaner IPs)

Free proxies and Tor exits get flagged fast. A free VPN **extension** inside
Chrome gives cleaner datacenter IPs with zero setup (no keys, no account):

```bash
# Chrome must be running WITHOUT --proxy-server, then:
python -m core.vpn_ext --country "United States"   # connect + verify exit IP
python -m core.vpn_ext --status                    # what IP does the browser see?
```

What it does, all automated over CDP:
1. Downloads the Browsec CRX from the Chrome Web Store (cached in
   `~/.cache/hc-vpn-ext/` — works offline after the first run).
2. Finds the extension in the running Chrome (launched with
   `--load-extension=<dir>` and no `--proxy-server`).
3. Opens the popup as a tab, accepts the ToS overlays (shadow-DOM buttons),
   clicks **Start VPN**, opens the location list and clicks the country
   (all popup UI lives in nested shadow roots — handled automatically).
4. Verifies the exit IP from inside the browser (`ipwho.is`) and prints it.

Verified live: US exit `207.244.71.84` (Washington, DC) and Singapore exit
`23.106.249.34` — both real VPN IPs, not Tor.

## Known gotchas (all verified here)

1. **`pkill -f "<pattern>"` can kill your own tool-shell** if the pattern appears
   in the outer command line -> use the `[e]` bracket trick:
   `pkill -9 -f "user-data-dir=/tmp/chrome-profil[e]"`.
2. **Chrome Skia font crash** -> the fonts.conf (Step 1d) is mandatory.
3. **Chromium "Additional Terms of Service" modal** blocks CDP on a fresh profile
   -> `core/sandbox.py` auto-accepts it with xdotool; the profile
   (`data/chrome-profile/*`) is persistent so this happens only once.
4. **`--screen-info` flag crashes Chromium** (Trace/breakpoint trap)
   -> do not use it; the Xvfb headed mode IS the fixed screen.
5. **Init scripts & CDP overrides**: `add_init_script` works on pages reached
   via a fresh CDP connection (verified: fingerprint spoof visible in the
   page). But CDP Emulation overrides are tied to the session — detaching the
   CDP session clears them (core/geo_proxy keeps its session alive on the page).
6. **curl may be network-blocked** -> use python urllib/requests instead.
7. Tor exit IPs / datacenter IPs still get aggressive treatment from Google; DDG
   ran cleanly in headed mode (verified). When a challenge appears, use the AI-in-loop.

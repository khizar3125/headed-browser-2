# Headed Chrome — Real Browser Automation with Human Behavior, Device Profiles & Screen Recording

A real (headed) Chrome browser where **you can see everything — tabs, address bar, all of it**, that handles **heavy websites**, behaves **like a human** (bezier mouse moves, touch taps, natural typing, random pauses), handles **CAPTCHAs / human verification**, and **records the full screen** while it works. It runs on your PC, in Docker, or headless in a no-root sandbox — in **desktop (Linux/Windows) or mobile phone** mode.

```
+--------------------------------------------------------------+
|  Docker container / sandbox                                  |
|  +----------------+     +--------------------------------+   |
|  | Xvfb display   |---->| Chrome (real UI, CDP :9222)    |   |
|  | 1920x1080 or   |     | desktop / windows / phone size |   |
|  | phone portrait |     +------------------+-------------+   |
|  +-------+--------+                        | connect_over_cdp|
|          |                                 v                 |
|  +-------v--------+     +--------------------------------+   |
|  | ffmpeg record  |     | Patchright (stealth engine)    |   |
|  | MP4 recording  |     | + human engine + free solvers  |   |
|  +----------------+     +--------------------------------+   |
|  +----------------+                                          |
|  | x11vnc+noVNC   |   <-- your browser: localhost:6080       |
|  +----------------+                                          |
+--------------------------------------------------------------+
```

## Quick Start (Docker — recommended)

```bash
cp .env.example .env
docker compose up -d --build
```

- **Watch the full Chrome:** [http://localhost:6080/vnc.html](http://localhost:6080/vnc.html) (noVNC live view)
- **Recording:** `data/recordings/session_*.mp4` (1-hour segments, automatic)
- **Run a task:**
  ```bash
  docker compose exec chrome python run.py --task tasks/example_task.py
  ```

## Quick Start (Local — your PC's real Chrome)

```bash
pip install -r requirements.txt
python run.py --task tasks/example_task.py --launch --record
```

`--launch` opens a real Chrome window on your PC (with a debug port), automation runs in that same window, and `--record` screen-records it (needs ffmpeg).

## Quick Start (No-root sandbox — Xvfb headed mode)

```bash
bash scripts/bootstrap_sandbox.sh        # one command, full no-root setup
./sandbox_run.sh run.py --task tasks/example_task.py --sandbox
```

See [SETUP.md](SETUP.md) for the complete step-by-step command list.

## Device profiles — desktop & mobile

Choose how the browser presents itself with `--device` (or `DEVICE` in `.env`):

| Profile | Looks like | Window / recording | Touch |
|---|---|---|---|
| `desktop-linux` (default) | Linux Chrome, untouched fingerprint | 1920x1080 | no |
| `desktop-windows` | Windows 10/11 Chrome (UA + client hints) | 1920x1080 | no |
| `pixel-7` | Android 14 phone (Pixel 7) | 412x915 portrait | yes |
| `galaxy-s23` | Android 14 phone (Galaxy S23) | 360x780 portrait | yes |
| `iphone-14` | iOS Safari UA | 390x844 portrait | yes |

```bash
# Mobile mode: phone-shaped screen, mobile UA, real touch events -> portrait recording
python run.py --task tasks/example_task.py --sandbox --device pixel-7

# Windows fingerprint on the same machine
python run.py --task tasks/example_task.py --sandbox --device desktop-windows
```

How it works:

- User-Agents are composed from the browser's **real engine version** (no stale hard-coded versions that get flagged).
- Client hints (`navigator.userAgentData`, platform, mobile flag, model) are overridden consistently with the UA.
- Mobile profiles get a **portrait-sized display and window**, so the screen recording is a natural phone video.
- Mobile profiles enable **real touch events** — use `bot.tap(selector)`, `bot.tap_at(x, y)`, `bot.swipe(dx, dy)`; scrolling switches to human flicks automatically.
- Each device class keeps its own persistent Chrome profile (cookies/logins stay consistent per device).

Caveats (honest ones):

- `desktop-windows` changes the UA/client-hints layer; the browser UI remains Linux-styled. Deep JS checks that fingerprint the OS binary layout can still notice Linux.
- `iphone-14` runs a Safari UA on the Chromium engine — fine for demos and most sites, detectable by deep checks. For real mobile-looking sessions prefer `pixel-7` / `galaxy-s23`.
- On your own PC (real display, real fonts, real GPU) everything is naturally the most consistent.

## CAPTCHA / human verification — what actually works in this code

`core/captcha.py` detects a challenge on navigation and runs the solver chain
(`ensure_clear`); if nothing solves it, it pauses for a human
(`manual_takeover`). What works, in order:

1. **reCAPTCHA audio (FREE, local)** — `agent_solve.py audio` calls
   `core/free_solver.solve_recaptcha_audio()`: switches to the audio
   challenge, downloads the MP3 (retries + MP3 check), transcribes the
   spoken digits with faster-whisper (tiny model, CPU int8) — number words
   from zero to nineteen, tens, and doubles are all mapped to digits — and
   only types the answer when it validates as 3–10 digits. Implemented
   Dec 2026; verified on the local mock audio frame (digits 3729 → token).
   Note: Google disables the audio path on suspicious IPs.
2. **Image-text OCR (FREE, local)** — `bot.ocr_captcha(img_sel, input_sel)`
   screenshots the image and reads it with ddddocr, trying the raw image
   plus preprocessed variants (grayscale 2x upscale, threshold); two
   variants agreeing wins, and the answer is cleaned to A-Z0-9 before
   typing. Implemented Dec 2026; verified on the local mock OCR page ("K7M9").
3. **Agent-vision loop (FREE, no keys)** — for visual puzzles (image grids,
   rotate, slider): the challenge screenshots + tile-map (`pack.json`) are
   saved to `data/challenge/`; the operator AI looks at them with its own
   vision and solves via `agent_solve.py` (`status`, `recaptcha`/`hcaptcha`/
   `grid`, `rotate`, `slider`, `click`). The task auto-resumes on clear.
   Verified in the local smoke test (mock grid, tiles 1, 5, 9).
4. **Manual takeover (FREE)** — the bot pauses; you solve it yourself in the
   visible browser window or the live viewer (`core/live.py`); the bot
   auto-resumes. Screenshots land in `data/challenge/` every 6s while waiting.

> Free-only by design: there is no paid solver in this project — no
> bought tokens, no API key to buy. Everything above runs locally with
> free tools. (A paid solver existed briefly in the local copy in Dec
> 2026 and was removed — see Fix 10 in LOCAL_FIXES.md.)

Not implemented:

- **Automatic checkbox click-through** — `core/captcha.py` does not click
  checkboxes; a human (or the operator, via `agent_solve.py` / `bot.press`)
  clicks them.

Solver tests run only against the local mock pages in `testserver/`
(`challenge.html`, `ocr_test.html`, `audio_test.html`) — no live website
or real CAPTCHA is ever tested from this setup.

Detected challenge kinds: Cloudflare Turnstile, reCAPTCHA v2 (checkbox/audio/image grid),
hCaptcha, FunCaptcha/Arkose, Geetest, Google sorry pages, plus any custom grid/slider via
`agent_solve.py`.

Note: datacenter IPs (cloud sandboxes) get challenged more aggressively by Google/DuckDuckGo, and the
audio path can be disabled there. On your own PC or a residential IP the free chain succeeds far more often.

## Human-like behavior (`core/human.py`)

- **Bezier-curve mouse movement** + jitter, random click offsets & micro-delays
- **Overshoot & correction** — humans miss targets and come back
- **Idle drift** — the cursor breathes while "reading"
- **Natural typing** — 45–190ms per char, bursts, warmup, random pauses, occasional typo + backspace
- **Human scrolling** — random wheel steps, uneven speed, occasional reverse; touch flicks on mobile
- **Human touch** — taps with finger offsets and pressure timing, eased swipes (real CDP touch events)
- **read-like()** — page "reading" behavior (scroll + cursor wander + pauses)
- **Page arrival** — enter from the screen edge, settle, then read

## Heavy websites

- Real Chromium + `shm_size: 2g` + full rendering (no emulation)
- Need speed? Set `BLOCK_IMAGES=1` in `.env` — images/fonts/media are aborted, DOM stays intact
- The Chrome profile persists in a volume — login sessions and cookies survive restarts

## Writing a new task

`tasks/my_task.py`:
```python
def run(bot) -> None:
    bot.goto("https://example.com")
    bot.click('a:has-text("Login")')
    bot.type('#email', "user@example.com")
    bot.type('#password', "secret", submit=True)
    bot.wait_captcha()          # verification, if any, gets handled here
    bot.read(3.0)
    print(bot.text("h1"))
```

Run it: `docker compose exec chrome python run.py --task tasks/my_task.py`

**Bot API:** `goto` · `click` · `click_text` · `type` · `fill` · `ocr_captcha(img_sel, input_sel)` (ddddocr) · `press(x, y)` (overlay-safe raw CDP press; touch tap on mobile) · `key("Enter")` · `tap` · `tap_at` · `swipe` · `scroll` · `scroll_to` · `hover` · `wait_for` · `read` · `wait_captcha` · `text` · `exists` · `screenshot` · `eval_js`

**Iframes:** `click_in_frame(frame_url_needle, selector)` · `type_in_frame(...)` · `eval_in_frame(...)` — elements inside cross-origin iframes are invisible to `page.click`; these find the frame and press with raw CDP input.

**Tabs:** `new_tab(url)` · `switch_tab(index_or_url_substring)` · `tab_urls()`

**Sessions:** `save_session("data/session.json")` / `load_session(...)` — cookies + localStorage as JSON, so a login survives even a wiped Chrome profile. Combined with the persistent profile and Chrome-reuse (a running Chrome is never relaunched), a signed-in Google session survives across runs — no re-verification codes.

## Proxy + IP-geo matching (VPN-style routing)

Route Chrome through any HTTP/SOCKS5 proxy (free lists work - tested live:
Chrome routed via a US server, browser saw the US IP) and automatically match
the browser's timezone / locale / geolocation to the proxy's country, so IP and
browser fingerprint stay consistent:

    python run.py --task tasks/example_task.py --sandbox --proxy http://user:pass@host:port

No proxy? `core/geo_proxy.find_working_proxy(country="JP")` fetches fresh free
lists and probes them until one works (verifies the real exit country).

SOCKS5 URLs work too, e.g. a local Tor client as a country exit
(`socks5://127.0.0.1:9053` with `ExitNodes {jp}` + GeoIP files gives a real
Japan exit - verified live: browser IP Tokyo/Osaka JP, timezone Asia/Tokyo,
locale ja-JP). HTTP auth and SOCKS are both auto-detected.

## Multi-account vault (identities + fingerprints)

Each identity = isolated Chrome profile (own cookies/logins) + a stable unique
fingerprint (canvas/WebGL/audio/hardware noise). Different accounts look like
different real devices, consistently across runs:

    python vault.py create work1 desktop-windows
    python run.py --task tasks/example_task.py --sandbox --account work1
    python vault.py list

## Macro recorder (show once, bot repeats)

Record a flow (bot actions or a human takeover session), then replay it any
number of times with the human engine:

    bot.macro_start(); ...do things...; bot.macro_stop("my-flow")
    bot.macro_play("my-flow")          # human-like replay
    bot.macro_list()

## Phone alerts (Telegram, free)

When the agent calls `bot.ask_human()` or you call `bot.notify()`, your phone
gets a Telegram message with the live link. One-time setup:

    # 1. @BotFather on Telegram -> /newbot -> copy the token
    # 2. send your bot any message, then:
    python alerts_setup.py <bot_token>

## One-command server install

Fresh Ubuntu/Debian VPS:

    bash install.sh              # deps + venv + Chrome + .env + smoke check
    bash install.sh --systemd    # also: boot-start + auto-restart service

Docker users: the included Dockerfile + docker-compose publish the live link
port (see SETUP.md step 6).

## Live shared browser (watch + human takeover)

The agent and a human can work the same browser together. Start the live server
(alone, or together with a task):

```bash
python3 live.py                                  # safe default: loopback only
python3 run.py --task tasks/x.py --sandbox --live  # task + live sharing together
python3 live.py --host 0.0.0.0                   # share across machines/networks
```

The server prints host-aware links:
- `LOCAL LINK` — for the machine running the browser (loopback).
- `NETWORK LINK` — `http://<machine-LAN-IP>:8765/live/<token>` for other devices on
  the same network (the LAN IP is auto-detected).
- `PUBLIC LINK` — on a cloud VPS with `--host 0.0.0.0`, the server also detects the
  machine's public IP and prints `http://<public-ip>:8765/live/<token>`: a human on
  mobile data (a completely different internet) can open this directly, same as any
  website. Requirement: TCP port 8765 must be reachable (open it in the cloud
  firewall/security group). Docker: publish the port with `-p 8765:8765`.

Opening a link gives you:

- **Watch live** — MJPEG stream of the real Chrome (CDP screencast, ~15-30 FPS, works in every browser, no plugins, no keys).
- **Take control** — one button: your clicks / typing / scrolling / **drag & drop** drive the real Chrome and **the agent pauses** (it waits instead of fighting you).
- **Give control back** — one button: the agent resumes exactly where it stopped.
- **Help flag** — the agent can call `bot.ask_human("phone check please")`; the viewer shows a 🆘 banner.

Use it for anything an agent cannot do alone: rare image puzzles, phone/SMS codes,
camera challenges — the human solves them, automation continues. This is what makes
runs finish reliably instead of dying on one unsolvable step.

Implementation: `core/live.py` (Python stdlib only — no extra dependencies). Frames
via CDP `Page.startScreencast`; human input injected as raw CDP input events (touch
taps on mobile profiles). Control state is mirrored to `data/live_state.json`.

## Screen recording

- **Docker:** automatic, full-display x11grab, 1-hour segments -> `data/recordings/`
- **Sandbox (Xvfb):** CDP screencast -> MP4 -> `data/recordings/sandbox_session_*.mp4`
- **Mobile profiles:** portrait display => phone-shaped recording
- **Local:** `--record` (ffmpeg grabs your screen; `RESOLUTION` controls the capture size)

`tasks/recorded_session_task.py` shows the full-screen recording pattern: it mirrors the
synthetic cursor onto the real X cursor (xdotool) so the cursor is visible in the recording.

## AI-in-loop mode (no keys needed)

For visual puzzles (image grids, rotate, sliders) the operator itself is the solver —
no external vision key required:

1. The task pauses on the challenge -> `ensure_clear` keeps polling and saves a fresh
   agent-pack (page + challenge-frame screenshots + `pack.json` tile-map + prompt text)
   to `data/challenge/` every 6 seconds.
2. The operator looks at the images with its own vision and solves:
   ```bash
   python3 agent_solve.py status                    # detect + screenshots + tile-map + prompt
   python3 agent_solve.py recaptcha --tiles 4,5     # reCAPTCHA grid (1-based, row-major) + Verify
   python3 agent_solve.py hcaptcha --tiles 2,6      # hCaptcha grid + Submit
   python3 agent_solve.py grid --grid ".tile" --tiles 1,5,9 --submit   # any custom grid
   python3 agent_solve.py rotate --angle 120        # AWS/rotate puzzle (human drag)
   python3 agent_solve.py slider --px 180           # slider captcha (dx pixels)
   python3 agent_solve.py click --x 700 --y 420     # any absolute human click
   python3 agent_solve.py audio                     # reCAPTCHA audio solver (faster-whisper, local)
   python3 agent_solve.py reload                    # new challenge
   python3 agent_solve.py type "AB12" --input "#captcha"
   ```
3. Verify with `status` after each action; the task process resumes automatically on clear.

Verified end-to-end: background task paused -> agent analyzed the screenshot -> clicked the right
tiles (1,5,9) -> task detected SOLVED and completed. Local mock challenge:
`testserver/challenge.html` (http://127.0.0.1:8788).

## IP change / Proxy support (free)

Chrome runs through any SOCKS5/HTTP proxy via `PROXY_URL`:

```bash
PROXY_URL=socks5://127.0.0.1:9050 ./sandbox_run.sh run.py --task tasks/example_task.py --sandbox
```

**Tor (free, included):** started by `/tmp/run_tor.sh` (SOCKS5 :9050, ~20s bootstrap).
To rotate the IP, restart Tor (a new circuit = a new exit IP).

**Honest reality:**
- Free IPs (Tor / public proxies) are datacenter/Tor IPs — Google distrusts them even more.
- With headed Xvfb + the human engine, DuckDuckGo ran without a challenge even on a Tor IP (verified).
  Google is still stricter — when a challenge appears, solve it in the AI-in-loop.
- Reliable options: (1) run on your own PC (residential IP + real fingerprint), or
  (2) a residential proxy (in `PROXY_URL`), or
  (3) keep solving challenges in the AI-in-loop.

### VPN extension mode (free, cleaner IPs than Tor/proxies)

A reputable free VPN extension (Browsec) runs **inside Chrome** — its exits are
cleaner datacenter IPs than Tor/public proxies, with no keys, accounts or
payment. The extension is downloaded straight from the Chrome Web Store and
driven over CDP (accept ToS → Start VPN → pick country → verify exit IP):

```bash
# one-shot: connect + verify the exit IP
python -m core.vpn_ext --country "United States"
python -m core.vpn_ext --country "Singapore"
python -m core.vpn_ext --status          # current exit IP of the browser
```

Or fully manual: download once with
`python -c "from core.vpn_ext import download_browsec; print(download_browsec())"`,
relaunch Chrome with `--load-extension=<dir>`, and click the popup yourself.

Notes:
- Launch Chrome **without** `--proxy-server` when using the extension
  (the extension controls routing itself).
- Free-tier countries typically include US, UK, NL, DE, Singapore and a few
  more; other countries are premium.
- A VPN only changes your IP — region gates that are tied to an *account*
  (set when the account was created) stay locked regardless of IP.

## Files

| File | Purpose |
|---|---|
| `core/stealth_chrome.py` | Chrome launch + CDP connect (Patchright) |
| `core/devices.py` | Device profiles: desktop Linux/Windows + mobile |
| `core/human.py` | Mouse / touch / typing / scroll human behavior |
| `core/captcha.py` | Challenge detection + solver chain + agent takeover |
| `core/free_solver.py` | Free solvers: audio (faster-whisper), OCR (ddddocr), agent-pack, raw press, slider drag |
| `core/recorder.py` | ffmpeg screen recording (local runs) |
| `core/sandbox.py` | Xvfb headed Chrome + CDP screencast recording |
| `core/vpn_ext.py` | Free VPN extension (Browsec): download, CDP-drive popup, exit-IP verify |
| `core/live.py` | Live shared browser: watch link + human takeover (stdlib only) |
| `core/bot.py` | Task API |
| `run.py` | CLI runner (`--device`, `--sandbox`, `--launch`, `--record`, `--live`) |
| `agent_solve.py` | AI-in-loop puzzle solver toolkit |
| `scripts/bootstrap_sandbox.sh` | One-command no-root sandbox setup |
| `testserver/` | Local mock challenge for testing |
| `Dockerfile` / `entrypoint.sh` / `docker-compose.yml` | Full browser environment |

## Note

This setup is for your own workflows, testing, and permitted automation. Respect the target
websites' terms of service and rate limits — `read()` / `pause()` are on by default for a reason.

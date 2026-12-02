# Setup report — headed-chrome local (VM)

Date: 30 Nov 2026. Repo: khizar3125/headed-chrome @ a31cdae. Local copy: `~/workspace/headed-chrome-local/`
GitHub repo ko kuch nahi hua — no push/commit/PR. Sirf local copy.

## Kya setup hua
- Repo GitHub CLI se download hua (35 text files; `core/__init__.py` 0-byte tha, khali banayi).
- venv: `~/workspace/headed-chrome-local/.venv` (Python 3.12.3).
- `requirements.txt` install: patchright 1.64.4, requests 2.34.2, python-dotenv 1.2.4.
- `patchright install chromium` se Chromium 156.0.8078.4 + ffmpeg cache download hua
  (`~/.cache/ms-playwright/`). Ye zaroori tha — neeche dekho.
- System Xvfb :99 (1024x768) aur local testserver http://127.0.0.1:8788 chal rahe hain.
- Sab core modules import hote hain (alerts, devices, human, bot, captcha, live, sandbox, ...).

## Kya nahi hua aur kyun
- **Docker: nahi hai, use nahi hua.** Repo ka Docker rasta is VM par nahi chal sakta.
  Sandbox mode system Xvfb + ms-playwright Chromium se chalaya.
- **`/opt/meta-chromium/chrome` (Muse Browser 157) se headed Chrome NAHI chala.**
  Direct launch karte hi ye error dekar exit hota hai:
  `Hatch WebGL domain policy is required for browser startup`
  Ye binary Muse ke managed browser environment ke bahar start nahi hoti.
  Isliye smoke test ke liye patchright wala Chromium 156 use kiya.
- **RAM:** available ~530–1090MB ke beech raha (free ke hisab se badalta hai).
  1024x768 headed Chromium + Xvfb + Python bina OOM ke chala. 1920x1080 par
  test nahi kiya — RAM tight hai, chhota window hi rakho.

## Tests — pass/fail
| Test | Result |
|---|---|
| Sab core modules import | PASS |
| `core.alerts.notify()` bina config (fail-open, False) | PASS |
| `core.devices`: 5 profiles, UA build, galat device par ValueError | PASS |
| `run.py --help`, `live.py --help` | PASS |
| Xvfb :99 + testserver HTTP 200 | PASS |
| Headed Chrome launch + CDP connect (Chromium 156) | PASS |
| Mock challenge solve (tiles 1,5,9 + Verify, Bot + raw_press) | PASS — "Verification complete" |
| `detect_challenge` mock par None (expected, real captcha nahi) | PASS |
| `agent_solve.py status` (free_solver fix ke baad) | PASS — pack.json bana |
| `core/live.py` server, live link HTTP 200 (5197 bytes) | PASS (page hi; MJPEG stream + takeover click test nahi hua) |
| Screencast recording → MP4 | PASS fix ke baad — 13.1s, 130,743 bytes, ffprobe OK, frame visually verified |
| `run.py --task tasks/local_smoke_task.py --sandbox` end-to-end | PASS — task complete + MP4 auto-save |
| `vault.py create/list` | PASS |
| Live website / real CAPTCHA test | NAHI KIYA (rule) — sirf local mock |

## Bugs mile aur fix hue (local copy only)
Poori detail: `LOCAL_FIXES.md`. Mukhtasar:
1. **CRITICAL:** `core/free_solver.py` repo me thi hi nahi — `agent_solve.py` crash karta tha. Nayi banayi.
2. `start_xvfb()` normal Linux par hamesha False — system Xvfb fallback lagaya.
3. **Recording kabhi banti nahi thi:** ms-playwright ffmpeg me image2 demuxer + libx264 dono nahi; 0-based frames vs ffmpeg start_number 1. System ffmpeg prefer + `-start_number 0` + error print.
4. `--sandbox` par recording auto-start nahi hoti thi (rootfs check) — condition fix.
5. `Linux armv81` typo → `armv8l` (Pixel 7 + Galaxy S23).
6. Docstring me ghair-maujood `run.py --check-device` ka hawala — fix.
7. `Recorder` video size hardcoded 1920x1080 — `RECORD_SIZE` env override.

## Ab kaise chalao (is VM par)
```bash
cd ~/workspace/headed-chrome-local
# Xvfb :99 aur testserver pehle se chal rahe hain (neeche "chal kya raha hai" dekho)
DISPLAY=:99 RECORD_FPS=10 .venv/bin/python run.py --task tasks/local_smoke_task.py --sandbox
# dusra task: .venv/bin/python run.py --task tasks/<task>.py --sandbox --device pixel-7
```
Note: `CHROME_BIN` env set karne ki zaroorat nahi — `core/sandbox.py` ms-playwright
Chromium khud dhoond leta hai. `/opt/meta-chromium/chrome` use mat karo (upar error dekho).

## Chal kya raha hai (report likhte waqt)
- Xvfb :99 (1024x768) — chal raha hai
- testserver http://127.0.0.1:8788 — chal raha hai
- Chrome: smoke tests ke baad band kar diya gaya (RAM khali karne ke liye); `run.py --sandbox` use dobara khud chala lega
- Live server: sirf smoke test ke dauran chala tha, ab band hai

## Next steps (Khizar / parent ke liye)
1. `LOCAL_FIXES.md` wale 7 fixes ko GitHub repo me merge karna hai ya nahi — Khizar decide kare; local copy se push karne ka koi step nahi liya.
2. README vs code drift (ocr_captcha maujood nahi, captcha.py vs agent_solve.py ka "solvers hain / nahi hain" tazad) — decide karke ek side theek karni hai.
3. Audio solver (`solve_recaptcha_audio`) ke liye faster-whisper install karna hoga (torch + ~75MB model) — is VM ki RAM par bhari padega; apne PC par behtar hai.
4. Mobile profile (pixel-7) ka headed smoke test abhi nahi hua — agli baar `--device pixel-7` se chalana.

# Mobile Shorts setup — one-time, reusable (LOCAL COPY ONLY)

Pixel 7 headed Chrome, portrait window, touch on, full-browser x11grab
recording, converted to exact YouTube Shorts 720x1280 (9:16). Set up once
(Fix 17 + Fix 18 + Fix 19 + Fix 20); every later Short reuses the same commands —
no re-setup.

## How it works (Fix 19 — full mobile fidelity, no desktop trace)

The recording itself is a normal desktop Chrome window (tab strip +
address bar on top). The **converter** removes every desktop trace:

1. **Crop the page only** — the raw 432x974 frame holds the Chrome window
   at (10,10). The desktop tab strip (y 10–48) and address bar (y 48–92)
   are cropped away; only the real mobile page survives
   (`crop=400:590:10:94` — 400px wide so the desktop scrollbar on the
   right edge is cut out too).
2. **Hide the mouse cursor** — the run uses `RECORD_DRAW_MOUSE=0` (a phone
   screen recording has no arrow cursor; a visible arrow would give the
   desktop away). Default stays 1 for desktop videos (Fix 16 behaviour).
   The X pointer is also parked at (0,0) right after the recorder starts
   (`XPointer().move(0, 0)` in the task) — the X server composites the
   pointer sprite into x11grab frames even with `RECORD_DRAW_MOUSE=0`, so
   parking it outside the crop is what actually keeps it out of the video.
3. **Draw a fake phone UI over the page** (`core/mobile_overlay.py`, PIL):
   status bar (time, signal, 5G, Wi-Fi, battery), mobile Chrome address
   bar (lock + domain + tab count + menu), Android 3-button nav bar
   (back / home / recents). The middle stays transparent so the real page
   shows through. The domain in the address bar must match the recorded
   site (e.g. `en.wikipedia.org` — both the Cat and Felidae pages were on
   that host).
4. **Live status-bar clock** — the converter reads the touch-events JSON
   (`wall_start`, real PKT time at recording start) and draws the clock as
   wall_start + frame time, so the time ticks across a minute boundary
   instead of freezing (Fix 18's static time was a giveaway on longer
   clips). The overlay is cached per (minute, tab count).
5. **Touch ripple** (`core/touchlog.py` + `core/human.py` + converter) —
   every tap and swipe is logged with its real coordinates and timing
   (`touchlog.tap/swipe/tab_count/tabs_open/tabs_close`, saved to
   `data/touch_events_<ts>.json`). The converter draws a dark-grey
   expanding/fading circle (0.6s) at the tap point and a circle that
   follows the finger path with a fading trail during swipes — exactly
   what a real phone screen recording shows. White ripples are invisible
   on white pages, so the ripple is dark grey (70,70,70) with an alpha
   fade. Ripples are clamped to the 412x915 viewport AND to the output
   page area (y 152..1184), so a touch below the cropped area never draws
   on the nav bar.
6. **Mobile Chrome tab switcher** — the task screenshots each page
   (`data/tab_cards/*.png` + `cards.json`) and logs `tabs_open` /
   `tabs_close` events. In that window the converter replaces the whole
   screen with a drawn Chrome Android tab grid: status bar on top (system
   UI stays visible above the switcher on a real phone), "Search tabs" bar,
   2 cards per row with real page thumbnails, titles, domains and close X
   on each card, "+ New tab" button + menu at the bottom. The tab-count
   badge in the address bar is dynamic — it flips 1 → 2 when the second
   page opens (from `tab_count` events).
7. The page itself is genuinely mobile: Pixel 7 profile (`core/devices.py`,
   Android 14 UA, 412px viewport, DPR 2.625, touch), real touch
   swipe-scrolls. The link tap uses a mouse click (`loc.click()`) — CDP
   touch taps on Wikipedia links are flaky (sometimes no click at all,
   while a mouse click always navigates); with touch emulation on, the
   page still sees touch events from the click, and the ripple is drawn
   from the logged coordinates either way. `--app` mode was tried and
   does NOT work with this runner — Playwright's `new_page()` opens a
   normal window, so the `--app=about:blank` flag (`CHROME_APP_MODE=1`,
   kept env-gated in `core/sandbox.py`) changes nothing; the crop does the
   real work. `context.new_page()` opens a SEPARATE 500x828 window, not
   a tab — so multi-tab Shorts stay single-tab and the tab counter /
   switcher are drawn by the converter, like the rest of the phone UI.

## Fix 20 — dark look, Khizar's real screenshots matched (LOCAL COPY ONLY)

Khizar sent 8 screenshots of his real dark-mode Android Chrome. Real
Android/emulator is NOT possible here (free RAM ~160 MB, no /dev/kvm, no
qemu/SDK; an emulator needs 2–4 GB + KVM), so the overlay was rebuilt to
match them pixel-faithfully (`core/mobile_overlay.py`, dark rewrite):

- Dark theme everywhere: #1f1f1f background, #2e2e2e panels, #3a3a3c
  pills. Status bar: 12-hour live clock, shield icon, Wi-Fi, "Vo" over
  "LTE", signal bars, cycling data speeds (31.3 / 56.5 / 230 K/s — from
  his screenshots), battery outline with "82" inside. Toolbar: home
  icon, address pill with **no lock** (his screenshots show none), "+"
  button, tab-count square, 3-dot menu. Nav bar: curved back arrow,
  circle home, rounded-square recents.
- Drawn screens: **New Tab Page** (Google wordmark in brand colours,
  search pill, AI Mode / Incognito pills, GENERIC shortcuts
  Wikipedia/Google/YouTube/News, generic news card), **3-dot menu panel**
  (top row back/forward/star/download/refresh + New tab / New Incognito
  tab / Add tab to new group + all menu items + Desktop site checkbox),
  **omnibox suggestions** (generic rows) + **Gboard-style keyboard**
  (drawn icons, no emoji glyphs), **dark tab switcher** (blue "+",
  "Search your tabs", 2x2 cards, selected card blue border).
- **Light-grey ripple** on dark pages (dark grey is invisible on dark
  pages; converter flag `--ripple light`). Domain follows real
  navigations via touch-log `domain` events (`core/touchlog.py`:
  `win_open`/`win_close`/`domain` helpers).
- **Force dark:** `page.emulate_media(color_scheme="dark")` did NOT
  darken most pages (google/cat/felidae screenshots came out light).
  Use `CHROME_FORCE_DARK=1` (`core/sandbox.py`, env-gated) →
  `--enable-features=WebContentsForceDark` — the same algorithm Android
  Chrome uses to darken websites. Verified: all pages dark
  (google 40, results 86, wiki 69, cat 61, felidae 82 — mean brightness).
- **Privacy — hard rule:** his screenshots contain his personal things
  (search history, his tabs, "K" avatar). NEVER show those in a video.
  Only generic demo content (Google, Wikipedia, search "wikipedia");
  avatar is a generic person icon. Copy the UI chrome, not the data.

## Fix 21 — pixel-faithful pass, Khizar's Fix 20 feedback (LOCAL COPY ONLY)

Khizar: Fix 20 koshish achhi thi lekin "abhi bhi full same nahi lag
raha — har ek cheez ka color, size, texture same nahi hai, aur thoda
bada bhi lag raha hai". Side-by-side compare kiya — uske 8 screenshots
(720x1640) ko 720x1280 par squash karke Fix 20 frames ke saath rakha —
aur har mismatch ki list banayi, phir sab theek kiya:

- **Scaling ("thoda bada lag raha hai"):** uska phone 720x1640 hai,
  hamara output 720x1280 Shorts format hai. Saare heights, y-coords aur
  font sizes ko S = 1280/1640 = 0.7805 se scale kiya (x-coords same,
  dono screens 720 wide hain). Is se elements ab usi ratio ke lage,
  bade nahi.
- **Colours — measured hex (Fix 20 ke andaze se badle):** screen/NTP bg
  #1f1f1f → **#131314** (yehi sab se bada "texture" farq tha); search
  pill #35383b; AI Mode/Incognito pills #292e36; shortcuts/news cards
  #1e1f20; menu panel #2e2e2e → **#37393b** (halka); switcher bg
  #131314; "Search your tabs" pill #333537; suggestions rows #1b1b1b;
  keyboard keys #373c41, space bar #292e33; shortcut circles #282a2c;
  tab card fill #1d1c21; Google results page bg #22242a; Wikipedia
  language page bg #101418. Standalone render karke har colour ko
  sample karke verify kiya — sab real screenshots se exact match.
- **Sizes/heights (Fix 20 se badle):** STATUS_H 54→58, ADDR_H 98→90,
  NAV_H 96→78, PAGE_Y 152→148, PAGE_H 1032→1054; nav bar me divider
  line hatayi (real me nahi hai); back icon C-arc + top-right dot,
  recents mirrored C-arc + top-left dot, home circle outline r=21.
- **Status bar:** clock x=28 bold 29px → **x=113, regular 24px**;
  shield clock text ke end ke baad; Vo/LTE/speed fonts chhote.
- **NTP:** doodle card x198–521 y187–288, festive bokeh dots +
  silver-white "Google" wordmark size 76 (Fix 20 me chhota plain
  wordmark tha); search pill y337–449 (112 tall, Fix 20 me 80);
  AI pills y476–554; **AI Mode icon ab magnifier + sparkle hai**
  (Fix 20 me sirf star tha); shortcuts card y593–772, circles r=34;
  news card y799–1052, thumbnail 145×93.
- **Toolbar:** address pill y74–148, domain font 23; tab-count square
  36×36 at (575,103); "+" at (475,103); menu dots x=668; home icon
  door notch ke saath 32×28; avatar radius 27→22 (generic person icon).
- **Menu:** panel #37393b, x195–720, top y72; top circles r=27;
  item font 23 (18 items panel me fit).
- **Suggestions + keyboard:** pill y55–141 (86 tall); rows pitch 90,
  font 24; mic x~535, Lens x~620; keyboard y0=780, keys 82 tall,
  pitch 90.
- **Switcher:** first card row y289–733 (444 tall); "Search your tabs"
  pill [32,180,688,242] #333537 — **magnifier icon hataya (real me
  text-only hai)**; titles regular 23; favicon 37px.
- **Donation banner (Fix 21b — run 1 ke baad mila):** "I already
  donated" click karne se wikipedia.org par persistent "Thank you for
  donating recently!" banner aa jata hai (aur article pages par bhi
  banner rehta hai). Fix: `_dismiss_donation` ab **CLOSE × pehle**
  click karta hai, phir MAYBE LATER, aakhir me I ALREADY DONATED; aur
  Felidae page par bhi dismiss karta hai. Run 2 me banner kahin nahi
  aaya — language page aur Felidae card dono clean.
- **Blue dot (Fix 19/20 ka leftover):** pixel-level scan se verify
  kiya — actual frames me koi isolated blue dot nahi hai (preview
  downscale me blue link pixels alias hokar dot jaisa lagte hain).
  Is liye iska peechha chhod diya; agar kabhi real frame me dikhe to
  phir dekhenge.
- **Baaki chhote farq (by design):** doodle letters flat silver-white
  hain (real metallic gradient hai — video scale par farq nahi padta);
  shortcuts/news me generic letters/drawn thumbnail hain (real
  favicons/photos — privacy rule ki wajah se copy nahi karte).

Fix 21 test task: `tasks/mobile_shorts_fix21_task.py` (Fix 20 task ki
copy, tap points naye geometry ke mutabiq: NTP pill (360,393), menu
(672,103), tab button (575,103), Felidae card (181,511); donation
dismiss helper bhi). Verified output:
`data/recordings/mobile_full_720x1280_20261201_182619.mp4` — **128.3s,
720x1280, 10fps, 2.0 MB** (copy in
`~/workspace/your_files/shorts/mobile-full-look/mobile_full_720x1280_fix21_20261201.mp4`).
Frames side-by-side uske screenshots se compare kiye: t=4 NTP
(clock x=113, doodle card, tall pill, AI pills — sab match), t=9
suggestions + keyboard (generic rows, pitch 90), t=35 results,
t=55 **wikipedia.org language page CLEAN** (poora language grid,
wordmark + search, koi banner nahi), t=85 Cat, t=98 Felidae tap
ripple, t=116 menu (panel #37393b, saare items), t=121 switcher
(text-only search pill, clean cards — Felidae/Wikipedia cards me
koi banner nahi). Raw: `data/recordings/session_20261201_182619.mp4`,
events `data/touch_events_20261201_182829.json` (wall_start 23:26:19
PKT): NTP 2–7s, suggest 7–12s, results 24.5s, wikipedia.org 47.1s,
en.wikipedia.org 77.1s, Felidae tap 97.6s, menu 114.4–118.4s,
switcher 119.4–123.4s.

**Agle Short ke liye exact run command** (Fix 21 task ko base banao —
yehi verified setup hai):

```bash
Xvfb :99 -screen 0 432x975x24 >/tmp/xvfb.log 2>&1 &
DISPLAY=:99 CHROME_IGNORE_CERT_ERRORS=1 CHROME_FORCE_DARK=1 RECORD_DRAW_MOUSE=0 \
  RECORD_SIZE=432x975 timeout 170 .venv/bin/python -u run.py \
  --task tasks/mobile_shorts_fix21_task.py --sandbox --device pixel-7 \
  --proxy http://127.0.0.1:8888
.venv/bin/python -m core.mobile_overlay --src data/recordings/session_<ts>.mp4 \
  --crop-x 10 --crop-y 94 --crop-w 400 --crop-h 590 --domain en.wikipedia.org \
  --events data/touch_events_<ts>.json --cards data/tab_cards \
  --out data/recordings/mobile_full_720x1280_<ts>.mp4 --ripple light
```

## Fix 22 — Human review pass + asal typing (LOCAL COPY ONLY)

Khizar ka Fix 21 feedback: typing wala box (keyboard) nahi khulta, keys
par click nahi hota, aur bhi bahut si cheezein human ki tarah notice nahi
ki gayi theen; koi trick dhoondho jisse mobile ka poora interface asal mein
aa jaye. Fix 21 video poori dekh kar mismatch list banayi, sab theek kiye:

- **Typing ab asal hai:** pill tap → keyboard slide-up (0.3s) → har letter
  key par asal tap (0.30s/char, `touchlog.key` event + key highlight +
  ripple) → text pill me letter-by-letter + caret → suggestions
  prefix-filter → "go" key tap → keyboard slide-down. JS focus
  (`textarea[name=q]`) — `box.click()` 5s stability wait par timeout
  hota tha, keyboard 5s khaali baitha rehta tha. Real box value verify
  hoti hai; Enter retry + direct-URL fallback hedge hai.
- **Domain/tab-count ab navigation confirm hote hi log** (commit-goto +
  immediate log) — Fix 21 me pill purana site dikhata tha.
- **Back button asal me kaam karta hai** (`page.go_back(wait_until=
  "commit")` — default "load" wait 30s hang hota tha).
- **Menu + tab switcher 0.25s fade; swipe trail ek faint dot;**
  `_stable_box` jaldi give-up (dead air khatam); result/English link
  par scroll-into-view + tap ripple.
- **Result link (3 take lage):** Google results page ka "Article" result
  `<a>` hai hi nahi — plain SPAN hai JS-driven card ke andar (probe se
  verify). Fix: `page.get_by_text("Article", exact=True)` span par tap —
  click bubble karke card handler tak jata hai. Result card seedha
  `en.wikipedia.org/wiki/Wikipedia` article par le jata hai (portal nahi),
  is liye English tap sirf portal par hota hai; en.wikipedia.org par ho to
  skip (commit-goto Cat edit cut hai).
- **Asal mobile interface — investigate kiya, nahi mila:** no /dev/kvm,
  no qemu/emulator/adb, no Android SDK/Waydroid, free RAM ~189 MB —
  emulator ko 2–4 GB + KVM chahiye. Cloud emulators (Appetize free tier,
  BrowserStack/LambdaTest/Genymotion) ko signup/payment chahiye — koi
  account/login nahi kiya, sirf feasibility check. Chrome flags ya
  Firefox se asal Android UI nahi milta. Overlay hi tareeqa hai.
- **Final test (Fix 22f):** raw `data/recordings/session_20261201_190343.mp4`
  — **73.8s, 432x974, 10fps, 1.52 MB**; events
  `data/touch_events_20261201_190457.json` (wall_start 2 Dec 2026 00:03:43
  PKT): typing 5.5–8.4s, result tap 20.6s → wikipedia.org 21.7s, Cat
  32.0s, Felidae tap 47.4s → tab 4 47.7s, back tap 58.1s → domain 58.2s,
  menu 62.2–65.2s, switcher 66.2–69.2s. Fix 21 se 54.5s chhoti (dead air
  khatam). Final: `data/recordings/mobile_full_720x1280_20261201_190343.mp4`
  — **73.8s, 720x1280, 10fps, 2.68 MB** (copy in
  `~/workspace/your_files/shorts/mobile-full-look/mobile_full_720x1280_fix22_20261201.mp4`).
  Frames verify: t=5.8 "w|" + caret + 'w' key ripple, t=20.7 "Article"
  par ripple, t=47.5 Felidae link par ripple, t=66.5 switcher 4 cards.

**Agle Short ke liye exact run command** (Fix 23 task ko base banao —
yehi verified setup hai):

```bash
Xvfb :99 -screen 0 432x975x24 >/tmp/xvfb.log 2>&1 &
DISPLAY=:99 CHROME_IGNORE_CERT_ERRORS=1 CHROME_FORCE_DARK=1 RECORD_DRAW_MOUSE=0 \
  RECORD_SIZE=432x975 timeout 170 .venv/bin/python -u run.py \
  --task tasks/mobile_shorts_fix23_task.py --sandbox --device pixel-7 \
  --proxy http://127.0.0.1:8888
.venv/bin/python -m core.mobile_overlay --src data/recordings/session_<ts>.mp4 \
  --crop-x 10 --crop-y 94 --crop-w 400 --crop-h 590 --domain google.com \
  --events data/touch_events_<ts>.json --cards data/tab_cards \
  --out data/recordings/mobile_full_720x1280_<ts>.mp4 --ripple light
```

## Fix 23 — Human review pass, Khizar: "general wala hissa bacha hai, aaj 5% general aur use kar ke mobile browser ko aur achha karo — khud dekho kya kharab/alag lag raha hai" (2 Dec 2026, LOCAL COPY ONLY)

Fix 22 test video frame-by-frame dekhi + uske 8 screenshots se side-by-side
compare ki (pixel sampling se measure kiya, guess nahi). Mismatch list:

- **Pehle ~2s pill me ghalat domain** ("en.wikipedia.org" jabke google.com
  par the): converter ka default `--domain` arg pehle domain event se pehle
  dikhta tha; aur touchlog recorder se pehle start hota tha (recorder
  startup ~1s), is liye pehla domain event t=2.0 par aata tha.
- **Keyboard geometry ghalat thi:** Fix 21 ne key ki HEIGHT ke bajaye PITCH
  (~110px in 1640) measure kar li thi — keys 82 tall the (real 63), poora
  keyboard ~27px upar baitha tha. Toolbar strip bhi #131314 par bani thi
  (real #292e33 toolbar / #1e2125 key area).
- **Toolbar icons aadhe size ke the** (28px, real 55-70px): grid 3x3 chhote
  dots tha (real 2x2 bade squares), gear suraj jaisa tha (spokes, daant
  nahi), mic dark blob tha grey circle par (real WHITE mic), GIF bright
  tha (real dimmed/disabled), clipboard khaali box tha (real 3 lines).
- **Suggestions flat theen:** poori screen #1b1b1b par flat rows (real:
  poori screen #282a2c, rows rounded #1b1b1b panel par, panel top y~150).
- **Tab switcher cards 444 tall the** — Fix 21 ne row height 1640px me
  measure karke (435) seedha 1280 value bana di thi; real cards 320x330
  hain, is liye 2nd row nav bar se cut hoti thi. Centre pill 180 wide tha
  (real 80), search pill y 180-242 tha (real 162-224).
- **NTP me khaali jagah:** 4 shortcuts ke baad card khaali (real me 5th
  shortcut aadha cut dikhta hai, row scroll hoti hai); pehle news card ke
  neeche khaali space (real me 2nd news card peek karta hai).
- **Language portal gayab tha:** Fix 22 ka result tap seedha en.wikipedia.org
  article par le jata tha, is liye wikipedia.org portal (uski screenshot 2)
  kabhi nahi aata tha.
- **Pill navigation ke saath hi flip ho jata tha** jabke page ~0.8s baad
  paint hota hai (t=22 par bhi Google results dikh rahe the, pill pehle hi
  wikipedia.org ho gaya tha).
- **Ripples thode solid the:** tap disc grey solid lagta tha, key highlight
  poori key + neighbours cover karta tha.
- **Keyboard khula ho to nav bar ka right icon** recents C-arc dikhata tha
  (real: hide-keyboard inverted-U + dot).
- **Neela dot — dobara check kiya, chhedna nahi:** raw recording me bhi hai,
  har run me usi jagah (Wikipedia article toolbar divider, bookmark ribbon
  ke neeche), ~1-2s — Wikipedia ka apna bookmark/saved-status indicator
  hai, asal phone par bhi dikhega. Paint-over nahi karna.

Fixes (`core/mobile_overlay.py` + naya `tasks/mobile_shorts_fix23_task.py`):

- **Timeline:** recorder pehle, `touchlog.start()` uske turant baad (domain
  event ab t=0.01 par); converter default = pehle domain event ka address;
  domain/tab-count flips par 0.8s settle delay (measured paint lag).
- **Keyboard:** Y0 780→807, ROW_DY [56,146,236,326]→[81,162,240,320], KEY_H
  82→63; toolbar strip #292e33, key area #1e2125; icons dobara (2x2 grid
  squares, sticker folded corner, GIF dimmed, clipboard 3 lines, toothed
  gear — menu ka "settings" icon bhi gear bana, suraj nahi — white mic
  64px grey circle par); numbers keys ke top-RIGHT (pehle top-left); nav
  bar keyboard-open variant (inverted-U + dot).
- **Suggestions:** screen #282a2c, rounded panel [16,150,704,807+kb_dy]
  #1b1b1b, rows y=200 pitch 86; status/nav bars #282a2c; pill y 70-144.
- **Switcher:** CARD 320x330, margin 30, row gap 28, col gap 20, row0 y=250;
  centre pill [276,75,356,137] (count + grid andar); search pill
  [32,162,688,224]; "+" 79x62 [32,75,111,137].
- **NTP:** 5th shortcut (cx=700, card edge par clipped) + 2nd news card
  peeking [32,1075,688,1202].
- **Portal wapas:** result tap ke baad agar article par land ho to
  `bot.goto(WIKI_HOME)` — portal stop wapas, phir English tap as usual.
- **Ripples:** tap 18+42p/alpha 120, key 12+26p/120, swipe dot 20/150.
- **Final test:** raw `data/recordings/session_20261202_101217.mp4` —
  **83.4s, 432x974, 10fps, 1.53 MB**; events
  `data/touch_events_20261202_101341.json` (wall_start 2 Dec 2026 15:12:18
  PKT): domain google.com **t=0.01**, search domain + tab 2 **t=8.01**,
  portal wikipedia.org **t=28.97**, en.wikipedia.org + tab 3 **t=39.83**,
  Felidae tap **t≈56** → tab 4 **t=56.32**, back → en.wikipedia.org
  **t=66.64**, menu **70.79–73.79**, switcher **74.79–77.79**. Final:
  `data/recordings/mobile_full_720x1280_fix23_20261202.mp4` — **83.6s,
  720x1280, 10fps, 2.59 MB** (copy in
  `~/workspace/your_files/shorts/mobile-full-look/mobile_full_720x1280_fix23_20261202.mp4`).
  Frames verify: t=0.5 NTP frame 1 se (5th shortcut + 2nd news card),
  t=6 typing "wikiped|" + 'd' key highlight/ripple + bada toolbar + panel,
  t=8.5 pill "google.com" → t=9.5 "google.com/search?q=wi" (0.8s settle),
  t=14 results (pill "google.com/search?q=wi", tab 2), t=30 **portal wapas**
  (language grid, uski screenshot 2 jaisa), t=40 en.wikipedia.org main page
  (English tap ke baad), t=72 menu (Settings icon ab gear hai), t=76
  switcher (dono rows poori, neeche khaali jagah, centre pill 80 wide).
  **Koi personal data kahin nahi — avatar generic, shortcuts/suggestions
  generic, tabs sirf demo pages.**
- **Usage:** shuru 43% → khatam 45% (live check) — ~2% general share se
  (budget ~5% tha, andar hai). Video generation tool bilkul use nahi hua
  (sirf code + headed Chrome + ffmpeg). Video reserve 37% untouched (koi
  Short nahi bana). Reset 5 Dec 2026 2:03 PM PKT.

## Run (every Short)

```bash
# 0. Clean stale screencast dirs first — /tmp is a 512M tmpfs and crashed
#    runs leak hundreds of MB (runner writes every screencast frame as a
#    JPG to /tmp/screencast_*, deleted only on a clean stop):
rm -rf /tmp/screencast_*

# 1. Proxy forwarder (Chrome rejects auth-bearing proxy URLs; this adds
#    the auth from the environment). Start once per session:
setsid nohup python3 /tmp/fwdproxy.py >/tmp/fwdproxy.log 2>&1 < /dev/null &

# 2. Mobile run (from ~/workspace/headed-chrome-local). python -u: without
#    it, buffered stdout is lost when `timeout` kills the run:
#    CHROME_FORCE_DARK=1 — Fix 20: real dark pages (emulate_media dark does NOT work).
DISPLAY=:99 CHROME_IGNORE_CERT_ERRORS=1 CHROME_FORCE_DARK=1 RECORD_DRAW_MOUSE=0 RECORD_SIZE=432x975 \
  timeout 170 .venv/bin/python -u run.py --task tasks/<your_mobile_task.py> \
  --sandbox --device pixel-7 --proxy http://127.0.0.1:8888
# NOTE: the run may hang after the task's visible work is done (see Fix 18
# "hang" note below). The recording keeps growing meanwhile — once the
# footage you need is captured, stop run.py, then SIGINT the ffmpeg
# recorder so the MP4 gets its moov atom and is playable:
#   kill -INT <ffmpeg-pid>   (find it with: ps aux | grep "[f]fmpeg.*x11grab")

# 3. Convert the raw recording to exact 9:16 with phone UI + ripples +
#    tab switcher (events JSON + cards dir come from the task).
#    --ripple light for dark pages (Fix 20), --ripple dark for light pages:
.venv/bin/python -m core.mobile_overlay \
  --src data/recordings/session_<ts>.mp4 \
  --crop-x 10 --crop-y 94 --crop-w 400 --crop-h 590 \
  --domain <site-domain-like-en.wikipedia.org> \
  --events data/touch_events_<ts>.json --cards data/tab_cards \
  --out data/recordings/mobile_full_720x1280_<ts>.mp4 --ripple light
# Verify frames yourself before using it:
#   ffmpeg -ss 5 -i <out> -frames:v 1 /tmp/check1.png   (tap ~14.6, switcher ~22)
# Copy the verified file to ~/workspace/your_files/shorts/<name>/ for a
# stable link (paths under headed-chrome-local once showed "video not found").
```

Test task that proves the setup: `tasks/mobile_shorts_fix19_task.py`
(Wikipedia mobile Cat article: read, swipe-scroll, tap Felidae link,
open the tab switcher, pick the Felidae card, final swipe).
Verified output: `data/recordings/mobile_full_720x1280_20261201_165820.mp4`
— 28.8s, 720x1280, 10fps, 940 KB (also copied to
`~/workspace/your_files/shorts/mobile-full-look/`). Frames checked at
t=5.3 (swipe ripple + fading trail), t=14.8 (tap ripple on the Felidae
link), t=22–23 (tab switcher: status bar, Search tabs, 2 real cards,
+ New tab), t=24.9 (tab count "2", final swipe ripple): status bar +
address bar + real mobile page + nav bar, no tab strip, no cursor, no
scrollbar, no black side bars, ripples visible on white pages.

Fix 20 test task: `tasks/mobile_shorts_fix20_task.py` (dark look —
NTP → search pill → suggestions + Gboard → Google results
"wikipedia" → wikipedia.org language page → Cat → Felidae tap →
3-dot menu → 4-card tab switcher → final swipe). Verified output:
`data/recordings/mobile_full_720x1280_20261201_175355.mp4` — **102.3s,
720x1280, 10fps, 2.55 MB** (copy in
`~/workspace/your_files/shorts/mobile-full-look/mobile_full_720x1280_fix20_20261201.mp4`).
Frames checked against Khizar's 8 real screenshots at t=0.5 (dark
Google homepage, no blank), t=4 (NTP), t=9 (suggestions + keyboard),
t=25/26.6 (dark Google results), t=52 (wikipedia.org language page),
t=72 (Cat article dark), t=81.4 (Felidae + tap ripple, pixel-verified
at exactly (273,573)), t=90 (3-dot menu), t=95 (4-card switcher),
t=100 (final swipe): all dark, no personal data anywhere, tab count
1 → 2 → 3 → 4, clock ticks 10:53 → 10:55 PM.

## Notes / honest limits

- The phone UI is a **drawn overlay**, not real Android Chrome — the
  address bar shows only the domain (it cannot change mid-video if the
  page navigates to another host). For one-site Shorts this is invisible;
  if a Short visits two hosts, convert the segments separately with each
  domain and concat them. The status-bar clock now ticks (Fix 19) and the
  tab count is dynamic, but battery stays at 87% through the clip.
- The tab switcher and tab counter are drawn by the converter (see point
  7 above) — `context.new_page()` cannot make a real second tab in this
  runner.
- The link tap is a mouse click, not a CDP touch tap (CDP touch taps on
  Wikipedia links are flaky — probes 2/3/8/9). The ripple is drawn from
  the logged coordinates either way, and with touch emulation on the page
  sees touch events from the click. Swipes are real CDP touch and scroll
  reliably.
- **Small blue dot (Fix 19, still present in Fix 20, minor):** a ~10px solid blue disc
  appears on the article toolbar divider for ~1–2s around the tap
  (raw frame coords ≈ (307,298), output ≈ (535,510)) and then vanishes.
  It is NOT the X cursor — the pointer is parked at (0,0) (verified live
  with `XPointer().pos()`) and the dot is absent from page screenshots
  (it is not page content either); it appears at tap time in three
  different runs at the same spot. It reads as a UI detail on the divider
  and does not reveal desktop, but it is a known artifact to watch for.
- **Fix 20 leftovers:** the search-box click can time out in the task
  (textarea click stall) — the task falls back to opening the results
  URL directly, and the suggest window + keyboard still render, so the
  footage looks right. The Wikipedia donation banner can scroll into
  view on the language/Felidae pages — real page content, but cut or
  scroll past it in a scripted Short. Battery stays at 82% through the
  clip (drawn UI, not real Android).
- `CHROME_IGNORE_CERT_ERRORS=1` is test-only (VM egress proxy MITMs TLS).
  Never use it on real sites / logins.
- First navigation through the proxy can fail once with
  ERR_CONNECTION_CLOSED — the setup task retries once.
- `core/devices.py` keeps the CDP session alive for the whole run, or the
  device-metrics override silently drops mid-run (see Fix 17).
- `core/recorder.py` forces even dimensions (odd heights like 975 break
  libx264/yuv420p and produce a 0-byte file) and defaults DISPLAY to
  `:99` (XVFB_DISPLAY) instead of `:0`.
- **Hang (Fix 18, recurs in Fix 19):** the run can get stuck in
  `do_epoll_wait` (Playwright sync API waiting on a CDP reply) after a
  tap/navigation. Mitigations in the Fix 19 task: no `bot.read()` after
  recording starts (plain `time.sleep` — a phone video shows a still
  finger while reading anyway), touch events saved early to
  `data/touch_events_partial.json` as a hedge, outer `timeout 150` as a
  backstop. SIGINT did not interrupt it; only SIGKILL stopped it. The
  recording itself was fine. Workaround above (kill run.py, SIGINT
  ffmpeg). Do not `pkill -f <pattern>` from a shell whose own command
  line contains that pattern — pkill matches your own shell and kills it
  (happened twice during Fix 18). Kill by PID instead.
- Tap timing: navigation through the proxy can take 10s+; a 6s wait once
  declared a SUCCESSFUL tap a miss. Tap wait is 20s. Layout shifts (lazy
  images moving the link) are handled with a stable-box wait +
  `loc.click()` (scrolls into view, stability wait). The link is scrolled
  to viewport y≈300 before tapping so its ripple lands inside the
  cropped area.
- Swipe coordinates: `HumanTouch` refreshes the viewport from
  `_page_size(page)` at swipe time — the size captured at construction
  was the about:blank fallback layout (~980px wide), which logged swipes
  in the wrong coordinate space.
- Cleanup after a run: stop Chrome + Xvfb + forwarder
  (`fuser -k 8888/tcp` for the forwarder; kill Xvfb/Chrome by PID), and
  `rm -rf /tmp/screencast_*` before the next run.

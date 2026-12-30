# Now-playing panel — Heltec WiFi Kit 32 v2

Shows what Windows is playing: 64×64 dithered cover on the left, title/artist
and a progress bar on the right. Works for Spotify, YouTube, VLC, browser tabs —
anything that publishes a Windows media session (SMTC), not just Spotify.

```
┌────────────┬──────────────────┐
│            │ Lunar Dust       │
│   64x64    │ >Aural           │
│   cover    │ Imbalance        │
│            │ ▓▓▓▓▓▓░░░░░      │
└────────────┴──────────────────┘
```

![panel](docs/panel.png)

## Run

```
cd D:\PROJECTS\esp32-music
uv run --python 3.12 --with winsdk --with pillow --with pyserial python agent/music_agent.py
```

- `--demo` — synthetic track + procedural cover, so the panel can be tested with
  no media playing.
- `--dump panel.png` — capture the panel's framebuffer at the end and render it
  to a PNG (how this was verified without looking at the glass).
- `--port COMx` — default is auto-detect by USB ID.

Requires Python **3.12** because `winsdk` has no wheels for 3.14. `uv` fetches it.

## How it works

```
SMTC (Windows) --winsdk--> agent --Pillow dither--> serial 115200 --> ESP32 --> OLED
```

The agent polls the media session every 2 s and pushes state every 250 ms
(`{"t","a","pos","dur","play","n"}`). The cover is dithered to a **512-byte**
1-bit bitmap, sent as hex, and only when the track changes. The ESP does no
decoding — it blits bytes straight into the SSD1306 framebuffer.

The 250 ms tick doubles as the button sampling window. Button (GPIO0):
tap = play/pause, double tap = next, hold ≈1.5 s = previous; the panel sends
`{"cmd":"next"}` back and the agent calls the matching SMTC method.

## Firmware

Text uses a 5×7 bitmap font (`font5x7.py`, 475 bytes for ASCII 32–126, from
Adafruit-GFX glcdfont, BSD). The built-in 8×8 font only fits 8 characters in the
64 px text column; 5×7 gives 10 characters and 8 rows.

```
mpremote connect COM7 fs cp esp32/ssd1306.py :ssd1306.py
mpremote connect COM7 fs cp esp32/font5x7.py :font5x7.py
mpremote connect COM7 fs cp esp32/main.py    :main.py
mpremote connect COM7 reset
```

## Live clock and watchdog

Windows reports playback position in coarse chunks (~4 s), so the board keeps its
own clock: it anchors on each genuinely new position sample and advances
`ticks_ms` in between, redrawing from a 1 Hz soft timer. Measured drift: **−103 ms
over 10.1 s** (that's the 1 s truncation, not accumulation).

The same timer is the watchdog. If no packet arrives for 5 s the panel frames
itself in a border, replaces the progress area with `STALE` and freezes the
clock — so a dead agent is obvious instead of silently lying.

`{"dump":1}` returns two lines: `POS <seconds>` (the exact clock value, for
testing without OCR) and `BUF <framebuffer hex>`.

## Verified

- demo mode: text + procedural cover, framebuffer dumped and inspected
- live Spotify: `Lunar Dust` / `Aural Imbalance`, real cover dithered, progress advancing
- long titles wrap across 3 lines instead of being clipped mid-word

- watchdog: one packet then 9 s of silence → border + `STALE`, clock frozen at `POS 10`
- live: no `STALE` while the agent runs, position tracked to ~0.1 s per 10 s

**Not verified:** the button (needs a physical press) and the "no media playing"
branch (nothing idle during testing).

## Gotchas found while building this

- **`winsdk` time values are `datetime.timedelta`, not WinRT `TimeSpan`** — no
  `.duration`, use `.total_seconds()`.
- **`DataReader.read_bytes()` is an out-parameter call in winsdk.** It returns
  `None` and fills the bytearray you pass in; `read_bytes(n)` and
  `read_buffer_async` both raise. The magic `89504e47` (PNG) is the tell that it worked.
- **glcdfont is indexed by full ASCII**, including the 32 control glyphs. Indexing
  from 32 makes every character draw the glyph 32 slots earlier — the whole panel
  read `$ARK 3IDE` instead of `DARK SIDE`.
- **Opening the serial port resets the board**, so the agent sleeps 2.5 s before
  the first packet.

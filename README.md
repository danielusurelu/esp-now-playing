# Now-playing panel — Heltec WiFi Kit 32 v2

A 128×64 OLED that shows what the computer is playing: dithered album cover on
the left, title and artist on the right, a live progress bar and elapsed time.

Works with **any** app that publishes a Windows media session (SMTC) — Spotify,
YouTube, VLC, browser tabs — because it reads the OS, not the streaming service.

```
┌────────────────┬──────────────┐
│                │ Chan Chan    │
│  64x64 cover   │ >Buena       │
│   (dithered)   │ Vista        │
│                │ ▓▓░░░░░░░░░░ │
│                │ 0:24         │
└────────────────┴──────────────┘
```

![panel](docs/panel.png)

## Hardware

| Part | Notes |
|---|---|
| Heltec WiFi Kit 32 v2 | ESP32-D0WDQ6, 4 MB flash, CP210x UART |
| OLED | onboard SSD1306 128×64, I²C `0x3C`, SDA=GPIO4, SCL=GPIO15, RST=GPIO16 |
| Button | GPIO0 (the `PRG` button), tap / double-tap / hold |
| Link | USB cable — power and data, no WiFi, no pairing, no extra modules |

The panel is the serial endpoint; **all decoding happens on the PC**.

## Requirements

| | |
|---|---|
| PC | Windows 10/11 (uses WinRT/SMTC), Python **3.12**, [uv](https://docs.astral.sh/uv/) |
| Board | Heltec WiFi Kit 32 v2 running MicroPython 1.29, flashed once |
| Tools | `mpremote` (`uv tool install mpremote`) for uploading the firmware |

`uv` fetches Python 3.12 and the dependencies on first run — nothing to install
by hand. The board needs no libraries beyond the three files in `esp32/`.

## Run

```
uv run --python 3.12 --with winsdk --with pillow --with pyserial python agent/music_agent.py
```

Leave it running — it holds the serial port and feeds the panel. If it exits the
panel shows `STALE` within 5 s instead of freezing silently.

| Flag | Effect |
|---|---|
| `--demo` | synthetic track + procedural cover; test the panel with nothing playing |
| `--dump panel.png` | capture the panel framebuffer at the end |
| `--dump-every 10` | rewrite that PNG every 10 s while running |
| `--seconds 30` | stop after 30 s |
| `--port` | serial port; default auto-detects the CP210x by USB ID |

Python is pinned to **3.12** because `winsdk` has no wheels for 3.14.

## How it works

```
SMTC (Windows) ──winsdk──► agent ──Pillow dither──► serial 115200 ──► ESP32 ──► OLED
```

- The agent polls the media session every 2 s and pushes state every 250 ms:
  `{"t","a","pos","dur","play","n"}`.
- Cover art is dithered (Floyd–Steinberg) to a **512-byte** 1-bit bitmap, sent as
  hex, and only when the track changes.
- The ESP decodes nothing: it blits those bytes straight into the SSD1306
  framebuffer and draws text from an embedded 5×7 font.

Button commands travel the other way: the panel sends `{"cmd":"toggle"|"next"|"prev"}`
and the agent calls the matching SMTC method — `try_toggle_play_pause_async`,
`try_skip_next_async`, `try_skip_previous_async`.

## Layout

The left 64×64 is art. The right column is 64 px wide, i.e. **10 characters** at
a 6 px advance with the 5×7 font (`font5x7.py`, 475 bytes for ASCII 32–126, from
Adafruit-GFX glcdfont, BSD). Title wraps to 3 lines, artist to 2, and words
longer than the column are hard-split rather than silently dropped.

The built-in 8×8 font only fits 8 characters there and 8 rows — which is why the
panel carries its own font.

## Firmware

```
mpremote connect COM7 fs cp esp32/ssd1306.py :ssd1306.py
mpremote connect COM7 fs cp esp32/font5x7.py :font5x7.py
mpremote connect COM7 fs cp esp32/main.py    :main.py
mpremote connect COM7 reset
```

`main.py` runs at boot and blocks on `sys.stdin.readline()`, so the REPL stays
attached — `mpremote connect COM7 repl` and Ctrl-C still work.

## Live clock and watchdog

Windows reports playback position in coarse chunks (~4 s), so the board keeps its
own clock: it anchors on each **genuinely new** position sample and advances
`ticks_ms` in between, redrawn from a 1 Hz soft timer.

The same timer is the watchdog: no packet for 5 s frames the panel in a border,
swaps the progress area for `STALE`, and freezes the clock.

`{"dump":1}` answers with `POS <seconds>` and `BUF <framebuffer hex>` — useful
for driving the panel from a test harness.

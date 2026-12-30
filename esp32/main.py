"""Now-playing panel - Heltec WiFi Kit 32 v2 (ESP32 + SSD1306 128x64).

Receives JSON lines from agent/music_agent.py over UART0 (the CP210x / USB
port) and draws: a 64x64 dithered cover on the left, title/artist/progress on
the right. The agent polls every 250 ms, which also gives the loop a chance to
sample the GPIO0 button.

    {"t":"Title","a":"Artist","pos":42,"dur":218,"play":1,"n":1}
    {"n":0}                       nothing playing
    {"art":"<1024 hex chars>"}    64x64 1-bit, row-major, MSB first

Button (GPIO0) sends back to the agent:  {"cmd":"toggle"|"next"|"prev"}
"""

import sys
import time
import ujson
from machine import Pin, I2C, Timer

from ssd1306 import SSD1306_I2C
from font5x7 import FONT

OLED_RST, OLED_SCL, OLED_SDA = 16, 15, 4
W, H = 128, 64
ART = 64
TX = ART + 2
CW = 6                      # character advance
COLS = (W - TX) // CW       # 10 characters per text line

rst = Pin(OLED_RST, Pin.OUT)
rst.value(0)
time.sleep_ms(30)
rst.value(1)
time.sleep_ms(30)
i2c = I2C(0, scl=Pin(OLED_SCL), sda=Pin(OLED_SDA), freq=400000)
oled = SSD1306_I2C(W, H, i2c)

btn = Pin(0, Pin.IN, Pin.PULL_UP)

state = {"t": "", "a": "", "pos": 0, "dur": 0, "play": 0, "n": 0}
t_last = None          # anchor: ticks_ms of the last real position sample
t_rx = None            # ticks_ms of the last packet of any kind (watchdog)
last_raw = None        # last position value received (change detection)
stale = False          # agent has gone quiet
busy = False           # guards draw() against the timer interrupting itself
STALE_MS = 5000
art = bytearray(512)
have_art = False
dirty = True


def char(cx, cy, ch):
    i = (ord(ch) - 32) * 5
    if i < 0 or i + 5 > len(FONT):
        i = 0
    buf = oled.buffer
    for col in range(5):
        byte = FONT[i + col]
        x = cx + col
        if x >= W:
            break
        for row in range(7):
            if byte >> row & 1:
                y = cy + row
                if y < H:
                    buf[(y >> 3) * W + x] |= 1 << (y & 7)


def text(x, y, s):
    for k in range(len(s)):
        char(x + k * CW, y, s[k])


def wrap(s, width=COLS, maxlines=3):
    # hard-split words longer than the column so nothing is silently dropped
    words = []
    for w in s.split():
        while len(w) > width:
            words.append(w[:width])
            w = w[width:]
        if w:
            words.append(w)
    lines = []
    cur = ""
    for w in words:
        cand = (cur + " " + w).strip()
        if len(cand) <= width:
            cur = cand
        else:
            if cur:
                lines.append(cur)
                if len(lines) >= maxlines:
                    return lines
            cur = w
    if cur and len(lines) < maxlines:
        lines.append(cur)
    return lines


def blit_art():
    if not have_art:
        return
    buf = oled.buffer
    for y in range(ART):
        page = (y >> 3) * W
        mask = 1 << (y & 7)
        row = y * 8
        for xb in range(8):
            byte = art[row + xb]
            if not byte:
                continue
            for i in range(8):
                if byte & (0x80 >> i):
                    buf[page + xb * 8 + i] |= mask


def hms(sec):
    sec = int(sec)
    return "%d:%02d" % (sec // 60, sec % 60)


def cur_pos():
    """Extrapolate between SMTC updates, which only arrive every few seconds."""
    if state["play"] and t_last is not None and not stale:
        return state["pos"] + time.ticks_diff(time.ticks_ms(), t_last) // 1000
    return state["pos"]


def draw():
    oled.fill(0)
    if not state["n"]:
        text(TX, 4, "no media")
        text(TX, 16, "playing")
        oled.show()
        return

    blit_art()
    y = 1
    for line in wrap(state["t"], maxlines=3):
        text(TX, y, line)
        y += 8
    y += 2
    mark = ">" if state["play"] else "="
    alines = wrap(state["a"], maxlines=2)
    for k, line in enumerate(alines):
        text(TX, y, (mark if k == 0 else " ") + line[: COLS - 1])
        y += 8

    # progress bar + elapsed time
    bw = W - TX - 1
    by = H - 12
    oled.rect(TX, by, bw, 3, 1)
    pos = cur_pos()
    frac = 0.0
    if state["dur"] > 0:
        frac = max(0.0, min(1.0, pos / state["dur"]))
    fill = int((bw - 2) * frac)
    if fill > 0:
        oled.fill_rect(TX + 1, by + 1, fill, 1, 1)
    text(TX, H - 8, hms(pos))
    if stale:
        oled.rect(0, 0, W, H, 1)                 # frame the whole panel
        oled.fill_rect(TX, H - 12, W - TX - 1, 12, 0)
        text(TX, H - 10, "STALE")
    oled.show()


def dump_buffer():
    import binascii
    print("POS %d" % cur_pos())
    print("BUF " + binascii.hexlify(oled.buffer).decode())


def apply(line):
    global dirty, have_art, t_last, t_rx, stale, last_raw
    d = ujson.loads(line)
    if d.get("dump"):
        dump_buffer()
        return
    if "art" in d:
        raw = bytes.fromhex(d["art"])
        if len(raw) == 512:
            art[:] = raw
            have_art = True
            dirty = True
        return
    if "cmd" in d:
        return
    if "n" not in d:
        return

    stale = False
    t_rx = time.ticks_ms()          # watchdog: any packet counts as alive
    track_changed = (d.get("t") != state["t"] or d.get("a") != state["a"]
                     or d.get("play") != state["play"] or d["n"] != state["n"])
    if track_changed:
        last_raw = None

    # Anchor on a genuinely new sample only. The agent resends the same position
    # 4x/s; treating those repeats as new information freezes or double-counts the
    # clock. A seek also changes the value, so it re-anchors the same way.
    if "pos" in d and d["n"]:
        newp = d["pos"]
        if t_last is None or track_changed or newp != last_raw:
            state["pos"] = newp
            last_raw = newp
            t_last = time.ticks_ms()
            dirty = True

    for k in ("t", "a", "dur", "play", "n"):
        if k in d and state[k] != d[k]:
            state[k] = d[k]
            dirty = True


# --- button: tap = play/pause, double = next, hold = previous -------------
pressed = 0
last_press_tick = -99
sent = None
tick = 0


def handle_button():
    global pressed, last_press_tick, sent
    down = btn.value() == 0
    if down:
        pressed += 1
        return
    if pressed:
        held = pressed
        pressed = 0
        if held >= 6:                       # ~1.5 s at 250 ms
            print('{"cmd":"prev"}')
            sent = "prev"
            last_press_tick = -99
        elif tick - last_press_tick <= 2:   # second tap within ~500 ms
            print('{"cmd":"next"}')
            sent = "next"
            last_press_tick = -99
        else:
            last_press_tick = tick
    elif last_press_tick >= 0 and tick - last_press_tick == 2:
        print('{"cmd":"toggle"}')           # single tap confirmed
        sent = "toggle"
        last_press_tick = -99


def redraw():
    """draw() with a re-entrancy guard: the timer can fire mid-frame."""
    global busy
    if busy:
        return
    busy = True
    try:
        draw()
    finally:
        busy = False


def on_tick(_t):
    """1 Hz: keeps the clock live and notices when the agent stops sending."""
    global stale
    quiet = t_rx is not None and time.ticks_diff(time.ticks_ms(), t_rx) > STALE_MS
    if quiet and not stale:
        stale = True
        redraw()
    elif not quiet:
        redraw()


print("boot: now-playing panel ready, i2c scan:", i2c.scan())
redraw()
ticker = Timer(0)
ticker.init(period=1000, mode=Timer.PERIODIC, callback=on_tick)

while True:
    line = sys.stdin.readline()
    tick += 1
    if line:
        if isinstance(line, bytes):
            line = line.decode()
        line = line.strip()
        if line:
            try:
                apply(line)
            except Exception as e:
                print('{"err":"%s"}' % type(e).__name__)
    handle_button()
    if dirty:
        redraw()
        dirty = False

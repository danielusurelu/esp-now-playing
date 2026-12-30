"""Now-playing agent: Windows media sessions -> 128x64 panel over serial.

Reads whatever Windows reports via SMTC (Spotify, YouTube, VLC, browsers -
anything with a media session), dithers the cover to a 64x64 1-bit bitmap, and
pushes both to the ESP32. Also executes the button commands the panel sends back.

    uv run --python 3.12 --with winsdk --with pillow --with pyserial python music_agent.py
    uv run --python 3.12 --with winsdk --with pillow --with pyserial python music_agent.py --demo
"""

import argparse
import asyncio
import hashlib
import io
import os
import sys
import time

import serial
import serial.tools.list_ports
from PIL import Image, ImageDraw

ART = 64
TICK = 0.25
REFRESH_TICKS = 8          # refresh SMTC every 2 s


def write_png(path, buf, scale=4):
    """Render a 128x64 MONO_VLSB framebuffer dump to a PNG."""
    import struct
    import zlib
    W, H = 128, 64
    px = bytearray(W * H)
    for page in range(H // 8):
        for x in range(W):
            byte = buf[page * W + x]
            for bit in range(8):
                px[(page * 8 + bit) * W + x] = 255 if byte & (1 << bit) else 0
    w, h = W * scale, H * scale
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            raw.append(px[(y // scale) * W + (x // scale)])

    def chunk(tag, data):
        c = tag + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")
    open(path, "wb").write(png)
    return path


def find_port(preferred=None):
    ports = list(serial.tools.list_ports.comports())
    if preferred and preferred.upper() != "AUTO":
        return preferred
    for p in ports:
        if (p.vid, p.pid) in ((0x10C4, 0xEA60), (0x1A86, 0x7523), (0x303A, 0x1001)):
            return p.device
    for p in ports:
        desc = (p.description or "").lower()
        if "cp210" in desc or "ch340" in desc:
            return p.device
    return None


def to_1bit(img):
    """Grayscale -> 64x64 1-bit, row-major, MSB first: exactly what the panel blits."""
    return (img.convert("L")
            .resize((ART, ART), Image.LANCZOS)
            .convert("1", dither=Image.FLOYDSTEINBERG)
            .tobytes())


async def thumb_bytes(props):
    try:
        ref = props.thumbnail
        if not ref:
            return None
        stream = await ref.open_read_async()
        size = stream.size
        if not size:
            return None
        from winsdk.windows.storage.streams import DataReader
        reader = DataReader(stream)
        await reader.load_async(size)
        # winsdk's read_bytes() is an out-parameter call: it fills the buffer in place
        out = bytearray(size)
        reader.read_bytes(out)
        reader.close()
        return bytes(out)
    except Exception:
        return None


class Panel:
    def __init__(self, port):
        self.ser = serial.Serial(port, 115200, timeout=0)
        self.ser.dtr = False
        self.ser.rts = False
        time.sleep(2.5)          # opening the port resets the board
        self.ser.reset_input_buffer()
        self.last_art = None
        self.buf = b""

    def send(self, obj):
        import json
        self.ser.write((json.dumps(obj, separators=(",", ":")) + "\n").encode())

    def send_art(self, raw):
        h = hashlib.sha256(raw).hexdigest()
        if h == self.last_art:
            return
        self.last_art = h
        self.send({"art": raw.hex()})

    def dump(self, path, timeout=4.0):
        self.send({"dump": 1})
        end = time.time() + timeout
        self.buf = b""
        while time.time() < end:
            try:
                n = self.ser.in_waiting
                if n:
                    self.buf += self.ser.read(n)
            except Exception:
                break
            while b"\n" in self.buf:
                line, self.buf = self.buf.split(b"\n", 1)
                text = line.decode(errors="replace").strip()
                if text.startswith("BUF "):
                    return write_png(path, bytes.fromhex(text[4:]))
            time.sleep(0.05)
        return None

    def poll_commands(self):
        try:
            n = self.ser.in_waiting
            if n:
                self.buf += self.ser.read(n)
        except Exception:
            return []
        out, self.buf = [], self.buf
        while b"\n" in self.buf:
            line, self.buf = self.buf.split(b"\n", 1)
            out.append(line.decode(errors="replace").strip())
        return out


def demo_image():
    """Procedural cover so the whole pipeline can be tested with no media playing."""
    im = Image.new("L", (300, 300), 0)
    d = ImageDraw.Draw(im)
    for r in range(150, 4, -4):
        d.ellipse([150 - r, 150 - r, 150 + r, 150 + r], outline=int(255 * (1 - r / 150)))
    d.ellipse([40, 40, 260, 260], outline=255, width=6)
    d.rectangle([110, 130, 190, 170], fill=200)
    d.rectangle([60, 210, 240, 226], fill=120)
    return im


async def run(args):
    last_dump = [time.time()]
    port = find_port(args.port)
    if not port:
        raise SystemExit("no serial port found - pass --port COMx")
    panel = Panel(port)
    print("panel on", port, flush=True)

    if args.demo:
        img = demo_image()
        panel.send_art(to_1bit(img))
        t0 = time.time()
        tick = 0
        while True:
            pos = int(time.time() - t0) % 218
            panel.send({"t": "Demo Track (procedural)", "a": "Test Artist",
                        "pos": pos, "dur": 218, "play": 1, "n": 1})
            for c in panel.poll_commands():
                print("  <-", c, flush=True)
            tick += 1
            if args.seconds and time.time() - t0 > args.seconds:
                break
            await asyncio.sleep(TICK)
        if args.dump:
            print("panel ->", panel.dump(args.dump), flush=True)
        panel.ser.close()
        return

    from winsdk.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as Manager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
    )
    mgr = await Manager.request_async()
    session = None
    tick = 0
    t0 = time.time()
    last_state = {"n": 0}

    while True:
        if tick % REFRESH_TICKS == 0:
            sessions = list(mgr.get_sessions())
            session = sessions[0] if sessions else None
            if session is not None:
                try:
                    props = await session.try_get_media_properties_async()
                    timeline = session.get_timeline_properties()
                    info = session.get_playback_info()
                    playing = 1 if info.playback_status == Status.PLAYING else 0
                    # winrt maps TimeSpan to datetime.timedelta
                    pos = int(timeline.position.total_seconds())
                    dur = int(timeline.end_time.total_seconds())
                    last_state = {"t": props.title or "", "a": props.artist or "",
                                  "pos": pos, "dur": dur, "play": playing, "n": 1}
                    raw = await thumb_bytes(props)
                    if raw:
                        panel.send_art(to_1bit(Image.open(io.BytesIO(raw))))
                except Exception as e:
                    print("  smtc error:", type(e).__name__, e, flush=True)
            else:
                last_state = {"n": 0}

        panel.send(last_state)      # every tick: keeps the bar fresh and the button responsive
        if args.dump_every and time.time() - last_dump[0] >= args.dump_every:
            got = panel.dump(args.dump or "panel.png")
            last_dump[0] = time.time()
            if got:
                print(time.strftime("%H:%M:%S"), "panel ->", got, flush=True)

        for c in panel.poll_commands():
            print("  <-", c, flush=True)
            if session is None:
                continue
            try:
                if '"toggle"' in c:
                    await session.try_toggle_play_pause_async()
                elif '"next"' in c:
                    await session.try_skip_next_async()
                elif '"prev"' in c:
                    await session.try_skip_previous_async()
            except Exception as e:
                print("  command failed:", type(e).__name__, flush=True)

        tick += 1
        if args.seconds and time.time() - t0 > args.seconds:
            break
        await asyncio.sleep(TICK)

    if args.dump:
        print("panel ->", panel.dump(args.dump), flush=True)
    panel.ser.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="auto")
    ap.add_argument("--demo", action="store_true", help="synthetic track, no media needed")
    ap.add_argument("--seconds", type=float, default=0)
    ap.add_argument("--dump", default=None, metavar="PNG", help="capture the panel framebuffer at the end")
    ap.add_argument("--dump-every", type=float, default=0, metavar="SEC",
                    help="rewrite the PNG every N seconds while running")
    asyncio.run(run(ap.parse_args()))


if __name__ == "__main__":
    main()

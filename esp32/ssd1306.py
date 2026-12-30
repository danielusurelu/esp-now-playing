"""Minimal SSD1306 I2C driver for MicroPython (128x64), framebuf-backed.
Written for the Heltec WiFi Kit 32 v2 (SDA=4, SCL=15, RST=16).
"""

import framebuf
import time


class SSD1306_I2C(framebuf.FrameBuffer):
    def __init__(self, width, height, i2c, addr=0x3C):
        self.width = width
        self.height = height
        self.i2c = i2c
        self.addr = addr
        self.buffer = bytearray((height // 8) * width)
        super().__init__(self.buffer, width, height, framebuf.MONO_VLSB)
        self.init_display()

    def write_cmd(self, cmd):
        self.i2c.writeto(self.addr, bytes([0x00, cmd]))

    def init_display(self):
        for cmd in (
            0xAE,          # display off
            0xD5, 0x80,    # clock div
            0xA8, self.height - 1,
            0xD3, 0x00,    # offset
            0x40,          # start line 0
            0x8D, 0x14,    # charge pump on
            0x20, 0x00,    # horizontal addressing
            0xA1,          # segment remap
            0xC8,          # COM scan dec
            0xDA, 0x12,    # COM pins
            0x81, 0xCF,    # contrast
            0xD9, 0xF1,    # precharge
            0xDB, 0x40,    # vcomh
            0xA4,          # resume from RAM
            0xA6,          # normal (not inverted)
            0xAF,          # display on
        ):
            self.write_cmd(cmd)
        time.sleep_ms(50)
        self.fill(0)
        self.show()

    def poweroff(self):
        self.write_cmd(0xAE)

    def contrast(self, value):
        self.write_cmd(0x81)
        self.write_cmd(value)

    def invert(self, on):
        self.write_cmd(0xA7 if on else 0xA6)

    def show(self):
        self.write_cmd(0x21)
        self.write_cmd(0x00)
        self.write_cmd(self.width - 1)
        self.write_cmd(0x22)
        self.write_cmd(0x00)
        self.write_cmd(self.height // 8 - 1)
        buf = self.buffer
        for i in range(0, len(buf), 256):
            self.i2c.writeto(self.addr, b"\x40" + buf[i:i + 256])

# Third-party notices

This project is MIT licensed (see `LICENSE`). It ships one piece of third-party
data with a different licence, which requires this notice be retained.

## 5×7 bitmap font — `esp32/font5x7.py`

The glyph table is a subset of the "classic" fixed-space bitmap font from
[Adafruit-GFX-Library](https://github.com/adafruit/Adafruit-GFX-Library)
(`src/glcdfont.c`), reduced to ASCII 32–126 (95 glyphs × 5 bytes = 475 bytes).
It is data, re-encoded as a Python `bytes` literal; the glyph shapes are
unchanged.

```
BSD 2-Clause License

Copyright (c) 2012 Adafruit Industries.  All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

- Redistributions of source code must retain the above copyright notice,
  this list of conditions and the following disclaimer.
- Redistributions in binary form must reproduce the above copyright notice,
  this list of conditions and the following disclaimer in the documentation
  and/or other materials provided with the distribution.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
POSSIBILITY OF SUCH DAMAGE.
```

## Runtime dependencies (not vendored)

- [Pillow](https://python-pillow.org/) — HPND licence
- [pyserial](https://github.com/pyserial/pyserial) — BSD-3-Clause
- [winsdk](https://github.com/pywinrt/pywinrt) — MIT
- [MicroPython](https://micropython.org/) — MIT, running on the board

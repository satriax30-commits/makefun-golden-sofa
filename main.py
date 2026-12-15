"""Deny Everything: The Golden Retriever Sofa Cushion Contest.

A program that draws ONE editorial cartoon and writes it to
/output/entry.png (or argv[1] / $OUTPUT_PATH when given).

The picture: a golden retriever sits proudly in the middle of an
exploded sofa cushion, white fluff everywhere, wearing the unshakeable
calm of a dog who is certain nothing happened. A speech bubble over
the dog says the denial out loud: "I DID NOT DO THIS."

Pure Python standard library only (no PIL, no network, no fonts on
disk): a tiny software rasteriser (discs, ellipses, scanline polygons,
thick lines, rounded rects, a hand-built 5x7 bitmap font) draws into
an RGB buffer, and a small PNG encoder (zlib + struct + crc32) writes
the file. Every coordinate is a fixed constant, so there is no
wall-clock time and no randomness anywhere: two runs produce
byte-identical output.

Scene, back to front: warm wall + framed picture, wood floor, rug,
teal sofa with one intact cushion and one exploded cushion (jagged
burst seam, fluff erupting), the golden dog sitting in the wreckage
with a smug-calm face and a tuft of fluff on its head, drifting fluff
in the air and piled on the floor, and the speech bubble.
"""

import os
import struct
import sys
import zlib

W = H = 960

# --- palette (limited, punchy, editorial) ---------------------------------
WALL = (245, 223, 176)
FLOOR = (192, 130, 69)
FLOOR_LINE = (168, 106, 52)
RUG = (126, 155, 138)
RUG_IN = (108, 138, 122)
SOFA = (46, 107, 122)
SOFA_DARK = (28, 70, 83)
SOFA_LIGHT = (53, 128, 143)
CUSHION = (240, 223, 184)
CUSHION_LINE = (190, 168, 128)
SEAM = (122, 90, 48)
GOLD = (227, 169, 62)
GOLD_DARK = (201, 138, 46)
GOLD_LIGHT = (246, 214, 138)
NOSE = (58, 42, 30)
INK = (34, 51, 63)
FLUFF = (255, 255, 255)
FLUFF_EDGE = (201, 191, 169)
WHITE = (255, 255, 255)
BLUSH = (235, 170, 140)
FRAME = (122, 90, 48)
SKY = (168, 200, 216)

SEED = 20261215  # fixed by the brief; no PRNG is used (all coords fixed)

# --- canvas -----------------------------------------------------------------
buf = bytearray(W * H * 3)


def _clip(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def hspan(y, x0, x1, c):
    """Fill one horizontal run of pixels (clipped)."""
    if y < 0 or y >= H:
        return
    x0 = _clip(x0, 0, W - 1)
    x1 = _clip(x1, 0, W - 1)
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    buf[i:(y * W + x1 + 1) * 3] = bytes(c) * (x1 - x0 + 1)


def rect(x, y, w, h, c):
    for yy in range(y, y + h):
        hspan(yy, x, x + w - 1, c)


def disc(cx, cy, r, c):
    r2 = r * r
    for dy in range(-r, r + 1):
        dx = int((r2 - dy * dy) ** 0.5)
        hspan(cy + dy, cx - dx, cx + dx, c)


def disc_o(cx, cy, r, c, oc, ow=4):
    disc(cx, cy, r + ow, oc)
    disc(cx, cy, r, c)


def ellipse(cx, cy, rx, ry, c):
    for dy in range(-ry, ry + 1):
        dx = int(rx * (1.0 - (dy * dy) / float(ry * ry)) ** 0.5)
        hspan(cy + dy, cx - dx, cx + dx, c)


def ellipse_o(cx, cy, rx, ry, c, oc, ow=4):
    ellipse(cx, cy, rx + ow, ry + ow, oc)
    ellipse(cx, cy, rx, ry, c)


def poly(pts, c):
    """Scanline fill of a polygon (half-open edge rule)."""
    ys = [p[1] for p in pts]
    ymin = max(0, min(ys))
    ymax = min(H - 1, max(ys))
    n = len(pts)
    for y in range(ymin, ymax + 1):
        xs = []
        for i in range(n):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % n]
            if (y0 <= y < y1) or (y1 <= y < y0):
                t = (y - y0) / float(y1 - y0)
                xs.append(x0 + t * (x1 - x0))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            hspan(y, int(round(xs[i])), int(round(xs[i + 1])), c)


def line(x0, y0, x1, y1, w, c):
    steps = int(max(abs(x1 - x0), abs(y1 - y0)) * 2) + 1
    r = max(1, w // 2)
    for i in range(steps + 1):
        t = i / float(steps)
        disc(int(round(x0 + t * (x1 - x0))),
             int(round(y0 + t * (y1 - y0))), r, c)


def rrect(x, y, w, h, r, c):
    rect(x + r, y, w - 2 * r, h, c)
    rect(x, y + r, w, h - 2 * r, c)
    disc(x + r, y + r, r, c)
    disc(x + w - r, y + r, r, c)
    disc(x + r, y + h - r, r, c)
    disc(x + w - r, y + h - r, r, c)


def puff(cx, cy, r):
    """One ball of cushion fluff: white disc with a soft grey rim."""
    disc(cx, cy, r + 3, FLUFF_EDGE)
    disc(cx, cy, r, FLUFF)


def puff_cluster(cx, cy, spots):
    for dx, dy, r in spots:
        puff(cx + dx, cy + dy, r)


# --- 5x7 bitmap font (only the glyphs the bubble needs) --------------------
FONT = {
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "N": ("11001", "11001", "10101", "10011", "10011", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    ".": ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
}


def draw_text(s, x, y, scale, c):
    cx = x
    for ch in s:
        g = FONT[ch]
        for row in range(7):
            bits = g[row]
            for col in range(5):
                if bits[col] == "1":
                    rect(cx + col * scale, y + row * scale, scale, scale, c)
        cx += 6 * scale


# --- the picture ------------------------------------------------------------
def draw():
    # wall
    rect(0, 0, W, 720, WALL)
    # framed picture on the wall (a tiny landscape: sky, sun, hill)
    rect(60, 80, 190, 120, FRAME)
    rect(70, 90, 170, 100, SKY)
    disc(200, 120, 16, (250, 214, 120))
    poly([(70, 190), (110, 152), (155, 190)], (110, 150, 100))
    poly([(140, 190), (190, 158), (240, 190)], (110, 150, 100))
    # floor
    rect(0, 720, W, 240, FLOOR)
    for yy in (782, 852, 922):
        hspan(yy, 0, W - 1, FLOOR_LINE)
        hspan(yy + 1, 0, W - 1, FLOOR_LINE)
    for xx in (180, 480, 780):
        for yy in range(722, 960, 2):
            pass  # (plank seams kept horizontal only, for a calm floor)
    # rug
    ellipse_o(480, 835, 360, 95, RUG, RUG_IN, 5)
    ellipse(480, 835, 300, 72, RUG_IN)

    # --- sofa ---
    rrect(86, 396, 788, 252, 26, SOFA_DARK)          # outline
    rrect(92, 402, 776, 240, 22, SOFA)              # back
    rrect(118, 420, 352, 180, 18, SOFA_LIGHT)       # left back cushion
    rrect(490, 420, 352, 180, 18, SOFA_LIGHT)       # right back cushion
    rrect(86, 480, 96, 220, 20, SOFA_DARK)          # left arm
    rrect(778, 480, 96, 220, 20, SOFA_DARK)         # right arm
    rect(182, 620, 596, 82, SOFA)                   # seat base
    # intact left seat cushion
    rrect(196, 596, 268, 88, 16, CUSHION_LINE)
    rrect(202, 602, 256, 76, 12, CUSHION)
    disc(300, 640, 7, CUSHION_LINE)
    disc(380, 640, 7, CUSHION_LINE)

    # --- exploded right cushion: torn shell + burst seam ---
    shell = [(490, 684), (490, 622), (528, 600), (560, 626), (600, 596),
             (640, 624), (680, 600), (720, 628), (760, 602), (800, 626),
             (842, 610), (842, 684)]
    poly(shell, CUSHION)
    seam = [(490, 622), (528, 600), (560, 626), (600, 596), (640, 624),
            (680, 600), (720, 628), (760, 602), (800, 626), (842, 610)]
    for a, b in zip(seam, seam[1:]):
        line(a[0], a[1], b[0], b[1], 5, SEAM)
    # burst lines radiating from the tear
    line(600, 600, 585, 545, 4, SEAM)
    line(680, 604, 700, 550, 4, SEAM)
    line(760, 606, 795, 560, 4, SEAM)

    # --- fluff erupting AROUND the dog: it sits inside the crater ---
    puff_cluster(600, 500, [(-90, -10, 34), (-40, -40, 40), (20, -55, 38),
                            (70, -30, 34), (110, 0, 30), (-120, 20, 26),
                            (130, 30, 24)])
    puff_cluster(800, 610, [(-10, -10, 30), (30, -40, 24), (20, 30, 22)])
    # drifting fluff in the air
    for cx, cy, r in [(250, 300, 20), (350, 215, 15), (850, 262, 22),
                      (880, 380, 16), (170, 470, 15), (430, 170, 13),
                      (120, 640, 18), (880, 760, 20)]:
        puff(cx, cy, r)

    # --- the golden retriever, sitting proudly in the wreckage ---
    # (no visible tail: front view, the tail is hidden behind the body
    #  sitting in the cushion — a drawn tail kept reading as a third leg)
    # body (sitting ON the exploded seat cushion, paws forward on the rug)
    ellipse_o(560, 560, 150, 140, GOLD, GOLD_DARK, 5)
    # chest patch
    ellipse(560, 590, 95, 105, GOLD_LIGHT)
    # front legs + paws
    rrect(501, 636, 36, 122, 14, GOLD_DARK)
    rrect(505, 640, 28, 116, 11, GOLD)
    rrect(583, 636, 36, 122, 14, GOLD_DARK)
    rrect(587, 640, 28, 116, 11, GOLD)
    ellipse(522, 762, 30, 16, GOLD_LIGHT)
    ellipse(604, 762, 30, 16, GOLD_LIGHT)
    line(516, 754, 516, 770, 3, INK)
    line(530, 754, 530, 770, 3, INK)
    line(598, 754, 598, 770, 3, INK)
    line(612, 754, 612, 770, 3, INK)
    # ears (behind the head)
    ellipse(465, 320, 34, 70, GOLD_DARK)
    ellipse(655, 320, 34, 70, GOLD_DARK)
    ellipse(472, 338, 17, 44, GOLD)
    ellipse(648, 338, 17, 44, GOLD)
    # head
    disc_o(560, 340, 100, GOLD, GOLD_DARK, 5)
    # cowlick tuft on top of the head
    disc(545, 248, 14, GOLD_DARK)
    disc(570, 242, 16, GOLD_DARK)
    disc(592, 252, 12, GOLD_DARK)
    disc(545, 248, 11, GOLD)
    disc(570, 242, 13, GOLD)
    disc(592, 252, 9, GOLD)
    # muzzle, nose, mouth (a small, unbothered smile)
    ellipse(560, 385, 58, 42, GOLD_LIGHT)
    ellipse(560, 360, 24, 16, NOSE)
    disc(552, 355, 4, WHITE)
    line(532, 408, 560, 418, 4, INK)
    line(560, 418, 588, 408, 4, INK)
    # calm, half-lidded eyes + raised innocent eyebrows
    ellipse(522, 328, 13, 8, INK)
    ellipse(598, 328, 13, 8, INK)
    disc(526, 325, 3, WHITE)
    disc(602, 325, 3, WHITE)
    line(505, 300, 540, 292, 5, GOLD_DARK)
    line(580, 292, 615, 300, 5, GOLD_DARK)
    # blush of pure innocence
    ellipse(480, 375, 16, 9, BLUSH)
    ellipse(640, 375, 16, 9, BLUSH)
    # a tuft of fluff balanced on the dog's head: the evidence
    puff(608, 252, 10)
    puff(624, 260, 8)
    puff(596, 262, 7)

    # --- fluff piled on the floor ---
    puff_cluster(300, 858, [(-30, 0, 24), (0, -12, 28), (32, 2, 22),
                            (-8, 8, 18)])
    puff_cluster(700, 872, [(0, 0, 26), (34, -6, 20), (-32, 4, 18)])
    puff_cluster(480, 888, [(-20, 0, 20), (14, -8, 22), (40, 4, 16)])
    puff(150, 890, 14)
    puff(880, 900, 16)
    # fluff spilling at the dog's paws: it is sitting IN the wreckage
    puff(468, 692, 14)
    puff(662, 700, 14)
    # a popped cushion button on the rug: the incriminating evidence
    disc(620, 905, 10, CUSHION_LINE)
    disc(620, 905, 8, CUSHION)
    disc(617, 903, 2, SEAM)
    disc(623, 907, 2, SEAM)
    # a wisp of fluff stuck to the dog's paw
    puff(546, 752, 7)

    # --- speech bubble: the denial, in the dog's own words ---
    poly([(620, 216), (575, 268), (690, 216)], INK)
    poly([(630, 208), (585, 252), (680, 208)], WHITE)
    rrect(470, 56, 470, 160, 28, INK)
    rrect(476, 62, 458, 148, 24, WHITE)
    draw_text("I DID NOT", 500, 80, 7, INK)
    draw_text("DO THIS.", 541, 140, 7, INK)


# --- PNG encoder (stdlib only) ------------------------------------------------
def png_bytes():
    raw = bytearray()
    for y in range(H):
        raw.append(0)  # filter: none
        raw += buf[y * W * 3:(y + 1) * W * 3]

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return out

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    out = None
    if len(sys.argv) > 1:
        out = sys.argv[1]
    else:
        out = os.environ.get("OUTPUT_PATH", "/output/entry.png")
    draw()
    data = png_bytes()
    d = os.path.dirname(out)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(out, "wb") as f:
        f.write(data)
    import hashlib
    print("wrote %s %d bytes sha256=%s" % (
        out, len(data), hashlib.sha256(data).hexdigest()))


if __name__ == "__main__":
    main()

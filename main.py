#!/usr/bin/env python3
"""Santa's Reindeer Caught Napping on the Job — entry program.

Draws one original wordless square picture: Santa's reindeer fast asleep
in the snow on Christmas Eve, harness half on (one strap buckled, the
other dangling loose), while the loaded sleigh waits behind him. Drawn
with a small signed-distance rasteriser in pure Python (standard library
only, no dependencies); writes /output/entry.png (or
$MAKEFUN_OUTPUT_DIR/entry.png). Deterministic: two runs are byte-identical.
"""
import math, os, struct, zlib

W = H = 1024
SCENE = "a"

# ---------- tiny PNG writer ----------
def png_write(path, w, h, rgb):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    blob = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(blob)

# ---------- canvas with smooth shapes ----------
class Canvas:
    def __init__(self, w, h, top, bottom):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)
        for y in range(h):
            t = y / (h - 1)
            r = int(top[0] + (bottom[0] - top[0]) * t)
            g = int(top[1] + (bottom[1] - top[1]) * t)
            b = int(top[2] + (bottom[2] - top[2]) * t)
            row = y * w * 3
            for x in range(w):
                i = row + x * 3
                self.px[i], self.px[i + 1], self.px[i + 2] = r, g, b

    def blend(self, x, y, color, a):
        if 0 <= x < self.w and 0 <= y < self.h and a > 0.0:
            i = (y * self.w + x) * 3
            ia = 1.0 - a
            self.px[i] = int(self.px[i] * ia + color[0] * a)
            self.px[i + 1] = int(self.px[i + 1] * ia + color[1] * a)
            self.px[i + 2] = int(self.px[i + 2] * ia + color[2] * a)

    def _fill(self, bbox, dist, color):
        x0, y0, x1, y1 = bbox
        for y in range(max(0, y0), min(self.h, y1)):
            for x in range(max(0, x0), min(self.w, x1)):
                d = dist(x, y)
                a = 0.5 - d
                if a > 0.0:
                    self.blend(x, y, color, min(1.0, a))

    def circle(self, cx, cy, r, color):
        self._fill((int(cx - r - 2), int(cy - r - 2), int(cx + r + 3), int(cy + r + 3)),
                   lambda x, y: math.hypot(x - cx, y - cy) - r, color)

    def ellipse(self, cx, cy, rx, ry, color):
        m = max(rx, ry)
        self._fill((int(cx - rx - 2), int(cy - ry - 2), int(cx + rx + 3), int(cy + ry + 3)),
                   lambda x, y: (math.hypot((x - cx) / rx, (y - cy) / ry) - 1.0) * m, color)

    def triangle(self, p1, p2, p3, color):
        def sd(x, y):
            def seg(px, py, ax, ay, bx, by):
                vx, vy = px - ax, py - ay
                wx, wy = bx - ax, by - ay
                t = max(0.0, min(1.0, (vx * wx + vy * wy) / (wx * wx + wy * wy)))
                return math.hypot(vx - wx * t, vy - wy * t)
            d = min(seg(x, y, *p1, *p2), seg(x, y, *p2, *p3), seg(x, y, *p3, *p1))
            s = ((p2[0] - p1[0]) * (y - p1[1]) - (p2[1] - p1[1]) * (x - p1[0]))
            s2 = ((p3[0] - p2[0]) * (y - p2[1]) - (p3[1] - p2[1]) * (x - p2[0]))
            s3 = ((p1[0] - p3[0]) * (y - p3[1]) - (p1[1] - p3[1]) * (x - p3[0]))
            inside = (s >= 0 and s2 >= 0 and s3 >= 0) or (s <= 0 and s2 <= 0 and s3 <= 0)
            return -d if inside else d
        xs = [p1[0], p2[0], p3[0]]; ys = [p1[1], p2[1], p3[1]]
        self._fill((int(min(xs) - 2), int(min(ys) - 2), int(max(xs) + 3), int(max(ys) + 3)), sd, color)

    def rrect(self, x0, y0, x1, y1, r, color):
        def sd(x, y):
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            hx, hy = (x1 - x0) / 2, (y1 - y0) / 2
            qx, qy = abs(x - cx) - (hx - r), abs(y - cy) - (hy - r)
            return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r
        self._fill((x0 - 2, y0 - 2, x1 + 3, y1 + 3), sd, color)

    def line(self, x1, y1, x2, y2, wdt, color):
        def sd(x, y):
            vx, vy = x - x1, y - y1
            wx, wy = x2 - x1, y2 - y1
            t = max(0.0, min(1.0, (vx * wx + vy * wy) / (wx * wx + wy * wy)))
            return math.hypot(vx - wx * t, vy - wy * t) - wdt / 2
        self._fill((int(min(x1, x2) - wdt), int(min(y1, y2) - wdt),
                    int(max(x1, x2) + wdt + 1), int(max(y1, y2) + wdt + 1)), sd, color)

    def arc(self, cx, cy, r, a0, a1, wdt, color):
        # thick arc: distance to circle, clipped to angle range (radians, y down)
        def sd(x, y):
            ang = math.atan2(y - cy, x - cx)
            if ang < 0:
                ang += 2 * math.pi
            if not (a0 <= ang <= a1):
                return 999.0
            return abs(math.hypot(x - cx, y - cy) - r) - wdt / 2
        self._fill((int(cx - r - wdt), int(cy - r - wdt), int(cx + r + wdt + 1), int(cy + r + wdt + 1)), sd, color)

# ---------- palette: Christmas Eve night ----------
SKY_T = (22, 34, 78); SKY_B = (74, 96, 154)
MOON = (252, 240, 200); STAR = (255, 250, 224)
SNOW = (238, 244, 252); SNOW_SH = (196, 212, 238); SNOW_D = (164, 186, 222)
PINE = (34, 92, 72); PINE_D = (24, 68, 56)
BROWN = (164, 108, 66); BROWN_D = (128, 80, 46); BROWN_L = (198, 142, 92)
CREAM = (248, 226, 192); MUZZLE = (232, 196, 152)
ANTLER = (214, 182, 140); HOOF = (84, 62, 54)
RED = (206, 44, 52); RED_D = (160, 30, 42); RED_L = (232, 84, 84)
NOSE = (240, 52, 64); NOSE_GLOW = (255, 140, 140)
GOLD = (246, 190, 72); GOLD_D = (204, 146, 40)
GREEN = (52, 140, 92); GREEN_D = (36, 108, 70)
TEAL = (64, 160, 168); PINK = (244, 150, 170)
DARK = (44, 36, 44); WHITE = (255, 252, 246)
LAMP = (255, 214, 120)

def hash01(i, salt):
    v = math.sin(i * 127.1 + salt * 311.7) * 43758.5453
    return v - math.floor(v)

# ---------- set dressing ----------
def background(c, moon_x=856, moon_y=146):
    # stars scattered over the top two thirds
    for i in range(150):
        x = hash01(i, 1) * 1024
        y = hash01(i, 2) * 640
        r = 1.6 + hash01(i, 3) * 2.6
        c.circle(x, y, r, STAR)
    # a few four-point sparkle stars
    for i, (x, y) in enumerate(((150, 120), (420, 84), (640, 210), (250, 300), (950, 330))):
        c.line(x - 16, y, x + 16, y, 5, STAR)
        c.line(x, y - 16, x, y + 16, 5, STAR)
        c.circle(x, y, 5, WHITE)
    # crescent moon with a sleepy face of its own
    c.circle(moon_x, moon_y, 74, MOON)
    c.circle(moon_x + 38, moon_y - 22, 64, (34, 50, 104))
    c.arc(moon_x - 34, moon_y - 6, 17, 0.25, 2.9, 7, (214, 192, 140))
    c.ellipse(moon_x - 40, moon_y + 26, 13, 8, (246, 206, 170))
    # distant snowy hills
    c.ellipse(150, 742, 420, 150, (168, 190, 228))
    c.ellipse(880, 756, 460, 160, (178, 198, 234))
    c.ellipse(512, 792, 620, 170, (206, 222, 244))

def pine(c, x, base, s, dark=False):
    col = PINE_D if dark else PINE
    c.rrect(int(x - 13 * s), int(base - 56 * s), int(x + 13 * s), int(base), int(8 * s), BROWN_D)
    for i, (wdt, y0, y1) in enumerate(((150, 300, 150), (118, 226, 92), (82, 160, 30))):
        c.triangle((x - wdt * s, base - y0 * s + 150 * s), (x + wdt * s, base - y0 * s + 150 * s),
                   (x, base - y1 * s - 120 * s), col)
        # snow resting on each tier
        c.ellipse(x - wdt * 0.42 * s, base - (y0 - 138) * s, wdt * 0.34 * s, 13 * s, SNOW)
        c.ellipse(x + wdt * 0.40 * s, base - (y0 - 142) * s, wdt * 0.30 * s, 12 * s, SNOW)
    c.circle(x, base - 278 * s, 11 * s, GOLD)

def ground(c):
    c.ellipse(512, 1120, 760, 420, SNOW)
    c.ellipse(220, 1010, 360, 90, (246, 250, 255))
    c.ellipse(830, 1036, 340, 84, (246, 250, 255))
    # sparkle glints in the snow
    for i in range(60):
        x = hash01(i, 7) * 1024
        y = 800 + hash01(i, 8) * 210
        c.circle(x, y, 2.4, WHITE)

def snowfall(c, n=90):
    for i in range(n):
        x = hash01(i, 11) * 1024
        y = hash01(i, 12) * 1024
        c.circle(x, y, 2.0 + hash01(i, 13) * 3.4, (250, 252, 255))

def gift(c, x, y, s, box, ribbon):
    # little wrapped present, base centre at (x, y)
    c.rrect(int(x - 44 * s), int(y - 62 * s), int(x + 44 * s), int(y), int(8 * s), box)
    c.rrect(int(x - 50 * s), int(y - 78 * s), int(x + 50 * s), int(y - 58 * s), int(8 * s), box)
    c.line(x, y - 78 * s, x, y, 13 * s, ribbon)
    c.ellipse(x - 17 * s, y - 90 * s, 18 * s, 11 * s, ribbon)
    c.ellipse(x + 17 * s, y - 90 * s, 18 * s, 11 * s, ribbon)

def sleigh(c, x, y, s):
    """Loaded sleigh waiting, runners on the snow at y, body centred near x.
    Front of the sleigh faces left, toward the reindeer."""
    # soft shadow and runner tracks in the snow
    c.ellipse(x, y + 18 * s, 238 * s, 30 * s, SNOW_SH)
    c.line(x - 250 * s, y + 26 * s, x + 250 * s, y + 26 * s, 7 * s, SNOW_D)
    # runners: long gold blades curling up at the front
    for dy in (0, -34):
        c.line(x - 196 * s, y + dy * s, x + 216 * s, y + dy * s, 13 * s, GOLD_D)
        c.arc(x - 196 * s, y - 44 * s + dy * s, 46 * s, 1.65, 3.35, 13 * s, GOLD_D)
        c.circle(x - 238 * s, y - 72 * s + dy * s, 13 * s, GOLD)
    # struts up to the body
    for dx in (-150, -30, 100, 190):
        c.line(x + dx * s, y - 6 * s, x + (dx + 14) * s, y - 104 * s, 15 * s, RED_D)
    # the great toy sack bulging behind the seat
    c.ellipse(x + 118 * s, y - 262 * s, 128 * s, 118 * s, GREEN_D)
    c.ellipse(x + 92 * s, y - 292 * s, 104 * s, 96 * s, GREEN)
    c.ellipse(x + 60 * s, y - 330 * s, 58 * s, 44 * s, (84, 172, 118))
    gift(c, x + 40 * s, y - 318 * s, 0.82 * s, TEAL, GOLD)
    gift(c, x + 162 * s, y - 306 * s, 0.66 * s, PINK, WHITE)
    # candy cane poking out of the sack
    c.line(x + 196 * s, y - 380 * s, x + 196 * s, y - 300 * s, 17 * s, WHITE)
    for i in range(4):
        c.line(x + 186 * s, y - (368 - i * 20) * s, x + 206 * s, y - (356 - i * 20) * s, 10 * s, RED)
    c.arc(x + 168 * s, y - 380 * s, 28 * s, 3.14, 6.28, 17 * s, WHITE)
    c.line(x + 150 * s, y - 398 * s, x + 172 * s, y - 380 * s, 10 * s, RED)
    # sleigh body: deep red hull with a curled front
    c.rrect(int(x - 216 * s), int(y - 226 * s), int(x + 226 * s), int(y - 96 * s), int(52 * s), RED)
    c.ellipse(x - 196 * s, y - 196 * s, 62 * s, 74 * s, RED)
    c.ellipse(x - 226 * s, y - 252 * s, 40 * s, 52 * s, RED_L)
    c.circle(x - 238 * s, y - 296 * s, 24 * s, GOLD)
    c.rrect(int(x - 216 * s), int(y - 150 * s), int(x + 226 * s), int(y - 96 * s), int(40 * s), RED_D)
    # gold trim and a row of bells along the side
    c.line(x - 200 * s, y - 222 * s, x + 218 * s, y - 222 * s, 13 * s, GOLD)
    for i in range(6):
        bx = x + (-160 + i * 68) * s
        c.circle(bx, y - 178 * s, 15 * s, GOLD)
        c.circle(bx - 5 * s, y - 184 * s, 5 * s, WHITE)
        c.line(bx - 9 * s, y - 168 * s, bx + 9 * s, y - 168 * s, 5 * s, GOLD_D)
    # seat cushion and backrest, empty and waiting
    c.rrect(int(x - 168 * s), int(y - 254 * s), int(x - 6 * s), int(y - 216 * s), int(18 * s), GREEN_D)
    # lantern hanging at the front, still lit
    lx, ly = x - 252 * s, y - 190 * s
    c.circle(lx, ly, 46 * s, (255, 226, 160))
    c.line(lx, ly - 66 * s, lx, ly - 34 * s, 8 * s, DARK)
    c.rrect(int(lx - 24 * s), int(ly - 36 * s), int(lx + 24 * s), int(ly + 36 * s), int(10 * s), DARK)
    c.rrect(int(lx - 16 * s), int(ly - 26 * s), int(lx + 16 * s), int(ly + 26 * s), int(8 * s), LAMP)
    c.ellipse(lx, ly + 4 * s, 9 * s, 15 * s, (255, 170, 70))
    return x - 216 * s, y - 200 * s

def bell(c, x, y, s):
    c.circle(x, y, 17 * s, GOLD)
    c.circle(x - 6 * s, y - 6 * s, 6 * s, WHITE)
    c.line(x - 11 * s, y + 8 * s, x + 11 * s, y + 8 * s, 6 * s, GOLD_D)
    c.circle(x, y + 13 * s, 4.5 * s, GOLD_D)

def antler(c, x, y, s, lean=1, col=ANTLER):
    # branching antler rising from (x, y), leaning toward lean
    pts = [(x, y), (x + lean * 26 * s, y - 74 * s), (x + lean * 44 * s, y - 148 * s),
           (x + lean * 52 * s, y - 214 * s)]
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        c.line(x1, y1, x2, y2, 17 * s, col)
    # tines
    c.line(x + lean * 20 * s, y - 62 * s, x - lean * 34 * s, y - 112 * s, 13 * s, col)
    c.line(x + lean * 38 * s, y - 128 * s, x + lean * 96 * s, y - 168 * s, 13 * s, col)
    c.line(x + lean * 48 * s, y - 184 * s, x - lean * 2 * s, y - 238 * s, 12 * s, col)
    c.circle(x + lean * 52 * s, y - 216 * s, 10 * s, col)
    c.circle(x - lean * 36 * s, y - 114 * s, 8 * s, col)
    c.circle(x + lean * 98 * s, y - 170 * s, 8 * s, col)

def reindeer(c, cx, cy, s, hat=True):
    """Reindeer fast asleep lying in the snow, body centred at (cx, cy),
    head to the right resting low. Harness half on: collar buckled with
    bells, chest strap done up, second strap dangling loose in the snow."""
    # hollow he has curled into, and his shadow
    c.ellipse(cx + 30 * s, cy + 138 * s, 330 * s, 58 * s, SNOW_SH)
    c.ellipse(cx + 10 * s, cy + 128 * s, 300 * s, 46 * s, (216, 230, 248))
    # tail: little cream puff at the back
    c.circle(cx - 262 * s, cy - 36 * s, 40 * s, CREAM)
    c.circle(cx - 282 * s, cy - 12 * s, 28 * s, WHITE)
    # folded back leg with hoof tucked out
    c.ellipse(cx - 168 * s, cy + 88 * s, 118 * s, 52 * s, BROWN_D)
    c.ellipse(cx - 88 * s, cy + 116 * s, 62 * s, 30 * s, BROWN)
    c.ellipse(cx - 34 * s, cy + 122 * s, 34 * s, 22 * s, HOOF)
    # round body, breathing slow
    c.ellipse(cx - 40 * s, cy, 252 * s, 148 * s, BROWN)
    c.ellipse(cx - 118 * s, cy - 52 * s, 158 * s, 96 * s, BROWN_L)
    c.ellipse(cx - 16 * s, cy + 88 * s, 172 * s, 62 * s, CREAM)
    c.arc(cx - 182 * s, cy + 26 * s, 66 * s, 0.6, 2.3, 8 * s, BROWN_D)   # haunch crease
    # snow dusting settled on his back while he slept
    for dx, dy, rx in ((-190, -118, 62), (-92, -140, 74), (6, -132, 60), (88, -104, 44)):
        c.ellipse(cx + dx * s, cy + dy * s, rx * s, rx * 0.30 * s, SNOW)
    # front legs stretched out ahead, hooves crossed, chin resting near them
    c.line(cx + 128 * s, cy + 84 * s, cx + 330 * s, cy + 118 * s, 52 * s, BROWN_D)
    c.line(cx + 108 * s, cy + 118 * s, cx + 308 * s, cy + 142 * s, 48 * s, BROWN)
    c.ellipse(cx + 348 * s, cy + 120 * s, 36 * s, 24 * s, HOOF)
    c.ellipse(cx + 326 * s, cy + 146 * s, 36 * s, 24 * s, HOOF)
    # neck sloping down to the resting head
    c.line(cx + 150 * s, cy - 72 * s, cx + 268 * s, cy - 18 * s, 118 * s, BROWN)
    c.line(cx + 186 * s, cy - 44 * s, cx + 284 * s, cy + 6 * s, 74 * s, BROWN_L)
    # far antler behind the head, darker
    antler(c, cx + 256 * s, cy - 104 * s, 0.92 * s, lean=1, col=(186, 152, 112))
    # ear flopped sideways in sleep
    c.ellipse(cx + 232 * s, cy - 86 * s, 54 * s, 27 * s, BROWN_D)
    c.ellipse(cx + 238 * s, cy - 84 * s, 35 * s, 15 * s, PINK)
    # head, low and heavy with sleep
    hx, hy = cx + 320 * s, cy - 8 * s
    c.ellipse(hx, hy, 108 * s, 86 * s, (182, 124, 78))
    c.ellipse(hx - 34 * s, hy - 38 * s, 64 * s, 46 * s, BROWN_L)
    c.arc(hx, hy, 104 * s, 2.6, 4.4, 7 * s, BROWN_D)
    # muzzle with a soft sleeping smile
    c.ellipse(hx + 72 * s, hy + 34 * s, 62 * s, 46 * s, MUZZLE)
    c.arc(hx + 66 * s, hy + 30 * s, 30 * s, 0.35, 2.2, 8 * s, BROWN_D)
    # the famous red nose, glowing faintly, a snowflake melting on it
    c.circle(hx + 118 * s, hy + 14 * s, 40 * s, NOSE_GLOW)
    c.circle(hx + 118 * s, hy + 14 * s, 29 * s, NOSE)
    c.ellipse(hx + 106 * s, hy + 2 * s, 11 * s, 8 * s, WHITE)
    c.circle(hx + 128 * s, hy - 12 * s, 7 * s, SNOW)
    # closed eye: one blissful curved line, lashes down
    c.arc(hx - 2 * s, hy - 30 * s, 40 * s, 0.3, 2.85, 14 * s, DARK)
    for dx in (-30, -6, 18):
        c.line(hx + dx * s, hy + 2 * s, hx + (dx - 6) * s, hy + 16 * s, 7 * s, DARK)
    # rosy cheek
    c.ellipse(hx - 44 * s, hy + 30 * s, 28 * s, 17 * s, (238, 164, 150))
    # near antler, with a stray ornament and tinsel caught in it
    antler(c, hx - 44 * s, hy - 66 * s, s, lean=-1)
    c.line(hx - 118 * s, hy - 196 * s, hx - 118 * s, hy - 168 * s, 6 * s, GOLD_D)
    c.circle(hx - 118 * s, hy - 146 * s, 22 * s, TEAL)
    c.ellipse(hx - 126 * s, hy - 154 * s, 8 * s, 6 * s, WHITE)
    for i in range(5):
        t = i / 4
        c.circle(hx + (-92 + 128 * t) * s, hy + (-236 + 66 * t + 16 * math.sin(t * 9)) * s,
                 7 * s, GOLD if i % 2 else RED_L)
    if hat:
        # Santa hat slipped down over one side of his head
        c.triangle((hx - 88 * s, hy - 84 * s), (hx + 58 * s, hy - 100 * s),
                   (hx - 138 * s, hy - 6 * s), RED)
        c.triangle((hx - 88 * s, hy - 84 * s), (hx - 138 * s, hy - 6 * s),
                   (hx - 96 * s, hy - 34 * s), RED_D)
        c.line(hx - 92 * s, hy - 78 * s, hx + 62 * s, hy - 94 * s, 30 * s, WHITE)
        c.circle(hx - 142 * s, hy + 2 * s, 25 * s, WHITE)
        c.circle(hx - 131 * s, hy - 9 * s, 9 * s, SNOW_SH)
    # ---- harness, half on ----
    # collar around the neck, buckled, bells on
    c.arc(cx + 198 * s, cy - 34 * s, 94 * s, -0.9, 2.5, 34 * s, RED)
    c.arc(cx + 198 * s, cy - 34 * s, 94 * s, -0.9, 2.5, 12 * s, RED_D)
    for ang in (0.5, 1.05, 1.6, 2.15):
        bell(c, cx + 198 * s + 102 * s * math.cos(ang), cy - 34 * s + 102 * s * math.sin(ang), 0.92 * s)
    # chest strap done up across the body
    c.line(cx + 96 * s, cy - 118 * s, cx + 168 * s, cy + 118 * s, 30 * s, RED)
    c.line(cx + 96 * s, cy - 118 * s, cx + 168 * s, cy + 118 * s, 10 * s, RED_D)
    c.rrect(int(cx + 112 * s), int(cy - 16 * s), int(cx + 156 * s), int(cy + 28 * s), int(9 * s), GOLD)
    c.rrect(int(cx + 122 * s), int(cy - 6 * s), int(cx + 146 * s), int(cy + 18 * s), int(6 * s), RED_D)
    bell(c, cx + 178 * s, cy + 96 * s, s)
    # the second strap never got done up: it dangles from the collar,
    # buckle and bell resting in the snow, strap end curled beside him
    c.line(cx + 244 * s, cy + 34 * s, cx + 262 * s, cy + 168 * s, 26 * s, RED)
    c.line(cx + 262 * s, cy + 168 * s, cx + 196 * s, cy + 196 * s, 24 * s, RED)
    c.line(cx + 196 * s, cy + 196 * s, cx + 138 * s, cy + 182 * s, 22 * s, RED_D)
    c.rrect(int(cx + 238 * s), int(cy + 158 * s), int(cx + 288 * s), int(cy + 202 * s), int(10 * s), GOLD)
    c.rrect(int(cx + 250 * s), int(cy + 170 * s), int(cx + 276 * s), int(cy + 190 * s), int(7 * s), SNOW)
    bell(c, cx + 124 * s, cy + 186 * s, 0.95 * s)
    # sleep bubbles drifting up from his nose
    for dx, dy, r in ((150, -52, 13), (186, -104, 19), (232, -168, 27)):
        c.circle(hx + dx * s, hy + dy * s, r * s, (214, 232, 252))
        c.ellipse(hx + (dx - r * 0.35) * s, hy + (dy - r * 0.35) * s, r * 0.34 * s, r * 0.22 * s, WHITE)
    return cx + 198 * s, cy - 80 * s   # collar point for the reins

def santa(c, x, y, s):
    """Santa standing over him, hands on hips, one boot tapping."""
    c.ellipse(x, y + 14 * s, 120 * s, 24 * s, SNOW_SH)
    # boots, one toe lifted mid-tap
    c.ellipse(x - 52 * s, y - 8 * s, 52 * s, 24 * s, DARK)
    c.ellipse(x + 66 * s, y - 26 * s, 52 * s, 24 * s, DARK)
    c.line(x - 44 * s, y - 70 * s, x - 48 * s, y - 16 * s, 44 * s, RED_D)
    c.line(x + 44 * s, y - 70 * s, x + 58 * s, y - 34 * s, 44 * s, RED_D)
    # round red suit with white trim and a big belt
    c.ellipse(x, y - 196 * s, 112 * s, 140 * s, RED)
    c.ellipse(x - 40 * s, y - 246 * s, 66 * s, 86 * s, RED_L)
    c.line(x, y - 322 * s, x, y - 84 * s, 30 * s, WHITE)
    c.rrect(int(x - 108 * s), int(y - 196 * s), int(x + 108 * s), int(y - 148 * s), int(16 * s), DARK)
    c.rrect(int(x - 36 * s), int(y - 200 * s), int(x + 36 * s), int(y - 144 * s), int(12 * s), GOLD)
    c.rrect(int(x - 22 * s), int(y - 188 * s), int(x + 22 * s), int(y - 156 * s), int(8 * s), DARK)
    c.rrect(int(x - 112 * s), int(y - 104 * s), int(x + 112 * s), int(y - 66 * s), int(18 * s), WHITE)
    # arms akimbo: elbows out, mittens on hips
    for sgn in (-1, 1):
        c.line(x + sgn * 92 * s, y - 292 * s, x + sgn * 168 * s, y - 216 * s, 48 * s, RED)
        c.line(x + sgn * 168 * s, y - 216 * s, x + sgn * 104 * s, y - 168 * s, 44 * s, RED)
        c.circle(x + sgn * 168 * s, y - 216 * s, 27 * s, RED_D)
        c.circle(x + sgn * 100 * s, y - 164 * s, 30 * s, WHITE)
    # head: rosy face, great white beard, raised eyebrow
    hy = y - 392 * s
    c.ellipse(x, hy + 44 * s, 88 * s, 96 * s, WHITE)
    c.ellipse(x - 52 * s, hy + 84 * s, 44 * s, 62 * s, (232, 238, 248))
    c.ellipse(x + 52 * s, hy + 84 * s, 44 * s, 62 * s, (232, 238, 248))
    c.circle(x, hy, 66 * s, (250, 206, 172))
    c.ellipse(x - 44 * s, hy + 26 * s, 20 * s, 13 * s, (244, 164, 150))
    c.ellipse(x + 44 * s, hy + 26 * s, 20 * s, 13 * s, (244, 164, 150))
    c.circle(x, hy + 14 * s, 15 * s, (240, 150, 130))
    # eyes glancing down at the reindeer, one brow up
    for sgn in (-1, 1):
        c.ellipse(x + sgn * 27 * s, hy - 12 * s, 11 * s, 14 * s, DARK)
        c.circle(x + sgn * 23 * s, hy - 18 * s, 4 * s, WHITE)
    c.arc(x - 27 * s, hy - 34 * s, 22 * s, 3.7, 5.9, 9 * s, WHITE)
    c.arc(x + 27 * s, hy - 44 * s, 22 * s, 3.7, 5.9, 9 * s, WHITE)
    # moustache over a flat, unimpressed mouth
    c.ellipse(x - 30 * s, hy + 44 * s, 36 * s, 17 * s, WHITE)
    c.ellipse(x + 30 * s, hy + 44 * s, 36 * s, 17 * s, WHITE)
    c.line(x - 18 * s, hy + 66 * s, x + 18 * s, hy + 66 * s, 8 * s, (196, 130, 110))
    # hat with the pompom swung to one side
    c.triangle((x - 72 * s, hy - 48 * s), (x + 72 * s, hy - 48 * s), (x + 118 * s, hy - 128 * s), RED)
    c.line(x - 76 * s, hy - 44 * s, x + 76 * s, hy - 44 * s, 36 * s, WHITE)
    c.circle(x + 124 * s, hy - 122 * s, 27 * s, WHITE)

def alarm_clock(c, x, y, s):
    # the alarm clock he slept straight through, tipped in the snow
    c.ellipse(x, y + 12 * s, 86 * s, 20 * s, SNOW_SH)
    c.line(x - 44 * s, y - 34 * s, x - 66 * s, y + 8 * s, 13 * s, GOLD_D)
    c.line(x + 44 * s, y - 34 * s, x + 66 * s, y + 8 * s, 13 * s, GOLD_D)
    c.ellipse(x - 58 * s, y - 118 * s, 30 * s, 20 * s, GOLD)
    c.ellipse(x + 58 * s, y - 118 * s, 30 * s, 20 * s, GOLD)
    c.circle(x, y - 62 * s, 68 * s, RED)
    c.circle(x, y - 62 * s, 54 * s, WHITE)
    for i in range(12):
        a = i * math.pi / 6
        c.circle(x + 44 * s * math.cos(a), y - 62 * s + 44 * s * math.sin(a), 4.5 * s, DARK)
    c.line(x, y - 62 * s, x, y - 100 * s, 9 * s, DARK)
    c.line(x, y - 62 * s, x + 34 * s, y - 44 * s, 9 * s, DARK)
    c.circle(x, y - 62 * s, 8 * s, RED)
    # motion arcs: it is still ringing
    c.arc(x, y - 62 * s, 92 * s, 3.7, 5.0, 8 * s, GOLD)
    c.arc(x, y - 62 * s, 92 * s, 4.4, 5.7, 8 * s, GOLD)

# ---------- three scene variants ----------
def scene_a():
    # hero shot: reindeer asleep centre-frame, sleigh waiting behind him
    c = Canvas(W, H, SKY_T, SKY_B)
    background(c)
    pine(c, 84, 760, 1.05, dark=True)
    pine(c, 962, 748, 0.95, dark=True)
    pine(c, 176, 724, 0.72)
    ground(c)
    sx, sy = sleigh(c, 788, 716, 0.86)
    # reins sagging from the sleigh to his collar, nobody holding them
    c.line(sx + 30, sy + 10, 566, 612, 11, RED_D)
    c.line(566, 612, 498, 584, 11, RED_D)
    c.line(sx + 30, sy + 44, 586, 654, 10, GOLD_D)
    c.line(586, 654, 512, 622, 10, GOLD_D)
    reindeer(c, 300, 664, 1.0, hat=False)
    gift(c, 118, 952, 0.9, RED, GOLD)
    gift(c, 196, 966, 0.66, TEAL, WHITE)
    snowfall(c)
    return c

def scene_b():
    # close-up: big sleeping face and dangling strap, sleigh behind
    c = Canvas(W, H, SKY_T, SKY_B)
    background(c, moon_x=140, moon_y=132)
    pine(c, 950, 730, 0.9, dark=True)
    ground(c)
    sx, sy = sleigh(c, 806, 648, 0.74)
    c.line(sx + 20, sy + 8, 612, 574, 11, RED_D)
    c.line(612, 574, 528, 550, 11, RED_D)
    reindeer(c, 296, 682, 1.24, hat=False)
    alarm_clock(c, 150, 968, 0.92)
    snowfall(c)
    return c

def scene_c():
    # wide gag: Santa has found him — hands on hips, boot tapping
    c = Canvas(W, H, SKY_T, SKY_B)
    background(c)
    pine(c, 70, 748, 1.0, dark=True)
    pine(c, 968, 740, 0.88, dark=True)
    ground(c)
    sx, sy = sleigh(c, 286, 706, 0.8)
    c.line(sx + 410, sy + 16, 548, 648, 11, RED_D)
    c.line(548, 648, 500, 630, 11, RED_D)
    reindeer(c, 410, 692, 0.84)
    santa(c, 882, 908, 0.94)
    alarm_clock(c, 700, 972, 0.8)
    snowfall(c)
    return c

def main():
    c = {"a": scene_a, "b": scene_b, "c": scene_c}[SCENE]()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    png_write(os.path.join(out_dir, "entry.png"), W, H, c.px)

if __name__ == "__main__":
    main()

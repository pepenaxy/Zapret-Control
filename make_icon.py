# -*- coding: utf-8 -*-
"""Генерация app_icon.ico для Zapret Control (новый дизайн).

Тёмный скруглённый квадрат (#11131A), в центре ярко-синий круг (#005BBB)
с белым стилизованным силуэтом двуглавого орла, поверх — красный знак
запрета (#EF4444) с лёгким неоновым свечением: толстое кольцо по контуру
круга и диагональная полоса сверху слева вниз направо.

Рисуется в 1024x1024 с суперсэмплингом, затем LANCZOS -> 256/64/32/16.
"""

import math
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter

S = 1024
C = S / 2.0
HERE = os.path.dirname(os.path.abspath(__file__))
OUT_ICO = os.path.join(HERE, "app_icon.ico")

BG = (17, 19, 26)        # #11131A
BLUE = (0, 91, 187)      # #005BBB
WHITE = (255, 255, 255)
RED = (239, 68, 68)      # #EF4444

RADIUS = 216
CIRCLE_R = 388
RING_W = 56
SLASH_W = 64


def _rot_ellipse(cx, cy, rx, ry, angle_deg, n=40):
    pts = []
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    for i in range(n):
        t = 2.0 * math.pi * i / n
        x, y = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
    return pts


def _draw_eagle(layer):
    """Белый стилизованный силуэт двуглавого орла (L-маска)."""
    d = ImageDraw.Draw(layer)

    def ell(cx, cy, rx, ry, ang=0.0):
        d.polygon(_rot_ellipse(cx * S, cy * S, rx * S, ry * S, ang), fill=255)

    def poly(points):
        d.polygon([(x * S, y * S) for x, y in points], fill=255)

    def gap_line(x0, y0, angle_deg, length, width=0.0085, fill=0):
        a = math.radians(angle_deg)
        x1 = x0 + math.cos(a) * length
        y1 = y0 + math.sin(a) * length
        d.line([(x0 * S, y0 * S), (x1 * S, y1 * S)], fill=fill, width=int(width * S))

    # --- Хвост: веер из пяти перьев ---
    tail = [(-26, 0.150), (-13, 0.172), (0, 0.182), (13, 0.172), (26, 0.150)]
    for tilt, length in tail:
        rad = math.radians(90 + tilt)  # направление вниз
        ex = 0.5 + math.cos(rad) * (length / 2 + 0.015)
        ey = 0.695 + math.sin(rad) * (length / 2 + 0.015)
        ell(ex, ey, 0.022, length / 2 + 0.02, tilt)
    # Прорези между перьями хвоста
    for mid_tilt in (-19.5, -6.5, 6.5, 19.5):
        gap_line(0.5, 0.705, 90 + mid_tilt, 0.175)

    # --- Тело ---
    ell(0.5, 0.565, 0.082, 0.135, 0)

    # --- Крылья: веер перьев с каждой стороны ---
    feathers = [
        (56, 0.185, 0.030),
        (44, 0.245, 0.034),
        (31, 0.290, 0.036),
        (17, 0.300, 0.036),
        (3, 0.280, 0.033),
        (-12, 0.240, 0.030),
        (-27, 0.190, 0.026),
    ]
    for side in (-1, 1):
        ell(0.5 + side * 0.088, 0.435, 0.052, 0.080, side * 18)
        for tilt, length, thick in feathers:
            ang = math.radians(tilt)
            dx = math.cos(ang) * side
            dy = -math.sin(ang)
            bx, by = 0.5 + side * 0.105, 0.435
            ex = bx + dx * (length / 2 + 0.008)
            ey = by + dy * (length / 2 + 0.008)
            rot = math.degrees(math.atan2(dy, dx))
            ell(ex, ey, length / 2 + 0.012, thick, rot)
        # Прорези между перьями крыла (в цвет круга)
        for mid_tilt in (50.0, 37.5, 24.0, 10.0, -4.5, -19.5):
            ang = math.radians(mid_tilt)
            dx = math.cos(ang) * side
            dy = -math.sin(ang)
            ang_deg = math.degrees(math.atan2(dy, dx))
            gap_line(0.5 + side * 0.105, 0.435, ang_deg, 0.305)

    # --- Шеи ---
    for side in (-1, 1):
        ell(0.5 + side * 0.048, 0.395, 0.034, 0.078, side * -20)

    # --- Головы и клювы (с тонкой прорезью по контуру от крыльев) ---
    for side in (-1, 1):
        hx, hy = 0.5 + side * 0.085, 0.312
        ell(hx, hy, 0.052 + 0.008, 0.042 + 0.008, side * -8)
    for side in (-1, 1):
        hx, hy = 0.5 + side * 0.085, 0.312
        ell(hx, hy, 0.052, 0.042, side * -8)
        bx = hx + side * 0.045
        poly([(bx, hy - 0.020), (bx + side * 0.048, hy + 0.002), (bx, hy + 0.022)])

    # --- Малые короны над головами ---
    for side in (-1, 1):
        cx, cy = 0.5 + side * 0.085, 0.262
        poly([
            (cx - 0.040, cy), (cx - 0.032, cy - 0.044), (cx - 0.014, cy - 0.018),
            (cx, cy - 0.056), (cx + 0.014, cy - 0.018), (cx + 0.032, cy - 0.044),
            (cx + 0.040, cy),
        ])

    # --- Большая корона по центру с крестом ---
    cx, cy = 0.5, 0.238
    poly([
        (cx - 0.056, cy), (cx - 0.046, cy - 0.054), (cx - 0.018, cy - 0.022),
        (cx, cy - 0.070), (cx + 0.018, cy - 0.022), (cx + 0.046, cy - 0.054),
        (cx + 0.056, cy),
    ])
    d.rectangle(((cx - 0.007) * S, (cy - 0.106) * S, (cx + 0.007) * S, (cy - 0.058) * S), fill=255)
    d.rectangle(((cx - 0.028) * S, (cy - 0.096) * S, (cx + 0.028) * S, (cy - 0.082) * S), fill=255)

    # --- Лапы, скипетр и держава ---
    for side in (-1, 1):
        ell(0.5 + side * 0.052, 0.700, 0.020, 0.052, side * 14)
    # Держава (слева)
    ell(0.5 - 0.105, 0.722, 0.022, 0.022, 0)
    d.rectangle(((0.5 - 0.111) * S, (0.696) * S, (0.5 - 0.099) * S, (0.706) * S), fill=255)
    # Скипетр (справа)
    d.line([(0.605 * S, 0.635 * S), (0.605 * S, 0.862 * S)], fill=255, width=int(0.013 * S))
    ell(0.605, 0.630, 0.019, 0.019, 0)


def _prohibition_mask(size):
    """Красный знак запрета: кольцо по контуру круга + диагональ TL->BR."""
    sign = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(sign)

    # Кольцо
    d.ellipse((C - CIRCLE_R, C - CIRCLE_R, C + CIRCLE_R, C + CIRCLE_R), outline=255, width=RING_W)

    # Диагональная полоса сверху слева вниз направо
    a = math.radians(45.0)
    dx, dy = math.cos(a), math.sin(a)   # вниз-вправо
    px, py = -dy, dx                    # перпендикуляр
    half = SLASH_W / 2.0
    reach = CIRCLE_R - RING_W / 2.0
    p1 = (C - dx * reach, C - dy * reach)
    p2 = (C + dx * reach, C + dy * reach)
    d.polygon([
        (p1[0] + px * half, p1[1] + py * half),
        (p2[0] + px * half, p2[1] + py * half),
        (p2[0] - px * half, p2[1] - py * half),
        (p1[0] - px * half, p1[1] - py * half),
    ], fill=255)
    return sign


def build_icon(size=S):
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))

    # 1. Тёмный скруглённый квадрат
    bg_mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(bg_mask).rounded_rectangle((0, 0, size - 1, size - 1), radius=RADIUS, fill=255)
    canvas.paste(Image.new("RGBA", (size, size), BG + (255,)), (0, 0), bg_mask)

    # Мягкий блик сверху для объёма
    sheen = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(sheen).ellipse(
        (-size * 0.30, -size * 0.80, size * 1.30, size * 0.36), fill=(255, 255, 255, 14)
    )
    sheen = sheen.filter(ImageFilter.GaussianBlur(60))
    canvas.alpha_composite(
        Image.composite(sheen, Image.new("RGBA", (size, size), (0, 0, 0, 0)), bg_mask)
    )

    # 2. Ярко-синий круг #005BBB
    d = ImageDraw.Draw(canvas)
    d.ellipse((C - CIRCLE_R, C - CIRCLE_R, C + CIRCLE_R, C + CIRCLE_R), fill=BLUE + (255,))

    # 3. Белый силуэт орла (клип по внутренней области круга)
    eagle = Image.new("L", (size, size), 0)
    _draw_eagle(eagle)
    clip = Image.new("L", (size, size), 0)
    inner_r = CIRCLE_R - RING_W / 2.0 - 4
    ImageDraw.Draw(clip).ellipse((C - inner_r, C - inner_r, C + inner_r, C + inner_r), fill=255)
    eagle = ImageChops.multiply(eagle, clip)
    eagle_layer = Image.new("RGBA", (size, size), WHITE + (0,))
    eagle_layer.putalpha(eagle)
    canvas.alpha_composite(eagle_layer)

    # 4. Красный знак запрета с неоновым свечением
    sign = _prohibition_mask(size)

    glow = sign.filter(ImageFilter.GaussianBlur(30))
    glow_layer = Image.new("RGBA", (size, size), RED + (0,))
    glow_layer.putalpha(glow.point(lambda v: min(255, int(v * 0.80))))
    canvas.alpha_composite(glow_layer)

    glow2 = sign.filter(ImageFilter.GaussianBlur(9))
    glow2_layer = Image.new("RGBA", (size, size), RED + (0,))
    glow2_layer.putalpha(glow2.point(lambda v: min(255, int(v * 0.55))))
    canvas.alpha_composite(glow2_layer)

    red_layer = Image.new("RGBA", (size, size), RED + (0,))
    red_layer.putalpha(sign)
    canvas.alpha_composite(red_layer)

    # 5. Тонкий контур скруглённого квадрата для аккуратности
    border = Image.new("L", (size, size), 0)
    ImageDraw.Draw(border).rounded_rectangle(
        (4, 4, size - 5, size - 5), radius=RADIUS - 4, outline=255, width=6
    )
    border_layer = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    border_layer.putalpha(border.point(lambda v: int(v * 0.10)))
    canvas.alpha_composite(border_layer)

    return canvas


def main():
    master = build_icon(1024)
    sizes = (256, 64, 48, 32, 16)
    resized = {
        size: master.resize((size, size), Image.Resampling.LANCZOS)
        for size in sizes
    }

    resized[256].save(os.path.join(HERE, "app_icon_256_preview.png"))
    resized[256].save(
        OUT_ICO,
        format="ICO",
        sizes=[(size, size) for size in sizes],
    )
    print("ICON_SAVED:", OUT_ICO, os.path.getsize(OUT_ICO), "bytes")


if __name__ == "__main__":
    main()

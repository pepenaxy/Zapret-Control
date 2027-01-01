# -*- coding: utf-8 -*-
"""Генерация новой иконки Apex v2.3.0.

Тёмный обсидианово-графитовый squircle (#0D0F14 -> #161B26),
тонкая платиново-бирюзовая окантовка и геометрический монолитный
щит-корона с рассекающей молнией по центру.
"""

import os
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
OUT_ICO = os.path.join(ASSETS, "app_icon.ico")
OUT_PNG = os.path.join(ASSETS, "app_icon.png")
S = 1024
SS = 2
W = S * SS
C = W / 2.0

BG_TOP = (13, 15, 20)       # #0D0F14
BG_BOTTOM = (22, 27, 38)    # #161B26
TURQ = (94, 234, 212)
GOLD = (231, 200, 115)


def _lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _gradient(w, h, top, bottom):
    img = Image.new("RGB", (w, h))
    draw = ImageDraw.Draw(img)
    for y in range(h):
        draw.line([(0, y), (w, y)], fill=_lerp(top, bottom, y / max(1, h - 1)))
    return img


def _scaled(points):
    return [(x * W, y * W) for x, y in points]


def build_master(size=W):
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    radius = int(size * 0.205)

    # 1. Squircle с глубоким градиентом #0D0F14 -> #161B26
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    bg = _gradient(size, size, BG_TOP, BG_BOTTOM).convert("RGBA")
    canvas.paste(bg, (0, 0), mask)

    # Мягкий верхний блик
    sheen = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(sheen).ellipse(
        (-size * 0.25, -size * 0.65, size * 1.25, size * 0.42), fill=(255, 255, 255, 13)
    )
    sheen = sheen.filter(ImageFilter.GaussianBlur(size * 0.05))
    canvas.alpha_composite(Image.composite(sheen, Image.new("RGBA", (size, size), (0, 0, 0, 0)), mask))

    # 2. Металлическая окантовка с градиентом бирюза -> платина -> золото
    border_mask = Image.new("L", (size, size), 0)
    bd = ImageDraw.Draw(border_mask)
    bw = max(4, int(size * 0.013))
    inset = int(size * 0.018)
    bd.rounded_rectangle((inset, inset, size - 1 - inset, size - 1 - inset), radius=radius - inset, outline=255, width=bw)
    border_grad = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    grad_rgb = Image.new("RGB", (size, size))
    gd = ImageDraw.Draw(grad_rgb)
    for y in range(size):
        for x0 in range(0, size, 16):
            t = (x0 + y) / (2.0 * size)
            col = _lerp(TURQ, GOLD, max(0.0, min(1.0, t)))
            gd.line([(x0, y), (min(size - 1, x0 + 15), y)], fill=col)
    border_grad = grad_rgb.convert("RGBA")
    border_grad.putalpha(border_mask)
    canvas.alpha_composite(border_grad)

    # 3. Тень и свечение под щитом-короной
    shield_pts_rel = [
        (0.500, 0.128),
        (0.672, 0.292),
        (0.808, 0.205),
        (0.780, 0.352),
        (0.826, 0.430),
        (0.760, 0.610),
        (0.500, 0.872),
        (0.240, 0.610),
        (0.174, 0.430),
        (0.220, 0.352),
        (0.192, 0.205),
        (0.328, 0.292),
    ]
    shield = _scaled(shield_pts_rel)
    glow_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(glow_layer).polygon(shield, fill=(*TURQ, 120))
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(size * 0.026))
    canvas.alpha_composite(glow_layer)

    # 4. Монолитный щит-корона (тёмный графит с металлическим градиентом)
    shield_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shield_layer)
    sd.polygon(shield, fill=(27, 35, 50, 255))
    # Внутренний срез для строгой геометрии
    inner_rel = [
        (0.500, 0.205),
        (0.630, 0.335),
        (0.748, 0.262),
        (0.724, 0.395),
        (0.758, 0.455),
        (0.500, 0.812),
        (0.242, 0.455),
        (0.276, 0.395),
        (0.252, 0.262),
        (0.370, 0.335),
    ]
    sd.polygon(_scaled(inner_rel), fill=(20, 27, 40, 255))
    # Вертикальная грань-разделитель
    sd.line([(C, size * 0.155), (C, size * 0.835)], fill=(44, 58, 78, 160), width=max(2, int(size * 0.004)))
    # Контур щита
    for width, alpha, col in (
        (max(4, int(size * 0.012)), 235, GOLD),
        (max(2, int(size * 0.004)), 210, TURQ),
    ):
        sd.line(shield + [shield[0]], fill=(*col, alpha), width=width, joint="curve")
    canvas.alpha_composite(shield_layer)

    # 5. Рассекающая молния по центру (бирюзово-золотой градиент)
    bolt_rel = [
        (0.555, 0.230), (0.400, 0.535), (0.490, 0.535),
        (0.420, 0.780), (0.625, 0.445), (0.530, 0.445),
        (0.610, 0.230),
    ]
    bolt = _scaled(bolt_rel)
    bolt_glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(bolt_glow).polygon(bolt, fill=(*TURQ, 200))
    bolt_glow = bolt_glow.filter(ImageFilter.GaussianBlur(size * 0.022))
    canvas.alpha_composite(bolt_glow)

    bolt_mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(bolt_mask).polygon(bolt, fill=255)
    bolt_grad = _gradient(size, size, GOLD, TURQ).convert("RGBA")
    bolt_grad.putalpha(bolt_mask)
    canvas.alpha_composite(bolt_grad)

    # Тонкие блики на молнии
    hl = ImageDraw.Draw(canvas)
    hl.line([_scaled([(0.555, 0.230)])[0], _scaled([(0.400, 0.535)])[0]], fill=(255, 255, 255, 150), width=max(2, int(size * 0.004)))

    # 6. Лёгкая внутренняя обводка squircle
    inner_mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(inner_mask).rounded_rectangle(
        (inset + bw + 2, inset + bw + 2, size - 1 - inset - bw - 2, size - 1 - inset - bw - 2),
        radius=radius - inset - bw - 2, outline=255, width=max(1, int(size * 0.003)),
    )
    inner_layer = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    inner_layer.putalpha(inner_mask.point(lambda v: int(v * 0.16)))
    canvas.alpha_composite(inner_layer)
    return canvas


def main():
    os.makedirs(ASSETS, exist_ok=True)
    master = build_master(W).resize((S, S), Image.Resampling.LANCZOS)
    sizes = (16, 32, 48, 64, 128, 256)
    resized = {sz: master.resize((sz, sz), Image.Resampling.LANCZOS) for sz in sizes}
    resized[256].save(OUT_PNG, format="PNG")
    resized[256].save(OUT_ICO, format="ICO", sizes=[(sz, sz) for sz in sizes])
    # Совместимая корневая копия для старых ссылок и ярлыков.
    resized[256].save(os.path.join(HERE, "app_icon.ico"), format="ICO", sizes=[(sz, sz) for sz in sizes])
    resized[256].save(os.path.join(HERE, "app_icon_256_preview.png"), format="PNG")
    print("ICON_SAVED:", OUT_ICO, os.path.getsize(OUT_ICO), "bytes;", OUT_PNG, os.path.getsize(OUT_PNG), "bytes")


if __name__ == "__main__":
    main()

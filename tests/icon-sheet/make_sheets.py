"""造四张测试用的宫格图标图，用来测 icon_sheet.py。

用法：
  py -3.12 -I make_sheets.py <输出目录> [--truth]
    --truth  顺带写出 truth.json 和每个图标的真值 RGBA（给 verify_icon_sheet.py 做像素级回归用）
"""
import argparse
import json
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

K = 4  # 先画 4 倍大再缩小，得到抗锯齿的边
INK, ACC, GREY, GREEN = (43, 43, 43), (156, 195, 245), (138, 138, 138), (46, 158, 68)


def grey_bg(w, h, base=(128, 128, 128), noise=2.5, vignette=8, seed=1):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / math.sqrt(2)
    arr = np.array(base, np.float32)[None, None, :] - vignette * r[..., None] + rng.normal(0, noise, (h, w, 1))
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def line_icon(kind, s, color=INK, w=None, accent=None):
    """在 s×s（已放大）的透明图上画一个线性图标。"""
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w = w or s // 14
    c = s / 2
    if kind == "check":
        d.ellipse((s * .15, s * .15, s * .85, s * .85), outline=color, width=w)
        d.line((s * .33, s * .52, s * .45, s * .64, s * .68, s * .38), fill=color, width=w, joint="curve")
    elif kind == "magnifier":
        d.ellipse((s * .15, s * .15, s * .62, s * .62), outline=color, width=w)
        d.line((s * .56, s * .56, s * .84, s * .84), fill=color, width=w)
    elif kind == "house":
        d.line((s * .15, s * .5, c, s * .17, s * .85, s * .5), fill=color, width=w, joint="curve")
        d.rectangle((s * .25, s * .45, s * .75, s * .83), outline=color, width=w)
        d.rectangle((s * .43, s * .6, s * .57, s * .83), outline=color, width=w)
    elif kind == "star":
        pts = [(c + s * .36 * math.cos(math.pi / 2 + i * math.pi / 5) * (1 if i % 2 == 0 else .45),
                c - s * .36 * math.sin(math.pi / 2 + i * math.pi / 5) * (1 if i % 2 == 0 else .45)) for i in range(10)]
        d.polygon(pts, outline=color, width=w)
    elif kind == "heart":
        pts = [(c + s * .3 * 16 * math.sin(t) ** 3 / 16, c - s * .3 * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)) / 16)
               for t in np.linspace(0, 2 * math.pi, 120)]
        if accent:
            d.polygon(pts, fill=accent)
        d.line(pts + [pts[0]], fill=color, width=w, joint="curve")
    elif kind == "cloud":
        for box in ((.18, .42, .48, .72), (.36, .26, .7, .6), (.55, .4, .84, .7)):
            d.ellipse(tuple(v * s for v in box), outline=color, width=w)
        d.rectangle((s * .3, s * .5, s * .7, s * .69), fill=(0, 0, 0, 0))
        d.line((s * .3, s * .7, s * .7, s * .7), fill=color, width=w)
    elif kind == "gear":
        d.ellipse((s * .3, s * .3, s * .7, s * .7), outline=color, width=w)
        for i in range(8):
            a = i * math.pi / 4
            d.line((c + s * .2 * math.cos(a), c + s * .2 * math.sin(a), c + s * .33 * math.cos(a), c + s * .33 * math.sin(a)), fill=color, width=w)
    elif kind == "bookmark":
        d.line((s * .3, s * .15, s * .7, s * .15, s * .7, s * .85, c, s * .65, s * .3, s * .85, s * .3, s * .15), fill=color, width=w, joint="curve")
    elif kind == "shield":
        d.line((c, s * .14, s * .8, s * .26, s * .76, s * .58, c, s * .86, s * .24, s * .58, s * .2, s * .26, c, s * .14), fill=color, width=w, joint="curve")
    elif kind == "square":
        d.rectangle((s * .2, s * .2, s * .8, s * .8), outline=color, width=w)
    elif kind == "bell":
        d.arc((s * .25, s * .2, s * .75, s * .7), 180, 360, fill=color, width=w)
        d.line((s * .25, s * .45, s * .2, s * .72, s * .8, s * .72, s * .75, s * .45), fill=color, width=w)
        d.ellipse((s * .44, s * .76, s * .56, s * .88), outline=color, width=w)
    elif kind == "calendar":
        d.rectangle((s * .17, s * .22, s * .83, s * .83), outline=color, width=w)
        d.line((s * .17, s * .4, s * .83, s * .4), fill=color, width=w)
        d.line((s * .35, s * .13, s * .35, s * .3), fill=color, width=w)
        d.line((s * .65, s * .13, s * .65, s * .3), fill=color, width=w)
    elif kind == "leaf":
        d.chord((s * .2, s * .2, s * .95, s * .95), 180, 270, outline=color, width=w)
        d.chord((s * .05, s * .05, s * .8, s * .8), 0, 90, outline=color, width=w)
        d.line((s * .25, s * .75, s * .72, s * .28), fill=color, width=w)
    elif kind == "sparkle":
        d.ellipse((s * .3, s * .3, s * .7, s * .7), outline=color, width=w)
        for x, y in ((.18, .18), (.84, .22), (.8, .82)):
            d.ellipse(((x - .04) * s, (y - .04) * s, (x + .04) * s, (y + .04) * s), fill=color)
    elif kind == "envelope":
        d.rectangle((s * .15, s * .27, s * .85, s * .75), outline=color, width=w)
        d.line((s * .15, s * .27, c, s * .55, s * .85, s * .27), fill=color, width=w, joint="curve")
    return im


# 已知封闭镂空的图标中心（归一化坐标，相对于单个图标画布），用于验证镂空没有被填死
HOLE_POINTS = {
    "magnifier": [(0.385, 0.385)],
    "gear": [(0.50, 0.50)],
    "square": [(0.50, 0.50)],
    "calendar": [(0.50, 0.62)],
    "sparkle": [(0.50, 0.50)],
    "house": [(0.50, 0.34)],
}


def paste_icon(sheet, icon_big, cx, cy, size, composite=False):
    icon = icon_big.resize((size, size), Image.LANCZOS)
    x0, y0 = round(cx - size / 2), round(cy - size / 2)
    if composite:
        sheet.alpha_composite(icon, (x0, y0))
    else:
        sheet.paste(icon, (x0, y0), icon)
    return icon, x0, y0


def main():
    ap = argparse.ArgumentParser(description="生成测试用宫格图标图，可选附带逐图标真值 RGBA")
    ap.add_argument("out", help="输出目录")
    ap.add_argument("--truth", action="store_true", help="写出 truth.json 与每个图标的真值 RGBA")
    args = ap.parse_args()

    out = args.out
    os.makedirs(out, exist_ok=True)
    truth_dir = os.path.join(out, "truth")
    if args.truth:
        os.makedirs(truth_dir, exist_ok=True)
    manifest = {}

    def record(sheet_key, slot_id, kind, icon_im, x0, y0):
        if not args.truth:
            return
        fname = f"{sheet_key}-{slot_id}.png"
        icon_im.save(os.path.join(truth_dir, fname))
        manifest.setdefault(sheet_key, []).append({
            "id": slot_id,
            "kind": kind,
            "file": os.path.join("truth", fname),
            "x0": int(x0),
            "y0": int(y0),
            "w": int(icon_im.width),
            "h": int(icon_im.height),
            "holes": HOLE_POINTS.get(kind, []),
        })

    # ---------- A：4×4 线性风格，埋了 7 个问题，第 16 格空 ----------
    S = 1254
    A = grey_bg(S, S)
    cell = S / 4
    plan = [("check", {}), ("magnifier", {}), ("house", {}), ("star", {}),
            ("heart", {"accent": ACC}), ("cloud", {}), ("gear", {"color": GREY}), ("bookmark", {}),
            ("shield", {"w": 200 * K // 14 * 2}), ("square", {"small": True}), ("bell", {"offset": True}), ("calendar", {}),
            ("leaf", {"color": GREEN}), ("sparkle", {}), ("envelope", {}), (None, {})]
    for i, (kind, opt) in enumerate(plan):
        if not kind:
            continue
        r, c = divmod(i, 4)
        cx, cy = (c + .5) * cell, (r + .5) * cell
        size = 200
        big = line_icon(kind, size * K, color=opt.get("color", INK), w=opt.get("w"), accent=opt.get("accent"))
        if opt.get("small"):
            size = 90
            big = line_icon(kind, size * K)
        if opt.get("offset"):
            cx += 40
            # 一条伸到右边格子里的“挂绳”：和铃铛连着，模拟模型把图标画出了格子
            dd = ImageDraw.Draw(A)
            dd.line((cx + 70, cy - 60, cx + 165, cy - 60), fill=INK, width=14)
        ic, x0, y0 = paste_icon(A, big, cx, cy, size)
        record("line", f"{i + 1:02d}", kind, ic, x0, y0)
    A.save(os.path.join(out, "sheet-line-4x4.png"))

    # ---------- B：3×3 软边立体风格，网格整体往下偏（上边留白 150），带柔和投影 ----------
    B = grey_bg(S, S, seed=2)
    top, left, right, bottom = 150, 30, 20, 40
    cw, ch = (S - left - right) / 3, (S - top - bottom) / 3
    colors = [(250, 160, 60), (90, 170, 250), (240, 90, 120), (120, 210, 140), (250, 250, 250), (170, 120, 240),
              (250, 210, 70), (60, 200, 210), (240, 130, 200)]
    for i, col in enumerate(colors):
        r, c = divmod(i, 3)
        cx, cy = left + (c + .5) * cw, top + (r + .5) * ch
        s = 220 * K
        big = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        # 投影
        sh = Image.new("L", (s, s), 0)
        ImageDraw.Draw(sh).ellipse((s * .22, s * .74, s * .78, s * .9), fill=110)
        sh = sh.filter(ImageFilter.GaussianBlur(s * .03))
        big.paste(Image.new("RGBA", (s, s), (0, 0, 0, 255)), (0, 0), sh)
        # 渐变球
        yy, xx = np.mgrid[0:s, 0:s]
        rr = np.sqrt((xx - s * .42) ** 2 + (yy - s * .38) ** 2) / (s * .45)
        shade = np.clip(1.15 - .55 * rr, .45, 1.15)
        ball = np.clip(np.array(col)[None, None, :] * shade[..., None], 0, 255)
        inside = ((xx - s * .5) ** 2 + (yy - s * .45) ** 2) < (s * .32) ** 2
        rgba = np.dstack([ball, inside * 255]).astype(np.uint8)
        ballim = Image.fromarray(rgba, "RGBA")
        big.alpha_composite(ballim)
        ic, x0, y0 = paste_icon(B, big, cx, cy, 220)
        record("soft", f"{i + 1:02d}", f"ball-{i + 1:02d}", ic, x0, y0)
    B.save(os.path.join(out, "sheet-soft-3x3-shifted.png"))

    # ---------- C：2×2 透明背景（有的模型能直接出透明图） ----------
    # 保持既有 paste 行为不变；透明图本身的各格直接作为真值（避免 paste 到透明底的二次 alpha 乘算差）
    C = Image.new("RGBA", (800, 800), (0, 0, 0, 0))
    for i, kind in enumerate(["check", "house", "star", "envelope"]):
        r, c = divmod(i, 2)
        _, x0, y0 = paste_icon(C, line_icon(kind, 260 * K), (c + .5) * 400, (r + .5) * 400, 260)
        record("transparent", f"{i + 1:02d}", kind, C.crop((x0, y0, x0 + 260, y0 + 260)), x0, y0)
    C.save(os.path.join(out, "sheet-transparent-2x2.png"))

    # ---------- D：2×2 细线风格（线宽约占图形实占宽的 1/25，含封闭镂空），用 alpha_composite 合成 ----------
    D_rgba = grey_bg(800, 800, seed=3).convert("RGBA")
    thin_plan = [("check", 0.70), ("magnifier", 0.69), ("gear", 0.66), ("square", 0.60)]
    for i, (kind, span) in enumerate(thin_plan):
        r, c = divmod(i, 2)
        size = 220
        s = size * K
        w = max(8, round(span * s / 25))
        big = line_icon(kind, s, color=INK, w=w)
        ic, x0, y0 = paste_icon(D_rgba, big, (c + .5) * 400, (r + .5) * 400, size, composite=True)
        record("thin", f"{i + 1:02d}", kind, ic, x0, y0)
    D_rgba.convert("RGB").save(os.path.join(out, "sheet-thin-2x2.png"))

    if args.truth:
        with open(os.path.join(out, "truth.json"), "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, ensure_ascii=False, indent=2)
    print("ok")


if __name__ == "__main__":
    main()

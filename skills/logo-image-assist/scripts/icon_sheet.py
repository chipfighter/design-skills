#!/usr/bin/env python3
"""把一张宫格图标合集图切成单个透明 PNG，并检查整套是不是一致。

用法：
  py -3.12 icon_sheet.py raw/a-1.png --out cut/a                         # 4×4，16 个
  py -3.12 icon_sheet.py raw/a-1.png --out cut/a --grid 3                # 3×3（--grid 2x3 是 2 行 3 列）
  py -3.12 icon_sheet.py raw/a-1.png --out cut/a --count 13 --names "首页,搜索,…"
  py -3.12 icon_sheet.py raw/a-1.png --out cut/a --palette "#1A73E8,#0B2545"   # 查是不是只用了锁定的颜色
输出：
  <out>/01-首页.png …   透明 PNG，默认 512×512，图标占画布 80%（--size、--live）
  <out>/qa.png          先看这张：原图上的切线、整套在亮底和暗底上、每个图标在品红底上和 48/24px 实际大小、自动提示
  <out>/report.json     每个图标的测量值和提示
做法：
  - 背景色默认自动认（画面里最多的颜色），也可以 --bg 指定。原图本来就是透明背景的，直接用它的透明度。
  - 和背景色差得越少越透明（--soft 下限,上限），所以图标内部露出背景的镂空（放大镜镜片、齿轮中心）也会抠掉。
    代价：图标里和背景色接近的颜色也会被抠淡，所以背景色要选离图标所有颜色都远的。
  - 切格：能找到整齐的空白缝就沿缝切，找不到就等分；每格向外多取 6%，兜住画偏的图标。
  - 每格只留中间那个图标和它自己的零件；相邻格伸过来的碎片丢掉，写进提示。
  - 整套的比较（大小、粗细、半透明多少）跟这一张里的中位数比，4 个以上才比。
"""
import argparse
import json
import os
import re
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import cjk_font  # noqa: E402

LIGHT, DARK, MAGENTA = (244, 244, 241), (28, 28, 30), (255, 0, 255)
RED = (205, 30, 50)


def parse_grid(s):
    s = s.lower().replace("×", "x")
    if "x" in s:
        r, c = s.split("x")
        return int(r), int(c)
    return int(s), int(s)


def parse_hex(h):
    h = h.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        sys.exit(f"颜色写法不对：{h}（要 #RRGGBB）")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32)


def hexs(c):
    return "#%02X%02X%02X" % tuple(int(round(v)) for v in c)


def estimate_bg(rgb):
    """画面里占面积最多的颜色（先粗分成 16 级找最多的那一档，再取这一档的平均值）。"""
    small = rgb[::4, ::4].reshape(-1, 3)
    q = (small // 16).astype(np.int32)
    keys = q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2]
    k = np.bincount(keys).argmax()
    return small[keys == k].mean(0)


def bg_dist(rgb, bg):
    return np.sqrt(((rgb - bg) ** 2).sum(-1))


def key_alpha(rgb, bg, t0, t1):
    return np.clip((bg_dist(rgb, bg) - t0) / (t1 - t0), 0, 1)


def pool_any(mask, f):
    h, w = mask.shape
    H, W = -(-h // f), -(-w // f)
    pad = np.zeros((H * f, W * f), bool)
    pad[:h, :w] = mask
    return pad.reshape(H, f, W, f).any(axis=(1, 3))


def unpool(small, f, shape):
    return np.repeat(np.repeat(small, f, 0), f, 1)[:shape[0], :shape[1]]


def fill_enclosed(a, d, t0, t1, f):
    """图标内部和背景色接近、但又不是纯背景的一片（立体图标的暗部、灰色零件）按不透明处理；
    镂空里露出的是纯背景色，照样抠掉。判断方法：把“接近背景色”的像素连成片，一片里几乎没有纯背景色的，算图标自己的颜色。"""
    walls = pool_any(d >= t1, f)
    lab, comps, _ = components(~walls, 1)
    pure = pool_any(d <= t0, f)
    solid = np.zeros_like(walls)
    for c in comps:
        region = lab == c["id"]
        if pure[region].mean() < 0.2:
            solid |= region
    if not solid.any():
        return a, 0
    sel = unpool(solid, f, a.shape) & (d > t0)
    out = a.copy()
    out[sel] = 1
    return out, int(sel.sum())


def find_cuts(counts, n, min_px):
    """沿空白缝切：counts 是每一列（或每一行）的内容像素数。缝的数量刚好是 n-1、切出来的格子大小差不多时才用。"""
    length = len(counts)
    empty = counts < min_px
    runs, s = [], None
    for i, e in enumerate(empty.tolist()):
        if e and s is None:
            s = i
        if not e and s is not None:
            runs.append((s, i))
            s = None
    inner = [r for r in runs if r[0] > 0]   # 碰到末端的那段（s 没收尾）本来就没加进来
    if len(inner) < n - 1:
        return None
    if len(inner) > n - 1:
        by_w = sorted(inner, key=lambda r: r[1] - r[0], reverse=True)
        chosen, rest = by_w[:n - 1], by_w[n - 1:]
        if (rest[0][1] - rest[0][0]) * 2 > chosen[-1][1] - chosen[-1][0]:
            return None   # 宽缝和窄缝分不开（图标内部的空隙也很宽），不冒险
        inner = sorted(chosen)
    widths = [b - a for a, b in inner]
    if n > 2 and min(widths) < 0.4 * max(widths):
        return None   # 有一条缝特别窄：多半是真正的缝被伸出格子的东西挡住了，找到的是假缝
    cuts = [0] + [(a + b) // 2 for a, b in inner] + [length]
    sizes, exp = np.diff(cuts), length / n
    if sizes.min() < 0.6 * exp or sizes.max() > 1.5 * exp:
        return None
    return cuts


def components(mask, f):
    """把遮罩缩小 f 倍（一块里有一个像素就算有），再找连在一起的块。图标之间的缝很宽，缩小后照样分得开。"""
    small = pool_any(mask, f) if f > 1 else mask
    H, W = small.shape
    grid = small.tolist()
    lab = np.zeros((H, W), np.int32)
    seen = [[False] * W for _ in range(H)]
    comps = []
    for y, x in zip(*[a.tolist() for a in np.nonzero(small)]):
        if seen[y][x]:
            continue
        n = len(comps) + 1
        seen[y][x] = True
        stack, pts = [(y, x)], []
        while stack:
            cy, cx = stack.pop()
            pts.append((cy, cx))
            for ny in (cy - 1, cy, cy + 1):
                if 0 <= ny < H:
                    row, srow = grid[ny], seen[ny]
                    for nx in (cx - 1, cx, cx + 1):
                        if 0 <= nx < W and row[nx] and not srow[nx]:
                            srow[nx] = True
                            stack.append((ny, nx))
        ys = [p[0] for p in pts]
        xs = [p[1] for p in pts]
        lab[ys, xs] = n
        comps.append({"id": n, "area": len(pts), "box": (min(xs), min(ys), max(xs) + 1, max(ys) + 1),
                      "cx": sum(xs) / len(xs), "cy": sum(ys) / len(ys)})
    return lab, comps, (H, W)


def box_gap(a, b):
    dx = max(0, b[0] - a[2], a[0] - b[2])
    dy = max(0, b[1] - a[3], a[1] - b[3])
    return max(dx, dy)


def cut_cell(rgb, alpha_src, cell, ex, bg_global, t0, t1):
    """处理一格：抠背景、去掉相邻格的碎片，返回裁好的 RGBA 和提示。"""
    H0, W0 = rgb.shape[:2]
    cx0, cy0, cx1, cy1 = cell
    x0, y0 = max(0, cx0 - ex), max(0, cy0 - ex)
    x1, y1 = min(W0, cx1 + ex), min(H0, cy1 + ex)
    sub = rgb[y0:y1, x0:x1]
    notes, info = [], {}
    if alpha_src is None:
        # 每格先看自己四周的背景色，和整张的差得不多就用自己的（背景有轻微渐变时更准）
        ring = np.concatenate([sub[:3].reshape(-1, 3), sub[-3:].reshape(-1, 3), sub[:, :3].reshape(-1, 3), sub[:, -3:].reshape(-1, 3)])
        local = np.median(ring, 0)
        bg = local if np.abs(local - bg_global).max() < 24 else bg_global
        info["bg"] = hexs(bg)
        d = bg_dist(sub, bg)
        a = np.clip((d - t0) / (t1 - t0), 0, 1)
    else:
        a = alpha_src[y0:y1, x0:x1]
        fg = sub
    f = max(1, -(-max(x1 - x0, y1 - y0) // 200))
    if alpha_src is None:
        a, filled = fill_enclosed(a, d, t0, t1, f)
        if filled:
            info["filled_px"] = filled
        with np.errstate(divide="ignore", invalid="ignore"):
            fg = (sub - (1 - a)[..., None] * bg) / np.maximum(a, 1e-3)[..., None]
        fg = np.clip(np.nan_to_num(fg), 0, 255)
    lab, comps, (H, W) = components(a > 0.5, f)
    noise = max(2, int(0.0004 * H * W))
    real = [c for c in comps if c["area"] >= noise]
    if not real:
        if alpha_src is None:
            cy0_, cx0_ = cy0 - y0, cx0 - x0
            core = d[cy0_ + (cy1 - cy0) // 4: cy0_ + 3 * (cy1 - cy0) // 4, cx0_ + (cx1 - cx0) // 4: cx0_ + 3 * (cx1 - cx0) // 4]
            if (core > 0.6 * t0).mean() > 0.02:
                return None, ["这一格有和背景色很接近的东西，被当成背景整个抠掉了：图标颜色离背景太近，换一个背景色重新出图"], info
        return None, ["这一格是空的"], info
    # 格子本身（不含外扩）在缩小图里的位置
    ux0, uy0, ux1, uy1 = (cx0 - x0) / f, (cy0 - y0) / f, (cx1 - x0) / f, (cy1 - y0) / f
    cs = max(ux1 - ux0, uy1 - uy0)
    mx0, my0 = ux0 + 0.25 * (ux1 - ux0), uy0 + 0.25 * (uy1 - uy0)
    mx1, my1 = ux0 + 0.75 * (ux1 - ux0), uy0 + 0.75 * (uy1 - uy0)
    central = [c for c in real if c["box"][0] < mx1 and c["box"][2] > mx0 and c["box"][1] < my1 and c["box"][3] > my0]
    main = max(central or real, key=lambda c: c["area"])
    if not central:
        notes.append("格子中间没有东西，取了最大的一块：图标可能画偏了，或者格子划错了，看 qa.png 左上的切线")

    def touches(c):
        b = c["box"]
        return b[0] == 0 or b[1] == 0 or b[2] == W or b[3] == H

    def belongs(c):
        return ux0 <= c["cx"] < ux1 and uy0 <= c["cy"] < uy1

    keep, dropped = [main["id"]], []
    for c in real:
        if c is main:
            continue
        if belongs(c) and (not touches(c) or box_gap(c["box"], main["box"]) <= 0.05 * cs):
            keep.append(c["id"])
        else:
            dropped.append(c)
    if any(touches(c) for c in real if c["id"] in keep):
        notes.append("图标（或它的零件）碰到了格子边：可能被切掉一块、带进了相邻格的东西，或者格子划错了")
    if dropped:
        share = sum(c["area"] for c in dropped) / main["area"]
        notes.append(f"丢掉了 {len(dropped)} 块碎片（面积约为图标的 {share:.0%}，多半是相邻格伸过来的），在品红底上确认没丢错")
    keep_full = unpool(np.isin(lab, keep), f, (y1 - y0, x1 - x0))
    keep_full = np.asarray(Image.fromarray((keep_full * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * f + 1))) > 0
    a = a * keep_full
    ys, xs = np.nonzero(a > 0.03)
    bx0, by0, bx1, by1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    out = np.dstack([fg[by0:by1, bx0:bx1], a[by0:by1, bx0:bx1] * 255]).round().astype(np.uint8)
    info["bbox"] = [int(x0 + bx0), int(y0 + by0), int(x0 + bx1), int(y0 + by1)]
    info["dropped"] = len(dropped)
    return Image.fromarray(out, "RGBA"), notes, info


def measure(icon, palette):
    arr = np.asarray(icon)
    al = arr[..., 3]
    m = al > 127
    area = int(m.sum())
    er = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3))) > 127
    perim = area - int(er.sum())
    ys, xs = np.nonzero(m)
    box = (xs.max() - xs.min() + 1, ys.max() - ys.min() + 1) if area else (0, 0)
    vis = al > 38
    res = {
        "stroke_px": round(2 * area / perim, 1) if perim else 0.0,   # 面积 ÷ 半周长：线性图标约等于线宽
        "fill": round(area / (box[0] * box[1]), 2) if area else 0.0,
        "semi": round(float(((al > 38) & (al < 217)).sum() / max(1, vis.sum())), 3),
    }
    if palette is not None:
        px = arr[al > 230][:, :3].astype(np.float32)
        if len(px):
            d = np.sqrt(((px[:, None, :] - palette[None, :, :]) ** 2).sum(-1)).min(1)
            res["palette_match"] = round(float((d <= 48).mean()), 3)
    return res


def luminance(c):
    v = np.asarray(c, np.float64) / 255
    v = np.where(v <= 0.03928, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def contrast(a, b):
    x, y = luminance(a), luminance(b)
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)


def main_color(icons):
    """整套用得最多的颜色（按不透明像素数），一般就是主体的线或面。"""
    px = np.concatenate([np.asarray(ic)[np.asarray(ic)[..., 3] > 230][:, :3] for ic in icons])
    if not len(px):
        return None
    q = (px // 16).astype(np.int32)
    keys = q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2]
    return px[keys == np.bincount(keys).argmax()].mean(0)


def place(icon, s, size):
    w, h = icon.size
    nw, nh = max(1, round(w * s)), max(1, round(h * s))
    small = icon.convert("RGBa").resize((nw, nh), Image.LANCZOS).convert("RGBA")
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.alpha_composite(small, ((size - nw) // 2, (size - nh) // 2))
    return canvas


def on(bg, icon, px):
    tile = Image.new("RGB", (px, px), bg)
    tile.paste(icon.resize((px, px), Image.LANCZOS), (0, 0), icon.resize((px, px), Image.LANCZOS))
    return tile


def wrap(draw, text, font, width):
    lines, cur = [], ""
    for ch in text:
        if draw.textlength(cur + ch, font=font) > width and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def make_qa(path, sheet, cuts_x, cuts_y, items, summary, out):
    W = 1600
    f_title, f_text, f_small = cjk_font(26), cjk_font(17), cjk_font(14)
    # 原图缩略 + 切线
    sw = 640
    sc = sw / sheet.width
    thumb = sheet.convert("RGB").resize((sw, round(sheet.height * sc)), Image.LANCZOS)
    d = ImageDraw.Draw(thumb)
    for x in cuts_x[1:-1]:
        d.line((x * sc, 0, x * sc, thumb.height), fill=RED, width=2)
    for y in cuts_y[1:-1]:
        d.line((0, y * sc, thumb.width, y * sc), fill=RED, width=2)
    for it in items:
        cx0, cy0 = it["cell"][0], it["cell"][1]
        d.text((cx0 * sc + 4, cy0 * sc + 2), it["id"], fill=RED, font=f_small)
    # 整套：亮底和暗底
    icons = [it for it in items if it.get("img")]
    per_row, cell = 6, 104
    rows = -(-len(icons) // per_row) if icons else 1
    panel_w, panel_h = per_row * cell + 24, rows * (cell + 22) + 24

    def panel(bg, fg):
        p = Image.new("RGB", (panel_w, panel_h), bg)
        pd = ImageDraw.Draw(p)
        for i, it in enumerate(icons):
            x, y = 12 + (i % per_row) * cell, 12 + (i // per_row) * (cell + 22)
            ic = it["img"].resize((88, 88), Image.LANCZOS)
            p.paste(ic, (x + 8, y), ic)
            pd.text((x + 8, y + 90), it["id"] + (" " + it["name"] if it["name"] else ""), fill=fg, font=f_small)
        return p

    light, dark = panel(LIGHT, (80, 80, 80)), panel(DARK, (200, 200, 200))
    # 逐个
    tw, th_base = 380, 196
    tiles = []
    for it in items:
        lines = it["flags"] or ["没有提示"]
        meta = ""
        if it.get("m"):
            r = it["m"].get("stroke_ratio")
            meta = f"粗细≈{it['m']['stroke_px']}px{f'(1/{r})' if r else ''}  填充{it['m']['fill']:.0%}  半透明{it['m']['semi']:.0%}"
        if it.get("m") and "palette_match" in it["m"]:
            meta += f"  在色板里{it['m']['palette_match']:.0%}"
        probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
        wrapped = [ln for t in lines for ln in wrap(probe, t, f_small, tw - 24)]
        t = Image.new("RGB", (tw, th_base + 18 * len(wrapped)), (255, 255, 255))
        td = ImageDraw.Draw(t)
        td.text((10, 6), it["id"] + ("  " + it["name"] if it["name"] else ""), fill=(30, 30, 30), font=f_text)
        if it.get("img"):
            t.paste(on(MAGENTA, it["img"], 136), (10, 32))
            for j, (bg, px) in enumerate([(LIGHT, 48), (DARK, 48), (LIGHT, 24), (DARK, 24)]):
                x = 160 + (j % 2) * 60
                y = 32 + (j // 2) * 62
                t.paste(on(bg, it["img"], px), (x + (48 - px) // 2, y + (48 - px) // 2))
            td.text((290, 40), "48px", fill=(120, 120, 120), font=f_small)
            td.text((290, 100), "24px", fill=(120, 120, 120), font=f_small)
            td.text((10, 172), meta, fill=(90, 90, 90), font=f_small)
        y = th_base - 4
        for ln in wrapped:
            td.text((12, y), ln, fill=RED if it["flags"] else (60, 140, 70), font=f_small)
            y += 18
        tiles.append(t)
    cols = 4
    grid_rows = [tiles[i:i + cols] for i in range(0, len(tiles), cols)]
    grid_h = sum(max(t.height for t in r) + 12 for r in grid_rows)
    head_h = 60 + 22 * len(summary)
    top_h = max(thumb.height, light.height + dark.height + 40) + 40
    canvas = Image.new("RGB", (W, head_h + top_h + 50 + grid_h + 20), (232, 232, 228))
    cd = ImageDraw.Draw(canvas)
    cd.text((20, 14), f"图标切图检查：{os.path.basename(path)}", fill=(20, 20, 20), font=f_title)
    for i, s in enumerate(summary):
        cd.text((20, 54 + 22 * i), s, fill=(60, 60, 60), font=f_text)
    y = head_h
    cd.text((20, y), "原图和切线", fill=(40, 40, 40), font=f_text)
    canvas.paste(thumb, (20, y + 26))
    cd.text((700, y), "整套 · 亮底 / 暗底（大小、粗细、细节多少是不是一致）", fill=(40, 40, 40), font=f_text)
    canvas.paste(light, (700, y + 26))
    canvas.paste(dark, (700, y + 26 + light.height + 10))
    y += top_h
    cd.text((20, y), "逐个检查：品红底上看有没有相邻格的碎片、残留的背景色；右边是 48px 和 24px 实际大小", fill=(40, 40, 40), font=f_text)
    y += 30
    for r in grid_rows:
        for j, t in enumerate(r):
            canvas.paste(t, (20 + j * (tw + 12), y))
        y += max(t.height for t in r) + 12
    canvas.save(out)


def main():
    ap = argparse.ArgumentParser(description="把宫格图标合集图切成透明 PNG，并检查整套一致性")
    ap.add_argument("image")
    ap.add_argument("--out", required=True, help="输出文件夹")
    ap.add_argument("--grid", default="4", help="几行几列：4 表示 4×4，2x3 表示 2 行 3 列（默认 4）")
    ap.add_argument("--count", type=int, help="只有前 N 格画了图标（按行、从左到右），其余格应该是空的")
    ap.add_argument("--names", help="图标名字，按格子顺序，用逗号隔开；会用在文件名里")
    ap.add_argument("--palette", help="锁定的颜色，逗号隔开，例如 \"#1A73E8,#0B2545\"；扁平和线性风格才有意义")
    ap.add_argument("--bg", default="auto", help="背景色，默认自动认；例如 #808080")
    ap.add_argument("--soft", default="20,70", help="和背景的颜色距离多少开始不透明、多少完全不透明（RGB 距离，默认 20,70）")
    ap.add_argument("--size", type=int, default=512, help="输出画布边长（默认 512）")
    ap.add_argument("--live", type=float, default=0.8, help="图标占画布的比例（默认 0.8）")
    ap.add_argument("--scale", choices=["shared", "each"], default="shared",
                    help="shared：整套用同一个缩放，保留生成时的相对大小（默认）；each：每个单独撑满")
    ap.add_argument("--crop", help="先裁剪：x0,y0,x1,y1（原图像素）")
    a = ap.parse_args()

    rows, cols = parse_grid(a.grid)
    total = rows * cols
    count = min(a.count or total, total)
    names = [n.strip() for n in re.split(r"[,，]", a.names)] if a.names else []
    t0, t1 = (float(v) for v in a.soft.split(","))
    palette = np.stack([parse_hex(h) for h in a.palette.split(",")]) if a.palette else None

    im = Image.open(a.image)
    if a.crop:
        im = im.crop(tuple(int(v) for v in a.crop.split(",")))
    rgba = np.asarray(im.convert("RGBA")).astype(np.float32)
    rgb = rgba[..., :3]
    H0, W0 = rgb.shape[:2]
    summary = []
    alpha_src, bg = None, None
    if rgba[..., 3].min() < 250 and (rgba[..., 3] < 20).mean() > 0.2:
        alpha_src = rgba[..., 3] / 255
        summary.append("原图是透明背景，直接用它的透明度，不抠背景")
        detect = alpha_src > 0.5
    else:
        bg = parse_hex(a.bg) if a.bg != "auto" else estimate_bg(rgb)
        summary.append(f"背景色 {hexs(bg)}（{'指定' if a.bg != 'auto' else '自动认出'}），和它差 {t0:g} 以内完全透明，差 {t1:g} 以上完全不透明")
        if palette is not None:
            near = [hexs(c) for c in palette if np.abs(c - bg).max() < t1]
            if near:
                summary.append(f"注意：色板里的 {', '.join(near)} 离背景色太近，用到它的地方会被抠淡；换一个背景色重新出图")
        detect = key_alpha(rgb, bg, t0, t1) > 0.5

    cuts_x = find_cuts(detect.sum(0), cols, max(2, 0.002 * H0))
    cuts_y = find_cuts(detect.sum(1), rows, max(2, 0.002 * W0))
    how = []
    if cuts_x is None:
        cuts_x = [round(i * W0 / cols) for i in range(cols + 1)]
        how.append("列等分")
    else:
        how.append("列沿空白缝切")
    if cuts_y is None:
        cuts_y = [round(i * H0 / rows) for i in range(rows + 1)]
        how.append("行等分")
    else:
        how.append("行沿空白缝切")
    summary.append(f"{rows} 行 × {cols} 列（{'，'.join(how)}），处理前 {count} 格")

    os.makedirs(a.out, exist_ok=True)
    items = []
    for r in range(rows):
        for c in range(cols):
            i = r * cols + c
            cell = (cuts_x[c], cuts_y[r], cuts_x[c + 1], cuts_y[r + 1])
            ex = round(0.06 * max(cell[2] - cell[0], cell[3] - cell[1]))
            name = names[i] if i < len(names) else ""
            it = {"id": f"{i + 1:02d}", "name": name, "cell": list(cell), "flags": []}
            img, notes, info = cut_cell(rgb, alpha_src, cell, ex, bg, t0, t1)
            if i >= count:
                if img is not None:
                    it["flags"].append("这一格应该是空的，却画了东西（没有导出）")
                    items.append(it)
                continue
            it["flags"] += [n for n in notes if n != "这一格是空的"]
            if img is None and "这一格是空的" in notes:
                it["flags"].append("这一格是空的：模型可能少画了一个，或者排版和格子对不上")
            it.update(info)
            it["raw"] = img
            items.append(it)

    found = [it for it in items if it.get("raw") is not None]
    if not found:
        sys.exit("一个图标都没切出来：检查 --grid、--bg，或者先看原图")
    sides = [max(it["raw"].size) for it in found]
    live = a.size * a.live
    med = float(np.median(sides))
    for it, side in zip(found, sides):
        s = live / (med if a.scale == "shared" else side)
        it["clamped"] = side * s > 0.96 * a.size   # 太大放不进画布，单独缩小了（大小的提示里会说）
        if it["clamped"]:
            s = 0.96 * a.size / side
        it["img"] = place(it["raw"], s, a.size)
        it["size_ratio"] = round(side / med, 2)
        it["m"] = measure(it["img"], palette)

    if len(found) >= 4:
        ms = np.median([it["m"]["stroke_px"] for it in found])
        msemi = np.median([it["m"]["semi"] for it in found])
        for it in found:
            m = it["m"]
            if a.scale == "shared" and not 0.75 <= it["size_ratio"] <= 1.33:
                it["flags"].append(f"大小是整套中位数的 {it['size_ratio']:.0%}{'（已单独缩小才放进画布）' if it['clamped'] else ''}"
                                   "：重画，或者确认是形状本身扁长，再改用 --scale each")
            if ms and not 0.7 <= m["stroke_px"] / ms <= 1.43:
                more = m["stroke_px"] > ms
                it["flags"].append(f"粗细估计 {m['stroke_px']}px，整套中位数 {ms:g}px：线比别的{'粗' if more else '细'}，"
                                   f"或者{'多了' if more else '少了'}一块填色")
            if m["semi"] > max(0.15, 1.8 * msemi):
                it["flags"].append(f"半透明的像素多（{m['semi']:.0%}）：图标颜色可能和背景太近被抠淡了，或者带着柔和投影")
    for it in found:
        if "palette_match" in it["m"] and it["m"]["palette_match"] < 0.75:
            it["flags"].append(f"只有 {it['m']['palette_match']:.0%} 的颜色在锁定色板里")
        if it["m"]["stroke_px"]:
            it["m"]["stroke_ratio"] = round(live / it["m"]["stroke_px"])   # 线宽约是图标宽的 1/N，和规范里写的比
    mc = main_color([it["img"] for it in found])
    if mc is not None:
        cl, cd = contrast(mc, LIGHT), contrast(mc, DARK)
        note = f"整套主体颜色约 {hexs(mc)}：放在亮底上对比度 {cl:.1f}:1，暗底上 {cd:.1f}:1"
        low = [n for n, c in (("亮底", cl), ("暗底", cd)) if c < 3]
        if low:
            note += f"（{'、'.join(low)}上不到 3:1，看不清；要用在{'、'.join(low)}的界面，另做一版颜色）"
        summary.append(note)

    def safe(s):
        return re.sub(r'[\\/:*?"<>|\s]+', "_", s).strip("_")

    for it in found:
        it["file"] = f"{it['id']}-{safe(it['name'])}.png" if it["name"] else f"{it['id']}.png"
        it["img"].save(os.path.join(a.out, it["file"]))

    flagged = [it for it in items if it["flags"]]
    summary.append(f"导出 {len(found)} 个；有提示的 {len(flagged)} 个。提示是线索，最后以眼睛看为准")
    qa = os.path.join(a.out, "qa.png")
    make_qa(a.image, im, cuts_x, cuts_y, items, summary, qa)
    report = {"source": os.path.abspath(a.image), "grid": [rows, cols], "count": count,
              "background": hexs(bg) if bg is not None else "transparent", "summary": summary,
              "icons": [{k: v for k, v in it.items() if k not in ("img", "raw")} for it in items]}
    with open(os.path.join(a.out, "report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o))

    for s in summary:
        print(s)
    for it in items:
        label = it["id"] + (" " + it["name"] if it["name"] else "")
        print(f"  {label}：{'；'.join(it['flags']) if it['flags'] else '没有提示'}")
    print(f"先看：{qa}")


if __name__ == "__main__":
    main()

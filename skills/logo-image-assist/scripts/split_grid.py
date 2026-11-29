#!/usr/bin/env python3
"""把生图得到的合集图（一张图里排了很多个方案）切成单个方案。

用法：
  py -3.12 split_grid.py raw/d1-1.png --out picks/d1                 # 先这样自动切
  py -3.12 split_grid.py raw/d1-1.png --out picks/d1 --rows 4 --cols 3   # 自动切的行列数不对，再告诉它大概几行几列
  py -3.12 split_grid.py raw/d1-1.png --out picks/d1 --rows 4 --cols 3 --equal   # 还不行就等分
  py -3.12 split_grid.py raw/d1-1.png --out picks/d1 --crop 130,140,1530,2130    # 先裁掉画面外的部分
输出：
  <out>/01.png, 02.png ...   每个方案一张（按行、从左到右编号，含方案下面的名字）
  <out>/index.png            原图上画好框和编号，先看这张
  <out>/cells.json           每格在原图里的位置
会自动处理：格子之间的分隔线和边框、整张纸或外框（按画面里最多的颜色认底色）、最上面的一行标题。
模型经常不按要求的行列数排，所以先不带 --rows/--cols 自动切，切完看行数对不对。
"""
import argparse
import json
import os
import re
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont


def load_rgb(path):
    im = Image.open(path)
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        im = bg
    return im.convert("RGB")


def background_color(im):
    """画面里占面积最多的颜色。比取四边的颜色可靠：图外有一圈黑框或灰色桌面时也能认出纸的颜色。"""
    small = im.resize((max(1, im.width // 8), max(1, im.height // 8)))
    q = small.point(lambda p: p // 16 * 16 + 8)
    return max(q.getcolors(maxcolors=1 << 20))[1]


def content_mask(im, tol):
    bg = Image.new("RGB", im.size, background_color(im))
    r, g, b = ImageChops.difference(im, bg).split()
    d = ImageChops.lighter(ImageChops.lighter(r, g), b)
    m = d.point(lambda p: 255 if p > tol else 0)
    return m.filter(ImageFilter.MedianFilter(3))


def remove_lines(mask, ratio=0.6, grow=2):
    """横跨大半个画面的行和列不是方案，而是分隔线、边框或者纸外的区域，清掉。"""
    w, h = mask.size
    rows = [y for y in range(h) if mask.crop((0, y, w, y + 1)).histogram()[255] > ratio * w]
    cols = [x for x in range(w) if mask.crop((x, 0, x + 1, h)).histogram()[255] > ratio * h]
    d = ImageDraw.Draw(mask)
    for y in rows:
        d.rectangle((0, y - grow, w, y + grow), fill=0)
    for x in cols:
        d.rectangle((x - grow, 0, x + grow, h), fill=0)
    return len(rows), len(cols)


def remove_thin_lines(mask, min_len=0.15, max_thick=0.008):
    """清掉细而长的线：格子之间的分隔线、每格自己的边框。
    一条线 = 连续长度超过画面 min_len、粗细不超过画面 max_thick 的一段。方案本身很少有这么长又这么细的部分。"""
    found = 0
    for flip in (False, True):
        m = mask.transpose(Image.Transpose.TRANSPOSE) if flip else mask
        w, h = m.size
        pat = re.compile(rb"\xff{%d,}" % max(20, int(min_len * w)))
        thick = max(6, int(max_thick * h))
        data = m.tobytes()
        hits = {}
        for y in range(h):
            r = [(x.start(), x.end()) for x in pat.finditer(data[y * w:(y + 1) * w])]
            if r:
                hits[y] = r
        groups = []
        for y in sorted(hits):
            if groups and y - groups[-1][-1] <= 1:
                groups[-1].append(y)
            else:
                groups.append([y])
        d = ImageDraw.Draw(m)
        for g in groups:
            if len(g) > thick:
                continue  # 太粗，是形状不是线
            found += 1
            for y in range(g[0] - 2, g[-1] + 3):
                for x0, x1 in hits.get(min(max(y, g[0]), g[-1]), []):
                    d.line((x0 - 2, y, x1 + 1, y), fill=0)
        if flip:
            mask.paste(m.transpose(Image.Transpose.TRANSPOSE))
    return found


def row_profile(mask, y0, y1):
    """这一行有没有内容。只有几个像素的（断开的分隔线残段、噪点）不算，免得把相邻两行连在一起。"""
    w = mask.width
    need = max(4, int(0.004 * w))
    return [mask.crop((0, y, w, y + 1)).histogram()[255] >= need for y in range(y0, y1)]


def col_profile(mask, y0, y1):
    need = max(4, int(0.004 * (y1 - y0)))
    return [mask.crop((x, y0, x + 1, y1)).histogram()[255] >= need for x in range(mask.width)]


def runs(profile):
    out, s = [], None
    for i, v in enumerate(profile):
        if v and s is None:
            s = i
        if not v and s is not None:
            out.append([s, i])
            s = None
    if s is not None:
        out.append([s, len(profile)])
    return out


def merge_by_gap(rs, thresh):
    if not rs:
        return rs
    out = [rs[0][:]]
    for a, b in rs[1:]:
        if a - out[-1][1] < thresh:
            out[-1][1] = b
        else:
            out.append([a, b])
    return out


def split_axis(profile, min_gap, expected=None):
    rs = runs(profile)
    if len(rs) <= 1:
        return rs
    gaps = [rs[i + 1][0] - rs[i][1] for i in range(len(rs) - 1)]
    if expected and expected > 1 and len(gaps) >= expected - 1:
        largest = sorted(gaps, reverse=True)[: expected - 1]
        return merge_by_gap(rs, min(largest))
    # 没给数量：格子之间的缝明显比字母间、笔画间的缝大，取最大缝的一半作为分界
    return merge_by_gap(rs, max(min_gap, 0.5 * max(gaps)))


def absorb_small(bs, ratio, drop_leading=False):
    """特别窄的一条：在最前面的是标题，丢掉；其余的（通常是方案下面的名字）并到离它更近的一条里。"""
    dropped = 0
    if len(bs) < 3:
        return bs, dropped
    bs = [b[:] for b in bs]
    while len(bs) > 1:
        sizes = sorted(b - a for a, b in bs)
        med = sizes[len(sizes) // 2]
        idx = next((i for i, (a, b) in enumerate(bs) if b - a < ratio * med), None)
        if idx is None:
            break
        if idx == 0 and drop_leading:
            del bs[0]
            dropped += 1
            continue
        gp = bs[idx][0] - bs[idx - 1][1] if idx > 0 else float("inf")
        gn = bs[idx + 1][0] - bs[idx][1] if idx < len(bs) - 1 else float("inf")
        j = idx - 1 if gp <= gn else idx + 1
        lo, hi = min(bs[idx][0], bs[j][0]), max(bs[idx][1], bs[j][1])
        k = min(idx, j)
        bs[k] = [lo, hi]
        del bs[max(idx, j)]
    return bs, dropped


def detect(mask, rows, cols, open_px=5):
    w, h = mask.size
    min_area = 0.0005 * w * h
    # 判断分界时先抹掉比 open_px 还细的东西（虚线残段、细字说明），裁图时仍按原来的内容算边界
    pm = mask.filter(ImageFilter.MinFilter(open_px)).filter(ImageFilter.MaxFilter(open_px)) if open_px > 1 else mask
    row_bands, dropped = absorb_small(split_axis(row_profile(pm, 0, h), max(8, h // 100), rows), 0.35, True)
    grid = []
    for y0, y1 in row_bands:
        col_bands, _ = absorb_small(split_axis(col_profile(pm, y0, y1), max(12, w // 35), cols), 0.2)
        line = []
        for x0, x1 in col_bands:
            box = mask.crop((x0, y0, x1, y1)).getbbox()
            if not box:
                continue
            cell = (x0 + box[0], y0 + box[1], x0 + box[2], y0 + box[3])
            if (cell[2] - cell[0]) * (cell[3] - cell[1]) >= min_area:
                line.append(cell)
        if line:
            grid.append(line)
    return grid, dropped


def equal_grid(w, h, rows, cols, inset):
    grid = []
    for r in range(rows):
        line = []
        for c in range(cols):
            x0, x1 = round(c * w / cols), round((c + 1) * w / cols)
            y0, y1 = round(r * h / rows), round((r + 1) * h / rows)
            line.append((x0 + inset, y0 + inset, x1 - inset, y1 - inset))
        grid.append(line)
    return grid


def draw_index(im, cells, path):
    scale = min(1.0, 1600 / max(im.size))
    idx = im.resize((round(im.width * scale), round(im.height * scale))) if scale < 1 else im.copy()
    d = ImageDraw.Draw(idx)
    size = max(14, round(min(idx.size) / 40))
    try:
        font = ImageFont.load_default(size=size)
    except TypeError:
        font = ImageFont.load_default()
    for i, cell in enumerate(cells, 1):
        box = [round(v * scale) for v in cell]
        d.rectangle(box, outline=(230, 40, 60), width=2)
        label = f"{i:02d}"
        tb = d.textbbox((box[0] + 3, box[1] + 2), label, font=font)
        d.rectangle((tb[0] - 2, tb[1] - 1, tb[2] + 2, tb[3] + 1), fill=(230, 40, 60))
        d.text((box[0] + 3, box[1] + 2), label, fill=(255, 255, 255), font=font)
    idx.save(path)


def main():
    ap = argparse.ArgumentParser(description="把合集图切成单个方案")
    ap.add_argument("image")
    ap.add_argument("--out", required=True, help="输出文件夹")
    ap.add_argument("--rows", type=int, help="大概几行（自动切不对时再给）")
    ap.add_argument("--cols", type=int, help="每行大概几个")
    ap.add_argument("--equal", action="store_true", help="按 --rows/--cols 直接等分")
    ap.add_argument("--inset", type=int, default=0, help="等分时每格向内收的像素，用来去掉边框线")
    ap.add_argument("--crop", help="先裁剪：x0,y0,x1,y1（原图像素），去掉画面外的部分")
    ap.add_argument("--pad", type=int, default=16, help="自动切时每格四周留的像素")
    ap.add_argument("--tol", type=int, default=40, help="和底色差多少算内容（0-255）")
    ap.add_argument("--keep-lines", action="store_true", help="不清除分隔线和边框（方案本身就是细长线条时用）")
    ap.add_argument("--debug", action="store_true", help="保存识别用的黑白图 debug-mask.png，打印行分段")
    ap.add_argument("--open", type=int, default=5,
                    help="判断分界时忽略比这个像素数还细的东西（奇数，默认 5；方案本身是极细线条时调小，1 表示不忽略）")
    a = ap.parse_args()

    im = load_rgb(a.image)
    if a.crop:
        im = im.crop(tuple(int(v) for v in a.crop.split(",")))
    w, h = im.size
    os.makedirs(a.out, exist_ok=True)
    notes = []
    if a.equal:
        if not (a.rows and a.cols):
            sys.exit("--equal 需要同时给 --rows 和 --cols")
        grid, pad = equal_grid(w, h, a.rows, a.cols, a.inset), 0
    else:
        mask = content_mask(im, a.tol)
        if not a.keep_lines:
            nr, nc = remove_lines(mask)
            nt = remove_thin_lines(mask)
            mask = mask.filter(ImageFilter.MedianFilter(3))
            if nr or nc or nt:
                notes.append(f"清掉了横跨画面的 {nr} 行、{nc} 列，以及 {nt} 条分隔线或边框")
        if a.debug:
            mask.save(os.path.join(a.out, "debug-mask.png"))
            rb = split_axis(row_profile(mask, 0, h), max(8, h // 100), a.rows)
            print("debug 行分段（合并前）：", rb)
        grid, dropped = detect(mask, a.rows, a.cols, a.open)
        if dropped:
            notes.append("忽略了最上面的标题")
        pad = a.pad

    cells = [c for line in grid for c in line]
    if not cells:
        sys.exit("没找到任何方案：试试 --crop 裁掉画面外的部分，或者 --equal --rows R --cols C")
    records = []
    for i, (x0, y0, x1, y1) in enumerate(cells, 1):
        box = (max(0, x0 - pad), max(0, y0 - pad), min(w, x1 + pad), min(h, y1 + pad))
        name = f"{i:02d}.png"
        im.crop(box).save(os.path.join(a.out, name))
        records.append({"id": f"{i:02d}", "file": name, "box": list(box)})
    draw_index(im, cells, os.path.join(a.out, "index.png"))
    src = os.path.abspath(a.image)
    if a.crop:
        src_crop = os.path.join(os.path.abspath(a.out), "source-cropped.png")
        im.save(src_crop)
        src = src_crop
    with open(os.path.join(a.out, "cells.json"), "w", encoding="utf-8") as f:
        json.dump({"source": src, "size": [w, h], "cells": records}, f, ensure_ascii=False, indent=2)

    counts = [len(line) for line in grid]
    print(f"切出 {len(cells)} 个，{len(grid)} 行，每行：{counts}")
    for n in notes:
        print("  " + n)
    print(f"总览：{os.path.join(a.out, 'index.png')}")
    body = counts[:-1] if len(counts) > 1 else counts
    if len(set(body)) > 1 or (a.cols and any(c != a.cols for c in body)) or (a.rows and len(grid) != a.rows):
        print("提醒：各行数量不一致，或和给定的行列数不符，可能切错了。先看 index.png；"
              "必要时用 --crop 裁掉画面外的部分，或者 --rows/--cols、--equal。")


if __name__ == "__main__":
    main()

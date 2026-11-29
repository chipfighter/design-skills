#!/usr/bin/env python3
"""把底稿和重建的矢量（先渲染成 PNG）叠在一起看差异。

用法：
  py -3.12 overlay.py draft.png rebuilt.png --out vector/07-overlay.png
颜色：黑 = 两者都有，红 = 只有底稿有，蓝 = 只有重建有。
默认把两张图各自裁到内容边界、缩放到同样大小再叠（--align none 则按原画布叠）。
重叠率只是参考：重建本来就应该比底稿更规整，红蓝差异要看是不是你有意改的。
"""
import argparse

from PIL import Image, ImageChops


def load_mask(path, tol):
    im = Image.open(path)
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        im = bg
    m = im.convert("L").point(lambda p: 255 if p < tol else 0)  # 深色 = 形状
    if m.histogram()[255] > 0.5 * m.width * m.height:  # 深底浅形
        m = m.point(lambda p: 255 - p)
    return m


def fit(m, size, align):
    if align == "bbox":
        box = m.getbbox()
        if box:
            m = m.crop(box)
    sc = size * 0.9 / max(m.size)
    m = m.resize((max(1, round(m.width * sc)), max(1, round(m.height * sc))), Image.LANCZOS)
    m = m.point(lambda p: 255 if p >= 128 else 0)
    canvas = Image.new("L", (size, size), 0)
    canvas.paste(m, ((size - m.width) // 2, (size - m.height) // 2))
    return canvas


def count(m):
    return m.histogram()[255]


def main():
    ap = argparse.ArgumentParser(description="底稿与重建叠图对比")
    ap.add_argument("draft")
    ap.add_argument("rebuilt")
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", type=int, default=800)
    ap.add_argument("--align", choices=["bbox", "none"], default="bbox")
    ap.add_argument("--tol", type=int, default=128, help="灰度低于这个值算形状")
    a = ap.parse_args()

    da = fit(load_mask(a.draft, a.tol), a.size, a.align)
    rb = fit(load_mask(a.rebuilt, a.tol), a.size, a.align)
    both = ImageChops.multiply(da, rb)
    only_d = ImageChops.subtract(da, rb)
    only_r = ImageChops.subtract(rb, da)
    union = count(ImageChops.lighter(da, rb)) or 1

    out = Image.new("RGB", (a.size, a.size), (255, 255, 255))
    out.paste((20, 20, 20), mask=both)
    out.paste((229, 72, 77), mask=only_d)
    out.paste((59, 130, 246), mask=only_r)
    out.save(a.out)
    print(f"已输出：{a.out}")
    print(f"重叠率 {count(both) / union:.1%}；只在底稿里 {count(only_d) / union:.1%}（红），只在重建里 {count(only_r) / union:.1%}（蓝）")


if __name__ == "__main__":
    main()

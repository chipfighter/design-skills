#!/usr/bin/env python3
"""候选对照表：位图候选也能做小尺寸测试。每个候选一格：大图、32px 和 16px 实际大小、放大看像素、暗色底上的样子。

用法：
  py -3.12 review_sheet.py picks/<方向>/<编号>.png picks/<方向>/<编号>.png --labels "A …" "B …" \
      --ref refs/<现有标志>.png --ref-label "现有" --out picks/shortlist.png --save-marks picks/shortlist
说明：
  - 默认去掉方案下面的说明文字和分隔线，把浅灰的纸色统一成白色（--keep-caption 保留原样）。
  - 黑白方案在暗色底上按反白显示；彩色方案保持原色放在暗色底上。
  - --save-marks 把去掉说明文字后的标志存成单独的 PNG，后面描图、上色直接用。
  - --cols 每行几格（默认 2）。
"""
import argparse
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import cjk_font, fit, load_rgb, mark_only, whiten_background  # noqa: E402

DARK = (30, 30, 34)
LIGHT_ON_DARK = (244, 239, 230)


def is_colored(im, content):
    a, b = im.resize((64, 64)), content.resize((64, 64))
    px = [a.getpixel((x, y)) for y in range(64) for x in range(64) if b.getpixel((x, y)) > 128]
    if not px:
        return False
    colored = sum(1 for r, g, b in px if max(r, g, b) - min(r, g, b) > 40)
    return colored > 0.05 * len(px)


def on_dark(im, size):
    small = fit(im, size, size)
    gray = small.convert("L")
    alpha = gray.point(lambda v: 255 - v)  # 越黑越不透明
    tile = Image.new("RGB", small.size, DARK)
    if is_colored(small, alpha.point(lambda v: 255 if v > 40 else 0)):
        tile.paste(small, mask=alpha.point(lambda v: 255 if v > 40 else 0))
    else:
        tile.paste(Image.new("RGB", small.size, LIGHT_ON_DARK), mask=alpha)
    return tile


def prepare(path, keep_caption):
    im = load_rgb(path)
    clean, content = whiten_background(im)
    return clean if keep_caption else mark_only(clean, content)


def main():
    ap = argparse.ArgumentParser(description="位图候选对照表")
    ap.add_argument("images", nargs="+")
    ap.add_argument("--labels", nargs="*", default=[])
    ap.add_argument("--ref", action="append", default=[], help="对照用的现有标志（可多个）")
    ap.add_argument("--ref-label", action="append", default=[])
    ap.add_argument("--out", required=True)
    ap.add_argument("--save-marks", help="把去掉说明文字后的标志存到这个文件夹")
    ap.add_argument("--keep-caption", action="store_true")
    ap.add_argument("--cols", type=int, default=2)
    a = ap.parse_args()

    items = []
    for i, p in enumerate(a.ref):
        items.append((a.ref_label[i] if i < len(a.ref_label) else "现有", prepare(p, True), True))
    for i, p in enumerate(a.images):
        label = a.labels[i] if i < len(a.labels) else os.path.splitext(os.path.basename(p))[0]
        mk = prepare(p, a.keep_caption)
        items.append((label, mk, False))
        if a.save_marks:
            os.makedirs(a.save_marks, exist_ok=True)
            parent = os.path.basename(os.path.dirname(os.path.abspath(p)))
            mk.save(os.path.join(a.save_marks, f"{parent}-{os.path.splitext(os.path.basename(p))[0]}.png"))

    TW, TH = 620, 300
    rows = (len(items) + a.cols - 1) // a.cols
    sheet = Image.new("RGB", (TW * a.cols, TH * rows), "white")
    d = ImageDraw.Draw(sheet)
    f, fs = cjk_font(22), cjk_font(15)
    for i, (label, im, is_ref) in enumerate(items):
        x, y = (i % a.cols) * TW, (i // a.cols) * TH
        d.rectangle((x + 3, y + 3, x + TW - 4, y + TH - 4), outline=(200, 200, 200) if is_ref else (225, 225, 225),
                    fill=(248, 248, 248) if is_ref else None)
        d.text((x + 16, y + 10), label, fill=(30, 30, 30), font=f)
        wide = im.width > im.height * 1.8
        big = fit(im, 400 if wide else 220, 220)
        sheet.paste(big, (x + 16, y + 55 + (220 - big.height) // 2))
        if wide:
            continue  # 字标不做图标尺寸测试
        bx = x + 260
        s32, s16 = fit(im, 32, 32), fit(im, 16, 16)
        sheet.paste(s32, (bx, y + 60))
        sheet.paste(s16, (bx + 48, y + 68))
        d.text((bx + 80, y + 66), "32 / 16 实际大小", fill=(140, 140, 140), font=fs)
        z32 = s32.resize((s32.width * 3, s32.height * 3), Image.NEAREST)
        z16 = s16.resize((s16.width * 4, s16.height * 4), Image.NEAREST)
        sheet.paste(z32, (bx, y + 110))
        sheet.paste(z16, (bx + 110, y + 110))
        d.text((bx + 190, y + 130), "放大看像素", fill=(140, 140, 140), font=fs)
        panel = Image.new("RGB", (170, 60), DARK)
        panel.paste(on_dark(im, 32), (16, 14))
        panel.paste(on_dark(im, 16), (70, 22))
        sheet.paste(panel, (bx, y + 220))
        d.text((bx + 180, y + 240), "暗色底", fill=(140, 140, 140), font=fs)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    sheet.save(a.out)
    print(f"对照表：{a.out}（{len(items)} 格）")
    if a.save_marks:
        print(f"去掉说明文字的标志：{a.save_marks}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""检查点用的“全部方案总览”：每张合集图缩小放在一起，每格标好编号，留下的方案用绿框标出。
让用户也能看到被淘汰的方案，把喜欢的捞回来。

用法：
  py -3.12 overview.py picks/<方向1> picks/<方向2> picks/<方向3> --keep <方向>/<编号> <方向>/<编号> --out picks/overview.png
每个文件夹是 split_grid.py 的输出（里面要有 cells.json）。
"""
import argparse
import json
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import cjk_font, load_rgb  # noqa: E402

GREEN = (22, 163, 74)
GRAY = (150, 150, 150)


def main():
    ap = argparse.ArgumentParser(description="全部方案总览")
    ap.add_argument("dirs", nargs="+", help="split_grid.py 的输出文件夹")
    ap.add_argument("--keep", nargs="*", default=[], help="留下的方案，写成 文件夹名/编号，例如 d2/07")
    ap.add_argument("--out", required=True)
    ap.add_argument("--width", type=int, default=560, help="每张合集图缩到多宽")
    ap.add_argument("--cols", type=int, default=3)
    a = ap.parse_args()

    keep = set(a.keep)
    tiles = []
    f, fn = cjk_font(26), cjk_font(18)
    for folder in a.dirs:
        meta = json.load(open(os.path.join(folder, "cells.json"), encoding="utf-8"))
        name = os.path.basename(os.path.normpath(folder))
        im = load_rgb(meta["source"])
        s = a.width / im.width
        im = im.resize((a.width, round(im.height * s)))
        d = ImageDraw.Draw(im)
        kept = 0
        for c in meta["cells"]:
            box = [round(v * s) for v in c["box"]]
            hit = f"{name}/{c['id']}" in keep
            kept += hit
            d.rectangle(box, outline=GREEN if hit else GRAY, width=5 if hit else 1)
            tb = d.textbbox((box[0] + 3, box[1] + 2), c["id"], font=fn)
            d.rectangle((tb[0] - 2, tb[1] - 1, tb[2] + 2, tb[3] + 1), fill=GREEN if hit else GRAY)
            d.text((box[0] + 3, box[1] + 2), c["id"], fill=(255, 255, 255), font=fn)
        tiles.append((f"{name}（{len(meta['cells'])} 个，留下 {kept} 个）", im))

    head = 44
    th = max(t.height for _, t in tiles) + head
    rows = (len(tiles) + a.cols - 1) // a.cols
    sheet = Image.new("RGB", ((a.width + 20) * a.cols + 20, th * rows + 20), "white")
    d = ImageDraw.Draw(sheet)
    for i, (title, im) in enumerate(tiles):
        x, y = 20 + (i % a.cols) * (a.width + 20), 10 + (i // a.cols) * th
        d.text((x, y + 6), title, fill=(30, 30, 30), font=f)
        sheet.paste(im, (x, y + head))
    sheet.save(a.out)
    missing = keep - {f"{os.path.basename(os.path.normpath(x))}/{c['id']}" for x in a.dirs
                      for c in json.load(open(os.path.join(x, "cells.json"), encoding="utf-8"))["cells"]}
    print(f"总览：{a.out}（{len(tiles)} 张合集图，绿框是留下的）")
    if missing:
        print("这些 --keep 没找到：" + " ".join(sorted(missing)))


if __name__ == "__main__":
    main()

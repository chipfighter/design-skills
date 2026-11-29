#!/usr/bin/env python3
"""把位图底稿描成 SVG（用 vtracer），给重建矢量当参照。

用法：
  py -3.12 trace.py picks/shortlist/07.png --out vector/07-trace.svg
  py -3.12 trace.py in.png --out out.svg --mode color --colors 3
  py -3.12 trace.py sheet.png --out x.svg --crop 120,80,400,400     # 先裁出 x,y,宽,高 再描
描出来的路径锚点多、边缘不准，不是成品：能用圆、直线、规则角度画的部分要重画。
"""
import argparse
import os
import re
import sys
import tempfile

import vtracer
from PIL import Image, ImageFilter, ImageOps


def flatten(im):
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        im = bg
    return im.convert("RGB")


def otsu(hist):
    total = sum(hist)
    sum_all = sum(i * h for i, h in enumerate(hist))
    sum_b = w_b = 0
    best, level = 0.0, 128
    for i in range(256):
        w_b += hist[i]
        if w_b == 0:
            continue
        w_f = total - w_b
        if w_f == 0:
            break
        sum_b += i * hist[i]
        m_b, m_f = sum_b / w_b, (sum_all - sum_b) / w_f
        between = w_b * w_f * (m_b - m_f) ** 2
        if between > best:
            best, level = between, i
    return level


def prepare_binary(im, threshold, invert, smooth):
    g = im.convert("L")
    if smooth > 0:
        g = g.filter(ImageFilter.GaussianBlur(smooth))
    t = threshold if threshold is not None else otsu(g.histogram())
    bw = g.point(lambda p: 0 if p < t else 255)
    dark_share = bw.histogram()[0] / (bw.width * bw.height)
    if invert is None:
        invert = dark_share > 0.5  # 深底浅色形状
    if invert:
        bw = ImageOps.invert(bw)
    return bw.convert("RGB"), t, invert


def main():
    ap = argparse.ArgumentParser(description="位图描成 SVG")
    ap.add_argument("image")
    ap.add_argument("--out", required=True)
    ap.add_argument("--mode", choices=["binary", "color"], default="binary", help="binary=单色（默认），color=多色")
    ap.add_argument("--colors", type=int, default=4, help="color 模式下先压成几种颜色")
    ap.add_argument("--crop", help="先裁剪：x,y,宽,高（原图像素）")
    ap.add_argument("--threshold", type=int, help="单色阈值 0-255，不给则自动")
    ap.add_argument("--invert", choices=["auto", "yes", "no"], default="auto", help="形状是浅色、背景是深色时用 yes")
    ap.add_argument("--min-size", type=int, default=2000, help="长边小于这个值时先放大，描得更顺")
    ap.add_argument("--smooth", type=float, default=1.0, help="放大后先轻微模糊再二值化，去锯齿")
    ap.add_argument("--speckle", type=int, default=8, help="小于这么多像素的斑点忽略")
    ap.add_argument("--corner", type=int, default=60, help="拐角阈值（度），越小越容易保留尖角")
    ap.add_argument("--precision", type=int, default=2, help="坐标小数位")
    ap.add_argument("--keep-white", action="store_true", help="color 模式下保留接近白色的色块（默认去掉）")
    a = ap.parse_args()

    im = flatten(Image.open(a.image))
    if a.crop:
        x, y, w, h = (int(v) for v in a.crop.split(","))
        im = im.crop((x, y, x + w, y + h))
    w0, h0 = im.size
    scale = max(1.0, a.min_size / max(w0, h0))
    if scale > 1:
        im = im.resize((round(w0 * scale), round(h0 * scale)), Image.LANCZOS)

    tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    tmp.close()
    try:
        if a.mode == "binary":
            inv = None if a.invert == "auto" else a.invert == "yes"
            prepared, t, inv = prepare_binary(im, a.threshold, inv, a.smooth if scale > 1 else 0)
            prepared.save(tmp.name)
            note = f"阈值 {t}{'，已反色' if inv else ''}"
            colormode, hier = "binary", "stacked"
        else:
            src = im.filter(ImageFilter.GaussianBlur(a.smooth)) if scale > 1 and a.smooth > 0 else im
            src.quantize(colors=a.colors, method=Image.Quantize.MEDIANCUT).convert("RGB").save(tmp.name)
            note = f"压成 {a.colors} 色"
            colormode, hier = "color", "cutout"
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        # 用位置参数：vtracer 0.6.15 在 Python 3.14 上传任何关键字参数都会段错误崩溃，3.12 上正常（2026-11-24 实测）。
        # 位置参数在两个版本上都能跑。
        # 顺序：路径, 输出, colormode, hierarchical, mode, filter_speckle, color_precision, layer_difference,
        #       corner_threshold, length_threshold, max_iterations, splice_threshold, path_precision
        vtracer.convert_image_to_svg_py(tmp.name, a.out, colormode, hier, "spline", a.speckle, 8, 16,
                                        a.corner, 4.0, 10, 45, a.precision)
    finally:
        os.unlink(tmp.name)

    svg = open(a.out, encoding="utf-8").read()
    if a.mode == "color" and not a.keep_white:
        # 去掉接近白色的背景块，只留形状
        svg = re.sub(r'<path\b[^>]*fill="#(?:F[0-9A-F]){3}"[^>]*/>\s*', "", svg, flags=re.I)
    W, H = im.size
    svg = re.sub(r"<svg\b[^>]*>",
                 f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{w0}" height="{h0}">',
                 svg, count=1)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(svg)

    ds = re.findall(r'\sd="([^"]*)"', svg)
    anchors = sum(len(re.findall(r"[MLCQSTAHVmlcqstahv]", d)) for d in ds)
    print(f"已描出：{a.out}（{note}，放大 {scale:.2f} 倍后描）")
    print(f"路径 {len(ds)} 条，锚点约 {anchors}。logo-design 参考库的锚点中位数是 75，90% 在 258 以内；")
    print("多出来的锚点就是重画时要省掉的。描图只当参照，不当成品。")
    if not ds:
        print("没有描出任何形状：试试 --invert yes，或手动给 --threshold。", file=sys.stderr)


if __name__ == "__main__":
    main()

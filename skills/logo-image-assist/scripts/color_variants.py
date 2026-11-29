#!/usr/bin/env python3
"""给标志试配色：形状不变，按配色给 SVG 里的每个形状上色，出一张对比图。不花生图积分。
底稿可以是 trace.py 描出来的，也可以是重建好的矢量。

用法：
  py -3.12 color_variants.py vector/<候选>-trace.svg --list        # 先列出每个形状的序号、位置、大小
  py -3.12 color_variants.py vector/<候选>-trace.svg --out color/<候选> \
      --palette "<名字>:<底色>,<颜色1>,<颜色2>" --palette "<名字>:<底色>,<颜色1>,<颜色2>,<颜色3>" \
      --assign "3=2,5=3"
然后用 logo-design 的 render_png.py 渲染 sheet.svg（脚本最后会打印宽高）。
说明：
  - 每个 --palette 写成 “名字:底色,颜色1,颜色2,…”，颜色数量不限。单色方案只写一个颜色。
  - --assign 指定形状用第几个颜色，写成 “形状序号=颜色序号”，逗号分隔；没指定的形状都用颜色 1。
    --accent 3,5 是 --assign "3=2,5=2" 的简写。
  - 某个配色的颜色不够时，超出的序号用它的最后一个颜色。
  - 原来是接近白色的形状（描图时的镂空、白底）按底色处理，除非在 --assign 里指定了。
  - 只有描边没有填充的形状，改的是描边颜色。
  - 每个配色另存一个透明底的 SVG（<名字>.svg），sheet.svg 是带底色的对比图，含 32px、16px 实际大小。
"""
import argparse
import os
import re
import sys

SHAPE = re.compile(r"<(path|circle|rect|ellipse|polygon|polyline)\b([^>]*?)(/?)>", re.S)
FONT = 'font-family="Microsoft YaHei, PingFang SC, Noto Sans CJK SC, sans-serif"'


def attr(s, name):
    m = re.search(r'\s%s="([^"]*)"' % re.escape(name), s)
    return m.group(1) if m else None


def near_white(c):
    if not c or not c.startswith("#"):
        return False
    c = c[1:]
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    try:
        r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return False
    return min(r, g, b) >= 0xF0


def viewbox(svg):
    head = re.search(r"<svg\b[^>]*>", svg).group(0)
    vb = attr(head, "viewBox")
    if vb:
        return [float(v) for v in re.split(r"[\s,]+", vb.strip())]
    w, h = attr(head, "width"), attr(head, "height")
    return [0, 0, float(re.sub(r"[^\d.]", "", w or "256")), float(re.sub(r"[^\d.]", "", h or "256"))]


def bbox(tag, attrs):
    tx = ty = 0.0
    tr = attr(attrs, "transform")
    if tr:
        m = re.search(r"translate\(\s*([-\d.]+)[\s,]*([-\d.]*)\s*\)", tr)
        if m:
            tx, ty = float(m.group(1)), float(m.group(2) or 0)
    try:
        if tag == "path":
            from fontTools.pens.boundsPen import BoundsPen
            from fontTools.svgLib.path import parse_path
            pen = BoundsPen(None)
            parse_path(attr(attrs, "d") or "", pen)
            if not pen.bounds:
                return None
            x0, y0, x1, y1 = pen.bounds
        elif tag == "circle":
            cx, cy, r = (float(attr(attrs, k) or 0) for k in ("cx", "cy", "r"))
            x0, y0, x1, y1 = cx - r, cy - r, cx + r, cy + r
        elif tag == "ellipse":
            cx, cy, rx, ry = (float(attr(attrs, k) or 0) for k in ("cx", "cy", "rx", "ry"))
            x0, y0, x1, y1 = cx - rx, cy - ry, cx + rx, cy + ry
        elif tag == "rect":
            x, y, w, h = (float(attr(attrs, k) or 0) for k in ("x", "y", "width", "height"))
            x0, y0, x1, y1 = x, y, x + w, y + h
        else:
            nums = [float(v) for v in re.findall(r"[-\d.]+", attr(attrs, "points") or "")]
            xs, ys = nums[0::2], nums[1::2]
            x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    except Exception:  # noqa: BLE001
        return None
    return (x0 + tx, y0 + ty, x1 + tx, y1 + ty)


def recolor(svg, colors):
    """colors：每个形状一个颜色，按文档顺序。"""
    it = iter(colors)

    def sub(m):
        color = next(it)
        tag, attrs, close = m.group(1), m.group(2), m.group(3)
        fill, stroke = attr(attrs, "fill"), attr(attrs, "stroke")
        attrs = re.sub(r'\sstyle="([^"]*)"',
                       lambda s: ' style="%s"' % re.sub(r"(fill|stroke)\s*:[^;]*;?", "", s.group(1)), attrs)
        if fill == "none" and stroke and stroke != "none":
            attrs = re.sub(r'\sstroke="[^"]*"', "", attrs) + f' stroke="{color}"'
        else:
            attrs = re.sub(r'\sfill="[^"]*"', "", attrs) + f' fill="{color}"'
        return f"<{tag}{attrs}{close}>"

    return SHAPE.sub(sub, svg)


def inner(svg):
    start = re.search(r"<svg\b[^>]*>", svg).end()
    return svg[start:svg.rfind("</svg>")]


def parse_assign(assign, accent):
    out = {}
    for tok in filter(None, re.split(r"[,\s]+", (assign or "").strip())):
        k, _, v = tok.partition("=")
        if not v:
            sys.exit(f"--assign 写法不对：{tok}（应为 形状序号=颜色序号）")
        out[int(k)] = int(v)
    for tok in filter(None, re.split(r"[,\s]+", (accent or "").strip())):
        out.setdefault(int(tok), 2)
    return out


def main():
    ap = argparse.ArgumentParser(description="标志配色对比")
    ap.add_argument("svg")
    ap.add_argument("--list", action="store_true", help="列出形状的序号、位置、大小")
    ap.add_argument("--palette", action="append", default=[], help="名字:底色,颜色1,颜色2,…")
    ap.add_argument("--assign", default="", help="形状序号=颜色序号，逗号分隔；没写的形状用颜色 1")
    ap.add_argument("--accent", default="", help="--assign 的简写：这些形状用颜色 2")
    ap.add_argument("--out", help="输出文件夹")
    a = ap.parse_args()

    svg = open(a.svg, encoding="utf-8").read()
    vb = viewbox(svg)
    items = [(m.group(1), m.group(2)) for m in SHAPE.finditer(svg)]
    if not items:
        sys.exit("SVG 里没有找到形状（path、circle、rect、ellipse、polygon、polyline）")

    if a.list:
        area = vb[2] * vb[3]
        print(f"viewBox {vb}，共 {len(items)} 个形状：")
        for i, (tag, attrs) in enumerate(items, 1):
            b = bbox(tag, attrs)
            where = (f"x {b[0]:.0f}–{b[2]:.0f}  y {b[1]:.0f}–{b[3]:.0f}  约占画面 {(b[2] - b[0]) * (b[3] - b[1]) / area:.1%}"
                     if b else "位置未知")
            print(f"  {i:>3}  {tag:<8} 原色 {attr(attrs, 'fill') or '（继承）':<9} {where}")
        print("提示：要分开上色的部分如果在这里只是一个形状，说明描图时连在了一起："
              "从彩色底稿用 trace.py --mode color 描，或者在 SVG 里手动拆开那条路径。")
        return

    if not a.palette or not a.out:
        sys.exit("要出配色就给 --out 和至少一个 --palette；先用 --list 看形状序号")
    assign = parse_assign(a.assign, a.accent)
    bad = [k for k in assign if not 1 <= k <= len(items)]
    if bad:
        sys.exit(f"--assign 里的形状序号超出范围：{bad}（共 {len(items)} 个形状）")

    palettes = []
    for p in a.palette:
        name, _, cols = p.partition(":")
        cs = [c.strip() for c in cols.split(",") if c.strip()]
        if len(cs) < 2:
            sys.exit(f"配色写法不对：{p}（应为 名字:底色,颜色1,颜色2,…）")
        palettes.append((name.strip(), cs[0], cs[1:]))
    need = max([1] + list(assign.values()))
    short = [n for n, _, cs in palettes if len(cs) < need]
    if short:
        print(f"提醒：这些配色只有不到 {need} 个颜色，超出的用它的最后一个颜色：{'、'.join(short)}")

    os.makedirs(a.out, exist_ok=True)
    chunks = lambda cs: [" / ".join(cs[i:i + 3]) for i in range(0, len(cs), 3)]  # noqa: E731
    tile, gap = 300, 24
    label_h = 64 + 18 * max(len(chunks(cs)) for _, _, cs in palettes)
    cols = min(4, len(palettes))
    rows = (len(palettes) + cols - 1) // cols
    W, H = cols * (tile + gap) + gap, rows * (tile + gap + label_h) + gap
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
             f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>']
    vbs = " ".join(f"{v:g}" for v in vb)
    for k, (name, bg, cs) in enumerate(palettes):
        shape_colors = []
        for i, (tag, attrs) in enumerate(items, 1):
            if i in assign:
                shape_colors.append(cs[min(assign[i], len(cs)) - 1])
            elif near_white(attr(attrs, "fill")):
                shape_colors.append(bg)
            else:
                shape_colors.append(cs[0])
        colored = recolor(svg, shape_colors)
        safe = re.sub(r'[\\/:*?"<>|\s]+', "-", name) or f"p{k + 1}"
        with open(os.path.join(a.out, f"{safe}.svg"), "w", encoding="utf-8") as f:
            f.write(colored)
        body = inner(colored)
        x = gap + (k % cols) * (tile + gap)
        y = gap + (k // cols) * (tile + gap + label_h)
        parts += [
            f'<rect x="{x}" y="{y}" width="{tile}" height="{tile}" fill="{bg}" stroke="#E5E5E5"/>',
            f'<svg x="{x + 30}" y="{y + 20}" width="200" height="200" viewBox="{vbs}">{body}</svg>',
            f'<svg x="{x + 245}" y="{y + 40}" width="32" height="32" viewBox="{vbs}">{body}</svg>',
            f'<svg x="{x + 253}" y="{y + 90}" width="16" height="16" viewBox="{vbs}">{body}</svg>',
            f'<rect x="{x + 30}" y="{y + 236}" width="{tile - 60}" height="44" rx="6" fill="{bg}" stroke="#D4D4D4"/>',
            f'<svg x="{x + 40}" y="{y + 242}" width="32" height="32" viewBox="{vbs}">{body}</svg>',
            f'<text x="{x + 80}" y="{y + 264}" {FONT} font-size="15" fill="{cs[0]}">导航栏里的样子</text>',
            f'<text x="{x}" y="{y + tile + 26}" {FONT} font-size="17" fill="#222">{name}</text>',
            f'<text x="{x}" y="{y + tile + 48}" {FONT} font-size="13" fill="#777">底色 {bg}</text>',
        ]
        for j, line in enumerate(chunks(cs)):
            parts.append(f'<text x="{x}" y="{y + tile + 66 + 18 * j}" {FONT} font-size="13" fill="#777">'
                         f'{"颜色 " if j == 0 else "　　 "}{line}</text>')
    parts.append("</svg>")
    with open(os.path.join(a.out, "sheet.svg"), "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    print(f"{len(palettes)} 个配色 → {a.out}（每个配色一个透明底 SVG，加上对比图 sheet.svg）")
    print(f"渲染对比图：render_png.py {os.path.join(a.out, 'sheet.svg')} -o {os.path.join(a.out, 'sheet.png')} "
          f"--width {W} --height {H} --bg \"#ffffff\"")


if __name__ == "__main__":
    main()

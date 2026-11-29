#!/usr/bin/env python3
"""用真实字体把文字转成 SVG 路径。排版用 HarfBuzz：字偶间距、连字、可变字体轴都生效。

用法：
  py -3.12 text_to_path.py --font fonts/Archivo.ttf --text "<品牌名>" --out vector/base.svg
  py -3.12 text_to_path.py --font X.ttf --text "<品牌名>" --size 400 --tracking 60 --var wght=700,wdth=80
  py -3.12 text_to_path.py --font NotoSerifSC.ttf --text "山海" --features "+palt"
  py -3.12 text_to_path.py --font X.ttc --index 1 --text "第一行\\n第二行" --align center
每个字形输出成单独的 <path>（id 带序号和字符），方便之后逐个改。
--tracking 的单位是 1/1000 em，和设计软件里的“字距”一致。
运行时会打印字体自带的授权信息：做标志前看一眼，不确定就换 OFL 字体。
"""
import argparse
import json
import sys

import uharfbuzz as hb
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import RecordingPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont


def num(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def parse_features(s):
    feats = {}
    for tok in filter(None, (t.strip() for t in (s or "").split(","))):
        if "=" in tok:
            k, v = tok.split("=", 1)
            feats[k.strip().lstrip("+")] = int(v)
        elif tok.startswith("-"):
            feats[tok[1:]] = False
        else:
            feats[tok.lstrip("+")] = True
    return feats


def parse_vars(s):
    out = {}
    for tok in filter(None, (t.strip() for t in (s or "").split(","))):
        k, v = tok.split("=")
        out[k.strip()] = float(v)
    return out


def font_info(path, index):
    try:
        f = TTFont(path, fontNumber=index, lazy=True)
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)}
    name = f["name"]

    def g(i):
        n = name.getDebugName(i)
        return n.strip() if n else None

    emb = None
    if "OS/2" in f:
        fs = f["OS/2"].fsType
        if fs & 0x0002:
            emb = "受限（Restricted）：字体厂商不允许嵌入，做标志前务必确认授权"
        elif fs & 0x0004:
            emb = "仅预览和打印（Preview & Print）"
        elif fs & 0x0008:
            emb = "可编辑嵌入（Editable）"
        else:
            emb = "可安装嵌入（Installable）"
    axes = [f"{ax.axisTag} {ax.minValue:g}-{ax.maxValue:g}" for ax in f["fvar"].axes] if "fvar" in f else []
    return {"family": g(16) or g(1), "style": g(17) or g(2), "version": g(5), "copyright": g(0),
            "license": g(13), "license_url": g(14), "embedding": emb, "axes": axes}


def safe_id(ch):
    return ch if ch.isascii() and ch.isalnum() else f"u{ord(ch):04X}" if ch else "x"


def main():
    ap = argparse.ArgumentParser(description="文字转 SVG 路径")
    ap.add_argument("--font", required=True, help=".ttf / .otf / .ttc")
    ap.add_argument("--index", type=int, default=0, help=".ttc 字体集里的第几个")
    ap.add_argument("--text", required=True, help="多行用 \\n 分隔")
    ap.add_argument("--size", type=float, default=200, help="字号 px（1em）")
    ap.add_argument("--tracking", type=float, default=0, help="字距，1/1000 em")
    ap.add_argument("--leading", type=float, default=1.2, help="多行时的行距，em")
    ap.add_argument("--align", choices=["left", "center", "right"], default="left")
    ap.add_argument("--features", default="", help='OpenType 特性，如 "-liga,+ss01,palt"')
    ap.add_argument("--var", default="", help='可变字体轴，如 "wght=700,wdth=80"')
    ap.add_argument("--fill", default="#000")
    ap.add_argument("--pad", type=float, default=0, help="四周留白 px")
    ap.add_argument("--merge", action="store_true", help="合成一个 path（默认每个字形一个）")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    text = a.text.replace("\\n", "\n")
    face = hb.Face(hb.Blob.from_file_path(a.font), a.index)
    font = hb.Font(face)
    upem = face.upem
    variations = parse_vars(a.var)
    if variations:
        font.set_variations(variations)
    feats = parse_features(a.features)
    s = a.size / upem
    track = a.tracking * upem / 1000.0
    ext = font.get_font_extents("ltr")
    asc = ext.ascender if ext else upem * 0.8

    shaped, missing = [], []
    for line in text.split("\n"):
        buf = hb.Buffer()
        buf.add_codepoints([ord(c) for c in line])
        buf.guess_segment_properties()
        hb.shape(font, buf, feats)
        glyphs, x = [], 0.0
        infos, poss = buf.glyph_infos, buf.glyph_positions
        for i, (info, pos) in enumerate(zip(infos, poss)):
            ch = line[info.cluster] if info.cluster < len(line) else ""
            if info.codepoint == 0 and ch.strip():
                missing.append(ch)
            glyphs.append((info.codepoint, x + pos.x_offset, pos.y_offset, ch))
            x += pos.x_advance
            if pos.x_advance and i < len(infos) - 1:
                x += track
        shaped.append((glyphs, x))

    maxw = max((w for _, w in shaped), default=0)
    bounds = BoundsPen(None)
    paths = []
    for li, (glyphs, w) in enumerate(shaped):
        off = {"left": 0, "center": (maxw - w) / 2, "right": maxw - w}[a.align]
        base = asc + li * a.leading * upem
        for gid, gx, gy, ch in glyphs:
            rec = RecordingPen()
            font.draw_glyph_with_pen(gid, rec)
            if not rec.value:
                continue
            t = (s, 0, 0, -s, (off + gx) * s, (base - gy) * s)
            sp = SVGPathPen(None, ntos=num)
            rec.replay(TransformPen(sp, t))
            rec.replay(TransformPen(bounds, t))
            paths.append((len(paths) + 1, ch, sp.getCommands()))

    if not paths:
        sys.exit("没有画出任何字形：文字为空，或者字体里没有这些字。")
    x0, y0, x1, y1 = bounds.bounds
    x0, y0, x1, y1 = x0 - a.pad, y0 - a.pad, x1 + a.pad, y1 + a.pad
    W, H = x1 - x0, y1 - y0
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{num(x0)} {num(y0)} {num(W)} {num(H)}" '
           f'width="{num(W)}" height="{num(H)}">']
    if a.merge:
        out.append(f'<path fill="{a.fill}" d="{" ".join(d for _, _, d in paths)}"/>')
    else:
        out.append(f'<g fill="{a.fill}">')
        out += [f'  <path id="g{n:02d}-{safe_id(ch)}" d="{d}"/>' for n, ch, d in paths]
        out.append("</g>")
    out.append("</svg>\n")
    with open(a.out, "w", encoding="utf-8") as f:
        f.write("\n".join(out))

    info = font_info(a.font, a.index)
    report = {"out": a.out, "glyphs": len(paths), "width": round(W, 1), "height": round(H, 1),
              "size": a.size, "tracking": a.tracking, "features": feats, "variations": variations, "font": info}
    if missing:
        report["missing"] = "".join(dict.fromkeys(missing))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if missing:
        print(f"注意：字体里没有这些字，画出来是空框：{report['missing']}", file=sys.stderr)


if __name__ == "__main__":
    main()

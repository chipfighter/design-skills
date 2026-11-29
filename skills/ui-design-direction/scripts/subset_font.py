#!/usr/bin/env python3
"""网页字体子集化：只保留页面用到的字，输出 woff2 和一段 @font-face。中文字体动辄几 MB，上线前必须做。

用法：
  py -3.12 subset_font.py fonts/NotoSerifSC.ttf --scan site/ --out site/fonts
  py -3.12 subset_font.py fonts/SmileySans.otf --text "标题文字" --out site/fonts --family "Brand Display"
  py -3.12 subset_font.py X.ttc --index 0 --scan site/index.html --out fonts
说明：
  - 总会额外保留 ASCII 可打印字符和常用中文标点。
  - 内容会变的站点（用户输入、CMS）不适合只留用到的字：改用按 unicode-range 分片的方案，或者用系统字体回退。
  - 字体声明了“保留字体名”（Reserved Font Name）时，子集化算修改，新文件要换一个 family 名：用 --family。
"""
import argparse
import logging
import os
import re
import sys

from fontTools import subset

logging.getLogger("fontTools").setLevel(logging.ERROR)  # 不显示“某某表无法子集化，已丢弃”这类无害提示
from fontTools.ttLib import TTFont

TEXT_EXT = {".html", ".htm", ".css", ".js", ".mjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".astro",
            ".md", ".mdx", ".json", ".txt", ".liquid", ".njk", ".hbs"}
SKIP_DIRS = {"node_modules", ".git", ".next", ".nuxt", ".svelte-kit"}
ALWAYS = "".join(chr(c) for c in range(0x20, 0x7F)) + "，。、；：？！“”‘’（）《》〈〉【】「」『』—…·￥～　 "


def read_chars(path):
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            t = f.read()
    except OSError:
        return set()
    ents = {chr(int(h, 16)) for h in re.findall(r"&#x([0-9a-fA-F]+);", t)}
    ents |= {chr(int(d)) for d in re.findall(r"&#(\d+);", t)}
    return {ch for ch in t if ord(ch) >= 0x20} | ents


def scan(paths):
    chars = set()
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, files in os.walk(p):
                dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
                for fn in files:
                    if os.path.splitext(fn)[1].lower() in TEXT_EXT:
                        chars |= read_chars(os.path.join(root, fn))
        elif os.path.isfile(p):
            chars |= read_chars(p)
        else:
            print(f"跳过（找不到）：{p}", file=sys.stderr)
    return chars


def rename(font, family):
    name = font["name"]
    style = name.getDebugName(17) or name.getDebugName(2) or "Regular"
    ascii_family = re.sub(r"[^A-Za-z0-9]", "", family) or "Subset"
    ps = f"{ascii_family}-{re.sub(r'[^A-Za-z0-9]', '', style) or 'Regular'}"
    vals = {1: family, 16: family, 4: f"{family} {style}", 6: ps, 3: ps}
    for nid, val in vals.items():
        name.removeNames(nameID=nid)
        name.setName(val, nid, 3, 1, 0x409)


def main():
    ap = argparse.ArgumentParser(description="网页字体子集化")
    ap.add_argument("font")
    ap.add_argument("--index", type=int, default=0, help=".ttc 字体集里的第几个")
    ap.add_argument("--scan", nargs="*", default=[], help="从这些文件或文件夹里收集用到的字")
    ap.add_argument("--text", default="", help="额外要保留的字")
    ap.add_argument("--text-file", help="额外要保留的字（文件）")
    ap.add_argument("--out", required=True, help="输出文件夹")
    ap.add_argument("--flavor", choices=["woff2", "woff", "ttf"], default="woff2")
    ap.add_argument("--family", help="新的字体名（字体有保留字体名时必须换）")
    a = ap.parse_args()

    chars = scan(a.scan) | set(a.text) | set(ALWAYS)
    if a.text_file:
        chars |= read_chars(a.text_file)
    if not a.scan and not a.text and not a.text_file:
        sys.exit("没有给要保留的字：用 --scan 指定页面文件，或者 --text")

    font = TTFont(a.font, fontNumber=a.index)
    cmap = font.getBestCmap() or {}
    name = font["name"]
    family = name.getDebugName(16) or name.getDebugName(1) or "Font"
    lic_text = " ".join(filter(None, [name.getDebugName(0), name.getDebugName(13)]))
    has_rfn = re.search(r"Reserved\s+Font\s+Names?", lic_text, re.I) is not None
    if "fvar" in font and any(ax.axisTag == "wght" for ax in font["fvar"].axes):
        ax = next(ax for ax in font["fvar"].axes if ax.axisTag == "wght")
        weight = f"{ax.minValue:g} {ax.maxValue:g}"
    else:
        weight = str(font["OS/2"].usWeightClass) if "OS/2" in font else "400"
    italic = "italic" if "OS/2" in font and font["OS/2"].fsSelection & 1 else "normal"
    missing = sorted(ch for ch in chars if ord(ch) not in cmap and not ch.isspace())

    opts = subset.Options()
    opts.flavor = None if a.flavor == "ttf" else a.flavor
    opts.layout_features = ["*"]
    opts.name_IDs = ["*"]
    opts.name_languages = ["*"]
    opts.name_legacy = True
    opts.notdef_outline = True
    opts.hinting = False
    sub = subset.Subsetter(opts)
    sub.populate(text="".join(sorted(chars)))
    sub.subset(font)
    if a.family:
        rename(font, a.family)

    os.makedirs(a.out, exist_ok=True)
    stem = os.path.splitext(os.path.basename(a.font))[0]
    ext = {"woff2": "woff2", "woff": "woff", "ttf": "ttf"}[a.flavor]
    out_path = os.path.join(a.out, f"{stem}.subset.{ext}")
    font.flavor = opts.flavor
    font.save(out_path)

    before, after = os.path.getsize(a.font), os.path.getsize(out_path)
    css_family = a.family or family
    print(f"保留 {len(chars)} 个字符：{before / 1024:,.0f} KB → {after / 1024:,.0f} KB（{out_path}）")
    if missing:
        print(f"字体里没有这 {len(missing)} 个字，会用回退字体显示：{''.join(missing[:60])}{' …' if len(missing) > 60 else ''}")
    if has_rfn and not a.family:
        print("注意：这个字体声明了保留字体名。子集化算修改，按授权要求用 --family 换一个名字再发布。")
    fmt = {"woff2": "woff2", "woff": "woff", "ttf": "truetype"}[a.flavor]
    print("\n@font-face {")
    print(f'  font-family: "{css_family}";')
    print(f'  src: url("./{os.path.basename(out_path)}") format("{fmt}");')
    print(f"  font-weight: {weight};")
    print(f"  font-style: {italic};")
    print("  font-display: swap;")
    print("}")


if __name__ == "__main__":
    main()

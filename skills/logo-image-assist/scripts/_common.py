"""几个脚本共用的小工具：读图、认底色、去掉方案下面的说明文字、找中文字体。"""
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont


def load_rgb(path):
    im = Image.open(path)
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        im = bg
    return im.convert("RGB")


def dominant_color(im):
    small = im.resize((max(1, im.width // 4), max(1, im.height // 4)))
    q = small.point(lambda p: p // 16 * 16 + 8)
    return max(q.getcolors(maxcolors=1 << 20))[1]


def diff_from(im, color):
    r, g, b = ImageChops.difference(im, Image.new("RGB", im.size, color)).split()
    return ImageChops.lighter(ImageChops.lighter(r, g), b)


def whiten_background(im, tol=30):
    """把和底色接近的像素（浅灰纸、轻微的光影）统一成纯白，返回新图和内容遮罩。"""
    bg = dominant_color(im)
    d = diff_from(im, bg)
    content = d.point(lambda p: 255 if p > tol else 0).filter(ImageFilter.MedianFilter(3))
    out = Image.new("RGB", im.size, (255, 255, 255))
    out.paste(im, mask=content)
    return out, content


def _bands(profile, gap):
    out, s, last = [], None, -10 ** 9
    for i, v in enumerate(profile):
        if v:
            if s is None:
                s = i
            elif i - last > gap:
                out.append([s, last + 1])
                s = i
            last = i
    if s is not None:
        out.append([s, last + 1])
    return out


def mark_only(im, content):
    """从一个格子里只取标志本身：清掉横贯的分隔线，去掉最下面的说明文字（最多两行），再裁到内容边界。"""
    w, h = content.size
    m = content.copy()
    d = ImageDraw.Draw(m)
    # 只清细的整行、整列（分隔线）；连续很多行都满的是字标、粗笔画，不能清
    for horizontal in (True, False):
        n, full = (h, w) if horizontal else (w, h)
        hit = [(m.crop((0, i, w, i + 1)) if horizontal else m.crop((i, 0, i + 1, h))).histogram()[255] > 0.6 * full
               for i in range(n)]
        for a, b in _bands(hit, 1):
            if b - a <= max(3, int(0.015 * n)):
                for i in range(a, b):
                    d.line((0, i, w, i) if horizontal else (i, 0, i, h), fill=0)
    gap = max(6, round(0.02 * h))
    rows = _bands([m.crop((0, y, w, y + 1)).histogram()[255] >= 2 for y in range(h)], gap)
    if not rows:
        return im
    for _ in range(2):
        if len(rows) < 2:
            break
        last = rows[-1]
        span = rows[-2][1] - rows[0][0]
        if last[1] - last[0] < 0.3 * span:
            rows.pop()
        else:
            break
    y0, y1 = rows[0][0], rows[-1][1]
    box = m.crop((0, y0, w, y1)).getbbox()
    if not box:
        return im
    x0, x1 = box[0], box[2]
    crop = im.crop((x0, y0, x1, y1))
    pad = int(max(crop.size) * 0.08)
    out = Image.new("RGB", (crop.width + 2 * pad, crop.height + 2 * pad), (255, 255, 255))
    out.paste(crop, (pad, pad))
    return out


def cjk_font(size):
    for p in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf",
              "/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/STHeiti Medium.ttc",
              "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
              "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def fit(im, w, h, resample=Image.LANCZOS):
    s = min(w / im.width, h / im.height)
    return im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), resample)

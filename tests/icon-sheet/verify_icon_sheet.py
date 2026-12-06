#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""icon_sheet.py 的自动化真值回归测试（全走公开 CLI）。

用法：
  py -3.12 -X utf8 -I verify_icon_sheet.py [--keep <临时目录>]
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
MAKE = os.path.join(HERE, "make_sheets.py")
SCRIPT = os.path.normpath(os.path.join(HERE, "..", "..", "skills", "logo-image-assist", "scripts", "icon_sheet.py"))
LIGHT = np.array([244.0, 244.0, 241.0], dtype=np.float32)
DARK = np.array([28.0, 28.0, 30.0], dtype=np.float32)
OUT_SIZE = 512
LIVE = 0.8


def run_py(script, *args):
    r = subprocess.run(
        [sys.executable, "-X", "utf8", "-I", script, *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def dilate(mask, radius):
    if radius <= 0:
        return mask.copy()
    im = Image.fromarray((mask.astype(np.uint8) * 255), mode="L")
    return np.asarray(im.filter(ImageFilter.MaxFilter(radius * 2 + 1))) > 0


def erode(mask, radius):
    if radius <= 0:
        return mask.copy()
    im = Image.fromarray((mask.astype(np.uint8) * 255), mode="L")
    return np.asarray(im.filter(ImageFilter.MinFilter(radius * 2 + 1))) > 0


def place_like_cli(raw_rgba, scale, size=OUT_SIZE):
    w, h = raw_rgba.size
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    small = raw_rgba.convert("RGBa").resize((nw, nh), Image.LANCZOS).convert("RGBA")
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ox, oy = (size - nw) // 2, (size - nh) // 2
    canvas.alpha_composite(small, (ox, oy))
    return canvas, (ox, oy, nw, nh)


def composite_on(rgba_arr, bg):
    a = rgba_arr[..., 3:4] / 255.0
    return rgba_arr[..., :3] * a + bg[None, None, :] * (1.0 - a)


def eval_icon(cut_img, truth_img, tx0, ty0, bbox, scale, holes):
    """返回：bbox 漏切率、内芯断线率、亮/暗底边缘带 P95 和均值、镂空最大残留 alpha。"""
    bx0, by0, bx1, by1 = bbox
    tw, th = truth_img.size
    t_arr = np.asarray(truth_img.convert("RGBA"), dtype=np.float32)
    t_solid = t_arr[..., 3] > 127
    solid_n = int(t_solid.sum())

    # 1. 原图坐标系下，bbox 之外是否漏切了真值实心像素（分母为该图标自身实心像素数）
    ix0, iy0 = max(0, bx0 - tx0), max(0, by0 - ty0)
    ix1, iy1 = min(tw, bx1 - tx0), min(th, by1 - ty0)
    in_box = np.zeros((th, tw), dtype=bool)
    if ix1 > ix0 and iy1 > iy0:
        in_box[iy0:iy1, ix0:ix1] = True
    clipped_frac = float((t_solid & ~in_box).sum()) / max(1, solid_n)

    # 把真值图标放到与 report bbox 对应的局部画布，再按同一 scale 居中到 512×512
    bw, bh = bx1 - bx0, by1 - by0
    t_crop = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    if ix1 > ix0 and iy1 > iy0:
        sub = truth_img.crop((ix0, iy0, ix1, iy1))
        t_crop.paste(sub, (ix0 + tx0 - bx0, iy0 + ty0 - by0))
    t_out, (ox, oy, nw, nh) = place_like_cli(t_crop, scale, OUT_SIZE)

    c_arr = np.asarray(cut_img.convert("RGBA"), dtype=np.float32)
    ta = np.asarray(t_out, dtype=np.float32)

    # 2. 笔画内芯 alpha 缺失（bbox 正确但内部断线/被抠淡）
    t_core = erode(ta[..., 3] > 230, 1)
    core_n = int(t_core.sum())
    core_drop = float((c_arr[..., 3][t_core] < 200).mean()) if core_n else 0.0

    # 3. 亮底与暗底的边缘带 ΔRGB（真值抗锯齿边膨胀 2px）
    edge = dilate((ta[..., 3] > 5) & (ta[..., 3] < 250), 2)
    if not edge.any():
        edge = dilate(ta[..., 3] > 127, 2) & ~erode(ta[..., 3] > 127, 2)
    err_l = np.abs(composite_on(c_arr, LIGHT) - composite_on(ta, LIGHT)).max(axis=2)[edge]
    err_d = np.abs(composite_on(c_arr, DARK) - composite_on(ta, DARK)).max(axis=2)[edge]

    # 4. 已知镂空孔心 5×5 区域的最大 alpha（验证镂空未填死）
    hole_max = 0.0
    for hx, hy in holes:
        # 孔心在原图中的坐标 → bbox 局部坐标 → 512 输出坐标
        px = ox + ((tx0 + hx * tw) - bx0) * (nw / max(1, bw))
        py = oy + ((ty0 + hy * th) - by0) * (nh / max(1, bh))
        cx, cy = round(px), round(py)
        patch = c_arr[max(0, cy - 2):min(OUT_SIZE, cy + 3), max(0, cx - 2):min(OUT_SIZE, cx + 3), 3]
        if patch.size:
            hole_max = max(hole_max, float(patch.max()))

    return {
        "clipped_frac": clipped_frac,
        "core_drop": core_drop,
        "light_mean": float(err_l.mean()),
        "light_p95": float(np.percentile(err_l, 95)),
        "dark_mean": float(err_d.mean()),
        "dark_p95": float(np.percentile(err_d, 95)),
        "hole_max_a": hole_max,
    }


def compute_scales(report, scale_mode):
    found = [it for it in report["icons"] if it.get("file") and it.get("bbox")]
    sides = {it["id"]: max(it["bbox"][2] - it["bbox"][0], it["bbox"][3] - it["bbox"][1]) for it in found}
    med = float(np.median(list(sides.values())))
    live = OUT_SIZE * LIVE
    scales = {}
    for iid, side in sides.items():
        s = live / (med if scale_mode == "shared" else side)
        if side * s > 0.96 * OUT_SIZE:
            s = 0.96 * OUT_SIZE / side
        scales[iid] = s
    return scales


def check_fault_detection(cut_img, truth_img, tx0, ty0, bbox, scale, holes, limits):
    """人为注入 3 类缺陷（加灰边、吃断线、填镂空），确认对应断言确实会超限失败。"""
    base = np.asarray(cut_img.convert("RGBA"), dtype=np.uint8)
    # 缺陷 1：沿不透明边缘外圈加 2px 中灰半透明边
    a = base[..., 3]
    fringe = dilate(a > 127, 2) & (a < 20)
    bad_fringe = base.copy()
    bad_fringe[fringe] = [128, 128, 128, 180]
    m1 = eval_icon(Image.fromarray(bad_fringe, "RGBA"), truth_img, tx0, ty0, bbox, scale, holes)

    # 缺陷 2：取实际笔画上的一个实心像素，擦掉其周围一小段内芯
    ys, xs = np.nonzero(a > 230)
    bad_eat = base.copy()
    if len(ys):
        pick = len(ys) // 2
        cy, cx = int(ys[pick]), int(xs[pick])
        bad_eat[max(0, cy - 20):min(OUT_SIZE, cy + 20), max(0, cx - 20):min(OUT_SIZE, cx + 20), 3] = 0
    m2 = eval_icon(Image.fromarray(bad_eat, "RGBA"), truth_img, tx0, ty0, bbox, scale, holes)

    # 缺陷 3：把已知镂空孔心填死
    bad_hole = base.copy()
    bw, bh = bbox[2] - bbox[0], bbox[3] - bbox[1]
    nw, nh = max(1, round(bw * scale)), max(1, round(bh * scale))
    ox, oy = (OUT_SIZE - nw) // 2, (OUT_SIZE - nh) // 2
    for hx, hy in holes:
        cx = round(ox + ((tx0 + hx * truth_img.width) - bbox[0]) * (nw / max(1, bw)))
        cy = round(oy + ((ty0 + hy * truth_img.height) - bbox[1]) * (nh / max(1, bh)))
        bad_hole[max(0, cy - 4):min(OUT_SIZE, cy + 5), max(0, cx - 4):min(OUT_SIZE, cx + 5)] = [128, 128, 128, 255]
    m3 = eval_icon(Image.fromarray(bad_hole, "RGBA"), truth_img, tx0, ty0, bbox, scale, holes)

    return (
        max(m1["light_p95"], m1["dark_p95"]) > limits["p95"],
        m2["core_drop"] > limits["core_drop"],
        m3["hole_max_a"] > limits["hole_a"],
    )


def main():
    ap = argparse.ArgumentParser(description="icon_sheet.py 公开接口真值回归测试")
    ap.add_argument("--keep", default="", help="保留生成和切图产物的目录")
    args = ap.parse_args()

    tmp = args.keep or tempfile.mkdtemp(prefix="icon_sheet_verify_")
    os.makedirs(tmp, exist_ok=True)
    in_dir = os.path.join(tmp, "in")
    fails, total = [], 0

    def check(ok, title, detail=""):
        nonlocal total
        total += 1
        print(f"  {'PASS' if ok else 'FAIL'} {title}" + (f" | {detail}" if detail else ""))
        if not ok:
            fails.append(f"{title} ({detail})" if detail else title)
        return ok

    print("1. 生成测试宫格与真值 RGBA")
    rc, log = run_py(MAKE, in_dir, "--truth")
    if not check(rc == 0, "make_sheets.py --truth 执行成功", "" if rc == 0 else log.strip()[-200:]):
        sys.exit(1)
    manifest = json.load(open(os.path.join(in_dir, "truth.json"), encoding="utf-8"))

    def run_cli(name, sheet_file, extra, expected_ids):
        out_dir = os.path.join(tmp, name)
        rc, log = run_py(SCRIPT, os.path.join(in_dir, sheet_file), "--out", out_dir, "--size", str(OUT_SIZE), "--live", str(LIVE), *extra)
        if not check(rc == 0, f"{name}: icon_sheet.py 运行成功", "" if rc == 0 else log.strip()[-240:]):
            return None, None
        rep_path = os.path.join(out_dir, "report.json")
        if not check(os.path.isfile(rep_path), f"{name}: report.json 已写出"):
            return None, None
        rep = json.load(open(rep_path, encoding="utf-8"))
        icons = rep.get("icons") if isinstance(rep, dict) else None
        got_ids = sorted(it.get("id", "") for it in icons) if isinstance(icons, list) else None
        if not check(isinstance(icons, list) and got_ids == sorted(expected_ids),
                     f"{name}: 报告结构与预期格号完整（{len(expected_ids)} 格）", f"got={got_ids}"):
            return None, None
        return out_dir, rep

    def verify_sheet_metrics(label, sheet_key, out_dir, rep, scale_mode, ids_to_assert, limits, log_only_ids=()):
        scales = compute_scales(rep, scale_mode)
        by_id = {it["id"]: it for it in rep["icons"]}
        t_by_id = {t["id"]: t for t in manifest[sheet_key]}
        worst = {"clipped": 0.0, "core": 0.0, "light_p95": 0.0, "dark_p95": 0.0, "light_mean": 0.0, "dark_mean": 0.0, "hole": 0.0}
        sample_for_fault = None
        for iid in list(ids_to_assert) + list(log_only_ids):
            it, tr = by_id.get(iid), t_by_id.get(iid)
            if not it or not it.get("file") or not it.get("bbox"):
                if iid in ids_to_assert:
                    check(False, f"{label} #{iid}: 已导出且有 bbox")
                continue
            cut_path = os.path.join(out_dir, it["file"])
            cut_im = Image.open(cut_path)
            if iid in ids_to_assert:
                check(cut_im.size == (OUT_SIZE, OUT_SIZE), f"{label} #{iid}: 输出尺寸为 {OUT_SIZE}×{OUT_SIZE}", str(cut_im.size))
            truth_im = Image.open(os.path.join(in_dir, tr["file"]))
            m = eval_icon(cut_im, truth_im, tr["x0"], tr["y0"], it["bbox"], scales[iid], tr["holes"])
            if iid in ids_to_assert:
                worst["clipped"] = max(worst["clipped"], m["clipped_frac"])
                worst["core"] = max(worst["core"], m["core_drop"])
                worst["light_p95"] = max(worst["light_p95"], m["light_p95"])
                worst["dark_p95"] = max(worst["dark_p95"], m["dark_p95"])
                worst["light_mean"] = max(worst["light_mean"], m["light_mean"])
                worst["dark_mean"] = max(worst["dark_mean"], m["dark_mean"])
                worst["hole"] = max(worst["hole"], m["hole_max_a"])
                if tr["holes"] and sample_for_fault is None:
                    sample_for_fault = (cut_im, truth_im, tr["x0"], tr["y0"], it["bbox"], scales[iid], tr["holes"])
                ok = (
                    m["clipped_frac"] <= limits["clipped"]
                    and m["core_drop"] <= limits["core_drop"]
                    and m["light_p95"] <= limits["p95"]
                    and m["dark_p95"] <= limits["p95"]
                    and m["hole_max_a"] <= limits["hole_a"]
                )
                if not ok:
                    check(False, f"{label} #{iid} ({tr['kind']}): 真值指标超限",
                          f"clip={m['clipped_frac']:.4f}, core_drop={m['core_drop']:.4f}, "
                          f"L_p95={m['light_p95']:.1f}(mean {m['light_mean']:.1f}), "
                          f"D_p95={m['dark_p95']:.1f}(mean {m['dark_mean']:.1f}), hole_a={m['hole_max_a']:.0f}")
            else:
                print(f"    info {label} #{iid} ({tr['kind']}): clip={m['clipped_frac']:.4f}, core_drop={m['core_drop']:.4f}, "
                      f"L_p95={m['light_p95']:.1f}(mean {m['light_mean']:.1f}), D_p95={m['dark_p95']:.1f}(mean {m['dark_mean']:.1f})")
        if ids_to_assert:
            check(
                worst["clipped"] <= limits["clipped"] and worst["core"] <= limits["core_drop"]
                and max(worst["light_p95"], worst["dark_p95"]) <= limits["p95"] and worst["hole"] <= limits["hole_a"],
                f"{label}: {len(ids_to_assert)} 格真值回归（clip/core/亮暗边P95/镂空）",
                f"最差 clip={worst['clipped']:.4f}, core_drop={worst['core']:.4f}, "
                f"L_p95={worst['light_p95']:.1f}(mean {worst['light_mean']:.1f}), "
                f"D_p95={worst['dark_p95']:.1f}(mean {worst['dark_mean']:.1f}), hole_a={worst['hole']:.0f}",
            )
        return sample_for_fault

    # ---- A: 4x4 线性（埋 7 处问题，第 16 格空） ----
    print("\n2. sheet-line-4x4（埋点告警 + 正常格真值）")
    out_a, rep_a = run_cli("line", "sheet-line-4x4.png", ["--count", "15", "--palette", "#2B2B2B,#9CC3F5"],
                           [f"{i:02d}" for i in range(1, 16)])
    if rep_a:
        by_id = {it["id"]: it for it in rep_a["icons"]}
        check("16" not in by_id and not os.path.exists(os.path.join(out_a, "16.png")),
              "line #16: 正常空位从报告省略且不导出 PNG")
        expected_flags = {
            "05": "填色",
            "07": "颜色离背景太近",
            "09": "线比别的粗",
            "10": "大小是整套中位数",
            "11": "碰到了格子边",
            "12": "丢掉了",
            "13": "在锁定色板里",
        }
        flagged_ids = sorted(iid for iid, it in by_id.items() if it["flags"])
        check(flagged_ids == sorted(expected_flags), "line: 仅有预期的 7 格带提示", str(flagged_ids))
        for iid, kw in expected_flags.items():
            joined = "；".join(by_id[iid]["flags"])
            check(kw in joined, f"line #{iid}: 命中关键提示「{kw}」", joined)
        check(by_id["07"].get("file") is None, "line #07: 中灰齿轮整格被抠掉、未导出文件")
        # 正常格（含被 11 格伸入碎片但本体完整的 12 格）做真值比对
        clean_a = ["01", "02", "03", "04", "06", "08", "12", "14", "15"]
        verify_sheet_metrics("line", "line", out_a, rep_a, "shared", clean_a,
                             {"clipped": 0.005, "core_drop": 0.005, "p95": 32.0, "hole_a": 5.0})

    # ---- B: 3x3 软边立体球 ----
    print("\n3. sheet-soft-3x3-shifted（软边球埋点 + 基线记录）")
    out_b, rep_b = run_cli("soft", "sheet-soft-3x3-shifted.png", ["--grid", "3"],
                           [f"{i:02d}" for i in range(1, 10)])
    if rep_b:
        by_id = {it["id"]: it for it in rep_b["icons"]}
        semi_ids = sorted(iid for iid, it in by_id.items() if any("半透明的像素多" in f for f in it["flags"]))
        check(semi_ids == ["04", "06", "09"], "soft: 04/06/09 报半透明像素多", str(semi_ids))
        # 其余 6 球先记录真值基线（软阴影在灰底上本身存在固有抠图损耗，单独观察不混入细线阈值）
        verify_sheet_metrics("soft", "soft", out_b, rep_b, "shared", [],
                             {"clipped": 1.0, "core_drop": 1.0, "p95": 255.0, "hole_a": 255.0},
                             log_only_ids=["01", "02", "03", "05", "07", "08"])

    # ---- C: 2x2 透明底 ----
    print("\n4. sheet-transparent-2x2（透明输入无损通过）")
    out_c, rep_c = run_cli("transparent", "sheet-transparent-2x2.png", ["--grid", "2", "--scale", "each"],
                           ["01", "02", "03", "04"])
    if rep_c:
        check(rep_c["background"] == "transparent", "transparent: 识别为透明背景", rep_c["background"])
        check(all(not it["flags"] for it in rep_c["icons"]), "transparent: 4 格全部 0 提示")
        verify_sheet_metrics("transparent", "transparent", out_c, rep_c, "each", ["01", "02", "03", "04"],
                             {"clipped": 0.001, "core_drop": 0.001, "p95": 2.0, "hole_a": 2.0})

    # ---- D: 2x2 细线（~1/25 宽 + 镂空） ----
    print("\n5. sheet-thin-2x2（1/25 细线 + 镂空硬阈值 + 故障注入自检）")
    out_d, rep_d = run_cli("thin", "sheet-thin-2x2.png", ["--grid", "2", "--scale", "each"],
                           ["01", "02", "03", "04"])
    if rep_d:
        check(all(not it["flags"] for it in rep_d["icons"]), "thin: 4 格全部 0 提示")
        thin_limits = {"clipped": 0.005, "core_drop": 0.005, "p95": 32.0, "hole_a": 5.0}
        sample = verify_sheet_metrics("thin", "thin", out_d, rep_d, "each", ["01", "02", "03", "04"], thin_limits)
        if check(sample is not None, "thin: 存在带镂空样本可用于故障注入自检"):
            f_fringe, f_eat, f_hole = check_fault_detection(*sample, thin_limits)
            check(f_fringe, "故障注入自检：人为加灰边会触发 P95 失败")
            check(f_eat, "故障注入自检：人为吃断线会触发 core_drop 失败")
            check(f_hole, "故障注入自检：人为填镂空会触发 hole_a 失败")

    print(f"\n合计：{total - len(fails)}/{total} 项通过" + (f"；失败：{len(fails)} 项" if fails else ""))
    if not args.keep:
        shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

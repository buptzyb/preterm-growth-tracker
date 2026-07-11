#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
绘制两类生长曲线图：
  1. 中国 0~3 月龄男童 体重 / 身长曲线及百分位追赶历史 (WS/T 423-2022 《7岁以下儿童生长标准》)
  2. Fenton 第三代 (2025) 早产男婴生长曲线 (体重 / 身长 / 头围)

数据来源：
  - 中国标准：国家卫健委 WS/T 423-2022 标准 PDF 表 A.1(年龄别体重) / 表 A.3(年龄别身长)
    / 表 A.11(年龄别头围)
    https://www.nhc.gov.cn  (2023-03-01 起实施, 基于 2015 年九市儿童体格发育调查)
  - Fenton 第三代 (2025): Fenton TR et al., Paediatr Perinat Epidemiol 2025; doi:10.1111/ppe.70035
    官方 ucalgary meta-analysis LMS 参数 (fenton2025_boys_lms.json),
    由官方 Excel 提取; 体重 22-42w / 身长 23-41w / 头围 22-41w; 百分位由 LMS 精确计算。
    (注: 早前用的第三方 mountex JSON 虽自称 2025, 实测为 Fenton 2013 二代数据, 已弃用)

输出：在 output/ 目录生成报告或图片。
"""

import json
import os
import math
from datetime import date, timedelta
from statistics import NormalDist

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.ticker import MultipleLocator

FEED_ORDER = ("hour", "breast_milk_ml", "formula_water_ml")
FEED_HOUR = 0
FEED_BREAST_ML = 1


def _feed_amount(feed, index):
    """读取一顿中的某列；旧记录缺少后来新增的配方列时按 0 处理。"""
    return feed[index] if index < len(feed) else 0


def formula_specs(cfg):
    """按 feed_order 返回配方奶列定义；每种配方拥有独立冲调比和热量。"""
    specs = []
    for index, field in enumerate(cfg["feed_order"]):
        if index < 2:
            continue
        spec = cfg["formulas"][field]
        specs.append({"field": field, "index": index, **spec})
    return specs


def summarize_feeds(feeds, cfg):
    """汇总一组逐顿记录，兼容旧三列和新多配方记录。"""
    breast = sum(_feed_amount(feed, FEED_BREAST_ML) for feed in feeds)
    formulas = {}
    for spec in formula_specs(cfg):
        water = sum(_feed_amount(feed, spec["index"]) for feed in feeds)
        formulas[spec["field"]] = {
            **spec,
            "water_ml": water,
            "solution_ml": water * spec["water_to_solution_ratio"],
            "kcal": water * spec["kcal_per_ml_water"],
        }
    formula_water = sum(item["water_ml"] for item in formulas.values())
    formula_solution = sum(item["solution_ml"] for item in formulas.values())
    kcal = (breast * cfg["breast_milk_kcal_per_ml"]
            + sum(item["kcal"] for item in formulas.values()))
    return {
        "breast_ml": breast,
        "formulas": formulas,
        "formula_water_ml": formula_water,
        "formula_solution_ml": formula_solution,
        "actual_ml": breast + formula_solution,
        "kcal": kcal,
    }


def style_grid(ax, xmaj, xmin, ymaj, ymin):
    """坐标纸风格: 主网格粗(深), 次网格细(浅)"""
    ax.xaxis.set_major_locator(MultipleLocator(xmaj))
    ax.xaxis.set_minor_locator(MultipleLocator(xmin))
    ax.yaxis.set_major_locator(MultipleLocator(ymaj))
    ax.yaxis.set_minor_locator(MultipleLocator(ymin))
    ax.grid(True, which="minor", ls="-", lw=0.4, color="#dedede", zorder=0)
    ax.grid(True, which="major", ls="-", lw=0.9, color="#9a9a9a", zorder=0)
    ax.tick_params(which="minor", length=0)

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
REFERENCE_DIR = os.path.join(DATA_DIR, "reference")
OUTPUT_DIR = os.path.join(ROOT, "output")


# ---------------------------------------------------------------------------
# 中文字体注册 (Noto Sans CJK)
# ---------------------------------------------------------------------------
def setup_cjk_font():
    candidates = [
        "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    ]
    for path in candidates:
        if os.path.exists(path):
            fm.fontManager.addfont(path)
            # .ttc 第一个 face 名称 (JP 也能完整覆盖中文汉字)
            name = fm.FontProperties(fname=path).get_name()
            plt.rcParams["font.family"] = name
            plt.rcParams["axes.unicode_minus"] = False
            return name
    plt.rcParams["axes.unicode_minus"] = False
    return None


# ---------------------------------------------------------------------------
# 中国 WS/T 423-2022  男童 0~12 月  (整月)
# ---------------------------------------------------------------------------
CN_PCTL = ["P3", "P10", "P25", "P50", "P75", "P90", "P97"]
CN_MONTHS = list(range(0, 13))  # 0..12 月

# 表 A.1  年龄别体重 (kg)
CN_BOY_WEIGHT = {
    0:  [2.8, 3.0, 3.2, 3.5, 3.7, 4.0, 4.2],
    1:  [3.7, 3.9, 4.2, 4.6, 4.9, 5.2, 5.6],
    2:  [4.7, 5.0, 5.4, 5.8, 6.2, 6.7, 7.1],
    3:  [5.5, 5.9, 6.3, 6.8, 7.3, 7.8, 8.3],
    4:  [6.1, 6.5, 7.0, 7.5, 8.1, 8.6, 9.2],
    5:  [6.6, 7.0, 7.5, 8.0, 8.6, 9.2, 9.8],
    6:  [6.9, 7.4, 7.9, 8.4, 9.1, 9.7, 10.3],
    7:  [7.2, 7.7, 8.2, 8.8, 9.5, 10.1, 10.8],
    8:  [7.5, 8.0, 8.5, 9.1, 9.8, 10.4, 11.1],
    9:  [7.7, 8.2, 8.7, 9.4, 10.1, 10.8, 11.5],
    10: [7.9, 8.4, 9.0, 9.6, 10.3, 11.0, 11.8],
    11: [8.1, 8.6, 9.2, 9.8, 10.6, 11.3, 12.0],
    12: [8.3, 8.8, 9.4, 10.1, 10.8, 11.5, 12.3],
}

# 表 A.3  年龄别身长 (cm)
CN_BOY_LENGTH = {
    0:  [47.6, 48.7, 49.9, 51.2, 52.5, 53.6, 54.8],
    1:  [51.3, 52.5, 53.8, 55.1, 56.5, 57.7, 59.0],
    2:  [54.9, 56.2, 57.5, 59.0, 60.4, 61.7, 63.0],
    3:  [58.0, 59.4, 60.7, 62.2, 63.7, 65.1, 66.4],
    4:  [60.5, 61.9, 63.3, 64.8, 66.4, 67.8, 69.1],
    5:  [62.5, 63.9, 65.4, 66.9, 68.5, 69.9, 71.3],
    6:  [64.2, 65.7, 67.1, 68.7, 70.3, 71.8, 73.2],
    7:  [65.7, 67.2, 68.7, 70.3, 71.9, 73.4, 74.9],
    8:  [67.1, 68.6, 70.1, 71.7, 73.4, 74.9, 76.4],
    9:  [68.3, 69.8, 71.4, 73.1, 74.7, 76.3, 77.8],
    10: [69.5, 71.0, 72.6, 74.3, 76.0, 77.6, 79.1],
    11: [70.7, 72.2, 73.8, 75.5, 77.3, 78.8, 80.4],
    12: [71.7, 73.3, 74.9, 76.7, 78.5, 80.1, 81.6],
}

# 表 A.11  年龄别头围 (cm)
CN_BOY_HC = {
    0:  [31.9, 32.7, 33.4, 34.3, 35.2, 36.0, 36.8],
    1:  [34.8, 35.5, 36.2, 37.0, 37.8, 38.5, 39.2],
    2:  [36.9, 37.6, 38.3, 39.1, 39.9, 40.6, 41.3],
    3:  [38.3, 39.0, 39.7, 40.5, 41.3, 42.0, 42.7],
    4:  [39.4, 40.1, 40.8, 41.6, 42.4, 43.1, 43.9],
    5:  [40.3, 41.0, 41.7, 42.5, 43.4, 44.1, 44.9],
    6:  [41.1, 41.8, 42.5, 43.4, 44.2, 44.9, 45.7],
    7:  [41.8, 42.5, 43.2, 44.0, 44.9, 45.6, 46.4],
    8:  [42.4, 43.1, 43.8, 44.6, 45.5, 46.2, 47.0],
    9:  [42.8, 43.5, 44.3, 45.1, 46.0, 46.7, 47.5],
    10: [43.2, 43.9, 44.7, 45.5, 46.4, 47.1, 47.9],
    11: [43.6, 44.3, 45.0, 45.8, 46.7, 47.5, 48.3],
    12: [43.8, 44.6, 45.3, 46.1, 47.0, 47.8, 48.6],
}

# 百分位 -> 颜色 / 线型 (P50 加粗)
CN_STYLE = {
    "P3":  ("#d62728", 1.3, "-"),
    "P10": ("#ff7f0e", 1.3, "-"),
    "P25": ("#2ca02c", 1.3, "--"),
    "P50": ("#1f77b4", 2.4, "-"),
    "P75": ("#2ca02c", 1.3, "--"),
    "P90": ("#ff7f0e", 1.3, "-"),
    "P97": ("#d62728", 1.3, "-"),
}


def overlay_points(ax, points, label, color="black", ls="-", marker="o",
                   xmin=None):
    """在图上叠加实测点 points=[(x,y), ...] 并连线.
    xmin: 仅画 x>=xmin 的点 (中国图 0 月之前没有参照曲线, 矫正月龄为负时跳过)。
    返回是否画出了点。"""
    pts = [(x, y) for x, y in points
           if x is not None and y is not None and (xmin is None or x >= xmin)]
    if not pts:
        return False
    pts.sort()
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    ax.plot(xs, ys, color=color, lw=1.6, ls=ls, marker=marker,
            markersize=6, markerfacecolor="white", markeredgecolor=color,
            markeredgewidth=1.6, zorder=10, label=label)
    return True


def draw_china(ax, metric_dict, unit, title, ylabel, child=None, child_key=None,
               with_box=True, xhi=12, ygrid=None):
    """在指定 ax 上绘制中国 WS/T 423 百分位曲线 + 实测点 (供单图/面板复用)。
    xhi: x轴(月龄)上限, 只画到该月、标签放可见右端 (默认12; 早期可缩到6放大)。
    ygrid: (主格线, 次格线) 覆盖按 unit 的默认值 (头围等窄量程指标用)。"""
    mv = [m for m in CN_MONTHS if m <= xhi]            # 可见月龄
    series = {p: [metric_dict[m][i] for m in mv] for i, p in enumerate(CN_PCTL)}
    for p in CN_PCTL:
        color, lw, ls = CN_STYLE[p]
        ax.plot(mv, series[p], color=color, lw=lw, ls=ls, zorder=3)
        ax.annotate(p, xy=(mv[-1], series[p][-1]),
                    xytext=(-4, 0), textcoords="offset points",
                    ha="right", va="center", fontsize=9,
                    color=color, fontweight="bold")

    drew = False
    if child and child_key:
        name = child.get("name", "宝宝")
        actual = [(m.get("age_months_actual"), m.get(child_key))
                  for m in child["measurements"]]
        drew |= overlay_points(ax, actual, "%s 实足月龄" % name,
                               color="#777777", ls="--", marker="s", xmin=0)
        corr = [(m.get("age_months"), m.get(child_key))
                for m in child["measurements"]]
        drew |= overlay_points(ax, corr, "%s 矫正月龄" % name,
                               color="black", ls="-", marker="o", xmin=0)
    s = growth_stats(child) if (unit == "kg" and child and with_box) else None
    if drew:  # 有评估框时图例让到右下, 腾出左上 (对齐 Fenton 放大图)
        ax.legend(loc="lower right" if s else "upper left",
                  fontsize=9, framealpha=0.9)
    if s:
        ax.text(0.025, 0.975, stats_box_text(s), transform=ax.transAxes,
                va="top", ha="left", fontsize=8, zorder=12,
                family=plt.rcParams["font.family"],
                bbox=dict(boxstyle="round,pad=0.5", fc="#fffbe6",
                          ec="#d4a017", lw=1.2, alpha=0.96))

    ax.set_title(title, fontsize=13, fontweight="bold", pad=10)
    ax.set_xlabel("月龄 (月)", fontsize=11)
    ax.set_ylabel(ylabel, fontsize=11)
    ax.set_xlim(0, xhi)
    ymaj, ymin = ygrid if ygrid else ((1.0, 0.2) if unit == "kg" else (5.0, 1.0))
    style_grid(ax, 1, 0.5, ymaj, ymin)


def draw_china_percentile_history(ax, child):
    """中国 WS/T423 百分位追赶历史；只纳入矫正月龄不小于 0 的记录。"""
    metrics = [
        ("weight_kg", "体重", "black", "-o"),
        ("length_cm", "身长", "#2ca02c", "-s"),
        ("hc_cm", "头围", "#8e44ad", "-^"),
    ]
    all_points = []
    latest_points = []
    for key, name, color, style in metrics:
        points = []
        for m in child.get("measurements", []):
            cmo = m.get("age_months")
            value = m.get(key)
            if cmo is None or cmo < 0 or value is None:
                continue
            if key == "length_cm":
                pct = cn_length_pct(cmo, value)   # 身长有精确 LMS(表B.3反解)
            else:
                pct = _pct_from_cutoffs(_cn_cutoffs(
                    CN_BOY_WEIGHT if key == "weight_kg" else CN_BOY_HC, cmo), value)
            points.append((_parse(m["date"]).toordinal(), pct, m["date"]))
        if not points:
            continue
        points.sort()
        xs = [x for x, _, _ in points]
        ys = [y for _, y, _ in points]
        ax.plot(xs, ys, style, color=color, lw=1.8, ms=5, mfc="white",
                mec=color, label=name, zorder=5)
        all_points.extend(points)
        latest_points.append((name, color, points[-1]))

    if not all_points:
        ax.text(0.5, 0.5, "矫正月龄 0 月后暂无可绘制数据",
                transform=ax.transAxes, ha="center", va="center",
                fontsize=11, color="gray")
        ax.set_axis_off()
        return False

    xs_all = sorted({x for x, _, _ in all_points})
    span = xs_all[-1] - xs_all[0]
    pad = max(1.0, span * 0.04)
    ax.set_xlim(xs_all[0] - pad, xs_all[-1] + pad)
    ymin = min(y for _, y, _ in all_points)
    ymax = max(y for _, y, _ in all_points)
    ylo = max(0, math.floor((ymin - 10) / 5.0) * 5)
    yhi = max(55, math.ceil((ymax + 10) / 5.0) * 5)
    ax.set_ylim(ylo, yhi)

    for pv, label in [(3, "P3"), (10, "P10"), (25, "P25"), (50, "P50")]:
        ax.axhline(pv, color="gray", ls=":", lw=0.8, alpha=0.6)
        ax.text(0.995, pv, label, transform=ax.get_yaxis_transform(),
                ha="right", va="bottom", fontsize=8, color="gray")

    for idx, (name, color, point) in enumerate(latest_points):
        x, pct, dt = point
        offset = (13, -20, -34)[idx % 3]
        ax.annotate("%s %.0f%%\n(%s)" % (name, pct, dt[5:]), xy=(x, pct),
                    xytext=(-6, offset), textcoords="offset points",
                    ha="right", fontsize=8, fontweight="bold", color=color,
                    arrowprops=dict(arrowstyle="->", color=color))

    tick_step = max(1, int(math.ceil(len(xs_all) / 10.0)))
    ticks = xs_all[::tick_step]
    if ticks[-1] != xs_all[-1]:
        ticks.append(xs_all[-1])
    ax.set_xticks(ticks)
    ax.set_xticklabels([date.fromordinal(x).strftime("%-m/%-d") for x in ticks],
                       rotation=45, fontsize=8)
    ax.set_ylabel("百分位 (中国 WS/T 423)", fontsize=11)
    ax.set_xlabel("日期（仅矫正月龄 ≥0）", fontsize=10)
    ax.set_title("中国口径百分位追赶历史 — 体重 / 身长 / 头围",
                 fontsize=13, fontweight="bold", pad=10)
    ax.legend(loc="upper left", fontsize=9)
    ax.grid(True, axis="y", ls=":", lw=0.5, alpha=0.5)
    return True


def plot_china(metric_dict, unit, title, ylabel, fname, child=None, child_key=None):
    fig, ax = plt.subplots(figsize=(10, 7))
    draw_china(ax, metric_dict, unit, title, ylabel, child, child_key)
    ax.text(0.01, -0.11,
            "数据来源: 国家卫健委 WS/T 423-2022 《7岁以下儿童生长标准》  单位: %s" % unit,
            transform=ax.transAxes, fontsize=8, color="gray")
    fig.tight_layout()
    out = os.path.join(OUTPUT_DIR, fname)
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def _cn_zoom_xhi(child):
    """中国图放大窗上限(月): 覆盖最大矫正月龄+2月余量, 夹到 3~12 (对齐 Fenton _zoom_lim)"""
    if child:
        mos = [m["age_months"] for m in child["measurements"]
               if m.get("age_months") is not None]
        if mos:
            return min(12, max(3, int(math.ceil(max(mos))) + 2))
    return 3


def build_china_weight(fig, child):
    """中国 WS/T423 体重页(2行): 0~12月全程 + 放大 (对齐 Fenton 体重页格式)"""
    gs = fig.add_gridspec(2, 1)
    xhi = _cn_zoom_xhi(child)
    draw_china(fig.add_subplot(gs[0]), CN_BOY_WEIGHT, "kg", "年龄别体重 (0~12月全程)",
               "体重 (kg)", child, "weight_kg", with_box=False)
    draw_china(fig.add_subplot(gs[1]), CN_BOY_WEIGHT, "kg", "年龄别体重 (放大 0~%d月)" % xhi,
               "体重 (kg)", child, "weight_kg", xhi=xhi)  # 评估框放本图(报告主页), Fenton 放大图不再重复
    fig.suptitle("中国 WS/T 423-2022 男童 — 体重 (全程 + 放大)",
                 fontsize=15, fontweight="bold")
    fig.supxlabel("数据来源: 国家卫健委 WS/T 423-2022; 灰虚线=实足月龄, 黑实线=矫正月龄",
                  fontsize=8, color="gray")


def build_china_growth(fig, child):
    """中国 WS/T423 身长/头围 + 百分位历史页(2行, 对齐 Fenton 身长/头围页格式)"""
    gs = fig.add_gridspec(2, 1)
    top = gs[0].subgridspec(1, 2)
    xhi = _cn_zoom_xhi(child)
    draw_china(fig.add_subplot(top[0]), CN_BOY_LENGTH, "cm", "年龄别身长",
               "身长 (cm)", child, "length_cm", xhi=xhi)
    draw_china(fig.add_subplot(top[1]), CN_BOY_HC, "cm", "年龄别头围",
               "头围 (cm)", child, "hc_cm", xhi=xhi, ygrid=(1.0, 0.5))
    if child:
        draw_china_percentile_history(fig.add_subplot(gs[1]), child)
    fig.suptitle("中国 WS/T 423-2022 — 身长 / 头围 + 百分位追赶历史",
                 fontsize=15, fontweight="bold")
    fig.supxlabel("数据来源: 国家卫健委 WS/T 423-2022; 灰虚线=实足月龄, 黑实线=矫正月龄",
                  fontsize=8, color="gray")


def plot_china_weight(child, out_fname):
    fig = plt.figure(figsize=(11, 15), layout="constrained")
    build_china_weight(fig, child)
    out = os.path.join(OUTPUT_DIR, out_fname)
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out


def plot_china_growth(child, out_fname):
    fig = plt.figure(figsize=(11, 15), layout="constrained")
    build_china_growth(fig, child)
    out = os.path.join(OUTPUT_DIR, out_fname)
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out


# ---------------------------------------------------------------------------
# Fenton 2013 第三代早产儿生长曲线 (男婴)
# ---------------------------------------------------------------------------
FENTON_LINES = ["3%", "10%", "50%", "90%", "97%"]
FENTON_STYLE = {
    "3%":  ("#d62728", 1.4, "-"),
    "10%": ("#ff7f0e", 1.4, "-"),
    "50%": ("#1f77b4", 2.4, "-"),
    "90%": ("#ff7f0e", 1.4, "-"),
    "97%": ("#d62728", 1.4, "-"),
}


# Fenton 第三代 (2025) 官方 LMS, 按【实际胎龄/矫正胎龄】索引: {metric: {week(int): [L, M, S]}}
# 由官方计算器 peditools.org/fenton2025 逐周反解 (extract_peditools_lms.py)。
# peditools 已内置完成周修正与足月段→WHO 的官方平滑, 故这里直接按实际年龄查表,
# 无需再做 shift 或 meta/WHO 拼接 —— 与官方计算器逐点一致。
FENTON_LMS = json.load(open(os.path.join(REFERENCE_DIR, "fenton2025_boys_lms_peditools.json")))
_ND = NormalDist()
# 绘图配置: metric_key -> (LMS键, M->显示单位换算, y轴标签, 标题词, (y主格,y次格))
FENTON_METRICS = {
    "weight_kg": ("weight_g", 0.001, "体重 (kg)", "体重", (0.5, 0.1)),
    "length_cm": ("length_cm", 1.0, "身长 (cm)", "身长", (2.0, 0.5)),
    "hc_cm":     ("hc_cm", 1.0, "头围 (cm)", "头围", (1.0, 0.5)),
}


def lms_value(L, M, S, pct):
    """LMS -> 第 pct 百分位的测量值"""
    z = _ND.inv_cdf(pct / 100.0)
    if abs(L) < 1e-6:
        return M * math.exp(S * z)
    return M * (1 + L * S * z) ** (1.0 / L)


def lms_pctl(L, M, S, x):
    """测量值 x -> 百分位 (反算)"""
    if abs(L) < 1e-6:
        z = math.log(x / M) / S
    else:
        z = ((x / M) ** L - 1) / (L * S)
    return _ND.cdf(z) * 100.0


def interp_lms(table, ga):
    """整周 LMS 表线性插值到任意孕周 ga; 超界返回端点"""
    gas = sorted(table)
    if ga <= gas[0]:
        return table[gas[0]]
    if ga >= gas[-1]:
        return table[gas[-1]]
    lo = max(g for g in gas if g <= ga)
    hi = min(g for g in gas if g >= ga)
    if lo == hi:
        return table[lo]
    f = (ga - lo) / (hi - lo)
    a, b = table[lo], table[hi]
    return [a[i] + (b[i] - a[i]) * f for i in range(3)]


def fenton_table(metric_key):
    lms_key = FENTON_METRICS[metric_key][0]
    return {int(g): v for g, v in FENTON_LMS[lms_key].items()}


def fenton_lms(metric_key, pma_w):
    """实际胎龄 pma_w 处的 (L, M_显示单位, S) —— 官方 peditools 表直接插值"""
    scale = FENTON_METRICS[metric_key][1]
    L, M, S = interp_lms(fenton_table(metric_key), pma_w)
    return L, M * scale, S


def fenton_value(metric_key, pma_w, pct):
    """实际胎龄 pma_w 处第 pct 百分位测量值 (显示单位); 全程官方 peditools 数据"""
    L, M, S = fenton_lms(metric_key, pma_w)
    return lms_value(L, M, S, pct)


# WHO 2006 男婴日龄 LMS (显示单位 kg/cm); Fenton 在 50w 与 WHO 重合 -> 续接参照
WHO_LMS = json.load(open(os.path.join(REFERENCE_DIR, "who2006_boys_lms.json")))
WHO_SHIFT_W = 40.5      # WHO age0 对齐 PMA 40.5w
FENTON_MAX_W = 50.0     # Fenton 上限; 之上用 WHO 续接


def combined_lms(metric_key, pma_w):
    """连续参照: ≤50w 用 Fenton(已含40-50w WHO拼接), >50w 用 WHO(矫正龄). 二者50w重合 -> 连续。"""
    if pma_w <= FENTON_MAX_W or metric_key not in WHO_LMS:
        return fenton_lms(metric_key, pma_w)
    day = (pma_w - WHO_SHIFT_W) * 7.0
    table = {int(d): v for d, v in WHO_LMS[metric_key].items()}
    return interp_lms(table, day)   # WHO 的 M 本就是显示单位(kg/cm)


def combined_value(metric_key, pma_w, pct):
    """Fenton→WHO 连续参照下第 pct 百分位测量值 (显示单位)"""
    L, M, S = combined_lms(metric_key, pma_w)
    return lms_value(L, M, S, pct)


def draw_fenton(ax, metric_key, child=None, xlim=None, title=None, with_box=True):
    """在指定 ax 上绘制一条 Fenton 第三代曲线 + 实测点 (供单图/面板复用)"""
    ylabel = FENTON_METRICS[metric_key][2]
    gas = sorted(fenton_table(metric_key))
    lo, hi = xlim if xlim else (max(34, gas[0]), gas[-1])
    n = int(round((hi - lo) / 0.25))
    xs = [lo + i * 0.25 for i in range(n + 1)]
    for p in FENTON_LINES:
        pp = float(p.rstrip("%"))
        y = [fenton_value(metric_key, x, pp) for x in xs]
        color, lw, ls = FENTON_STYLE[p]
        ax.plot(xs, y, color=color, lw=lw, ls=ls, zorder=3)
        ax.annotate(p, xy=(xs[-1], y[-1]), xytext=(4, 0),
                    textcoords="offset points", va="center",
                    fontsize=9, color=color, fontweight="bold")

    is_weight = metric_key == "weight_kg"
    # 三项图均叠加中国 WS/T423；中国标准从足月40w/矫正0月开始。
    draw_cn_overlay(ax, metric_key, lo, hi, scale=1)
    if child:
        pts = [(m.get("cga_weeks"), m.get(metric_key)) for m in child["measurements"]]
        if overlay_points(ax, pts, child.get("name", "宝宝") + " 矫正胎龄"):
            ax.legend(loc="lower right" if is_weight else "upper left",
                      fontsize=9, framealpha=0.9)
        if is_weight and with_box:
            s = growth_stats(child)
            if s:
                ax.text(0.025, 0.975, stats_box_text(s), transform=ax.transAxes,
                        va="top", ha="left", fontsize=8, zorder=12,
                        family=plt.rcParams["font.family"],
                        bbox=dict(boxstyle="round,pad=0.5", fc="#fffbe6",
                                  ec="#d4a017", lw=1.2, alpha=0.96))

    ax.set_title(title if title else FENTON_METRICS[metric_key][3],
                 fontsize=13, fontweight="bold", pad=10)
    ax.set_xlabel("胎龄 / 矫正胎龄 (周)", fontsize=11)
    ax.set_ylabel(ylabel, fontsize=11)
    ax.set_xlim(lo, hi)
    ymaj, ymin = FENTON_METRICS[metric_key][4]
    style_grid(ax, *( (1, 0.5) if (hi - lo) <= 12 else (2, 1) ), ymaj=ymaj, ymin=ymin)
    if lo <= 40 <= hi:
        ax.axvline(40, color="gray", lw=0.8, ls="--", alpha=0.6)
        ax.text(40, ax.get_ylim()[0], " 足月40w", fontsize=8, color="gray", va="bottom")


def plot_fenton(metric_key, title, out_fname, child=None, xlim=None):
    fig, ax = plt.subplots(figsize=(10, 7))
    draw_fenton(ax, metric_key, child, xlim, title=title)
    ax.text(0.01, -0.11,
            "数据来源: Fenton 第三代 2025 官方计算器 peditools.org/fenton2025 逐周反解 "
            "(Fenton TR et al. 2025, doi:10.1111/ppe.70035); 按实际/矫正胎龄, 与官方计算器一致",
            transform=ax.transAxes, fontsize=8, color="gray")
    fig.tight_layout()
    out = os.path.join(OUTPUT_DIR, out_fname)
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def _wpct(m):
    """该测量的体重百分位 (Fenton→WHO 连续参照, 与百分位历史页同口径)"""
    return lms_pctl(*combined_lms("weight_kg", m["cga_weeks"]), m["weight_kg"])


def _cn_wpct(m):
    """该测量的体重百分位 (中国 WS/T423 口径, 与中国百分位历史页同口径)"""
    return _pct_from_cutoffs(_cn_cutoffs(CN_BOY_WEIGHT, m["age_months"]), m["weight_kg"])


# 报告各内容页标题 (封面目录 ↔ PDF 顺序 single source of truth)
TOC = [
    "中国 WS/T 423-2022 — 体重 (全程 + 放大)",
    "中国 WS/T 423-2022 — 身长 / 头围 + 百分位追赶历史",
    "Fenton 第三代(2025) — 体重 (连续 + 放大)",
    "Fenton 第三代(2025) — 身长 / 头围 + 百分位追赶历史",
    "每日摄入与增重 — 喂养追赶曲线",
    "近七日自然日喂养明细 — 逐顿奶量与热量",
]


def build_cover(fig, child):
    """报告封面 (满版 A4, 无坐标轴): 标题 + 基本信息/最新状态卡 + 成长轨迹 + 目录"""
    from matplotlib.patches import FancyBboxPatch, Rectangle
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    NAVY, BLUE, INK, GRAY = "#2f5d8a", "#3b6fb0", "#22303c", "#6b7a88"

    def card(x, y, w, h, fc, ec, lw=1.3):
        ax.add_patch(FancyBboxPatch((x, y), w, h, transform=ax.transAxes,
                     boxstyle="round,pad=0.006,rounding_size=0.012",
                     fc=fc, ec=ec, lw=lw, zorder=2, clip_on=False))

    name = (child or {}).get("name", "宝宝")
    # —— 顶部色带 ——
    ax.add_patch(Rectangle((0, 0.845), 1, 0.155, transform=ax.transAxes,
                 fc=BLUE, ec="none", zorder=1, clip_on=False))
    ax.add_patch(Rectangle((0, 0.838), 1, 0.007, transform=ax.transAxes,
                 fc="#e8b84b", ec="none", zorder=1, clip_on=False))  # 金色细线点缀
    ax.text(0.5, 0.928, "%s · 生长发育报告" % name, transform=ax.transAxes,
            ha="center", va="center", fontsize=30, fontweight="bold", color="white")
    ax.text(0.5, 0.876, "早产男婴生长追踪  ·  Fenton 第三代(2025) + WHO 2006 + 中国 WS/T 423",
            transform=ax.transAxes, ha="center", va="center", fontsize=12.5,
            color="#dbe7f4")

    # —— 两张信息卡 ——
    s = growth_stats(child) if child else None
    by = lambda d: _parse(d)
    ms = sorted((m for m in child["measurements"] if m.get("weight_kg") and m.get("cga_weeks")),
                key=lambda m: m["date"]) if child else []

    def kv_block(x0, top, title, rows, bottom=0.577):
        ax.text(x0 + 0.025, top - 0.028, title, transform=ax.transAxes,
                fontsize=14, fontweight="bold", color=NAVY)
        ax.plot([x0 + 0.025, x0 + 0.40], [top - 0.05, top - 0.05],
                transform=ax.transAxes, color="#c9d8e8", lw=1.1)
        sp = min(0.038, (top - 0.085 - bottom) / max(1, len(rows) - 1))  # 行距自适应
        for i, (k, v) in enumerate(rows):
            yy = top - 0.085 - i * sp
            ax.text(x0 + 0.03, yy, k, transform=ax.transAxes, fontsize=11, color=GRAY)
            ax.text(x0 + 0.165, yy, v, transform=ax.transAxes, fontsize=11.5,
                    color=INK, fontweight="bold")

    # 小数周转换为“周+天”显示。
    gaw = (child or {}).get("birth_ga_weeks", 0)
    gw, gd = int(gaw), int(round((gaw - int(gaw)) * 7))
    info_rows = [
        ("姓名", name),
        ("性别", "男" if (child or {}).get("sex") == "male" else "女"),
        ("出生日期", (child or {}).get("birth_date", "—")),
        ("出生胎龄", "%d周%d天 (%d+%d)" % (gw, gd, gw, gd)),
        ("预产期", (child or {}).get("due_date", "—")),
    ]
    card(0.06, 0.565, 0.42, 0.25, "#f5f9fd", "#c9d8e8")
    kv_block(0.06, 0.815, "基本信息", info_rows)

    if s:
        flag = "√ 追赶中" if s["g_kg_day"] >= s["gk_hi"] else (
               "√ 维持" if s["g_kg_day"] >= s["gk_lo"] else "⚠ 低于维持线")
        ld = _parse(s["date"])
        actual_d = (ld - _parse(child["birth_date"])).days if child.get("birth_date") else None
        corr_d = (ld - _parse(child["due_date"])).days if child.get("due_date") else None
        corr_str = ("%d 天" % corr_d if corr_d is not None and corr_d >= 0
                    else ("%d 天 (未足月)" % corr_d if corr_d is not None else "—"))
        age_str = ("实%d / 矫%d 天" % (actual_d, corr_d)
                   if actual_d is not None and corr_d is not None else "—")
        cw = int(s["cga"]); cd = int(round((s["cga"] - cw) * 7))
        if cd == 7:
            cw, cd = cw + 1, 0
        stat_rows = [
            ("矫正胎龄", "%d周%d天 (%d+%d)" % (cw, cd, cw, cd)),
            ("日龄", age_str),
            ("体重", "%.0f g" % s["weight"]),
            ("当前百分位", "中国 第%.0f · Fenton 第%.0f" % (_cn_wpct(ms[-1]), _wpct(ms[-1]))),
            ("近%d日增速" % s["days"], "%.0f g/天 · %.1f g/kg/天" % (s["g_day"], s["g_kg_day"])),
        ]
        card(0.52, 0.565, 0.42, 0.25, "#f5f9fd", "#c9d8e8")
        kv_block(0.52, 0.815, "最新状态 (截至 %s)" % s["date"][5:], stat_rows)

    # —— 成长轨迹 ——
    if ms:
        birth_p = _wpct(ms[0])
        nad = min(ms, key=_wpct)
        nad_p = _wpct(nad)
        last_p = _wpct(ms[-1])
        card(0.06, 0.40, 0.88, 0.14, "#fff6e6", "#e6b85c")
        ax.text(0.085, 0.515, "成长轨迹", transform=ax.transAxes,
                fontsize=14, fontweight="bold", color="#a9722a")
        ax.text(0.5, 0.468,
                "出生 第%.0f%%  →   谷底 第%.0f%% (%s · 生理性体重下降)   →   最新 第%.0f%%"
                % (birth_p, nad_p, nad["date"][5:], last_p),
                transform=ax.transAxes, ha="center", va="center",
                fontsize=13, fontweight="bold", color=INK)
        lmeas = [m for m in child["measurements"]
                 if m.get("length_cm") and m.get("cga_weeks")]
        if lmeas:
            lp = lms_pctl(*combined_lms("length_cm", lmeas[-1]["cga_weeks"]),
                          lmeas[-1]["length_cm"])
            diff = lp - last_p
            read = ("体型匀称" if abs(diff) <= 10 else
                    "偏瘦长 · 体重待追上身长" if diff > 0 else "偏壮 · 体重领先身长")
            line2 = "体重 第%.0f%%  vs  身长 第%.0f%%  —  %s（看后页趋势）" % (last_p, lp, read)
        else:
            line2 = "温和追赶中 — 不激进冲 50th（详见后页）"
        ax.text(0.5, 0.428, line2, transform=ax.transAxes, ha="center", va="center",
                fontsize=10.5, color="#8a6d3b")

    # —— 报告内容(目录) ——
    ax.text(0.06, 0.355, "报告内容", transform=ax.transAxes,
            fontsize=14, fontweight="bold", color=NAVY)
    ax.plot([0.06, 0.94], [0.337, 0.337], transform=ax.transAxes,
            color="#c9d8e8", lw=1.1)
    for i, title in enumerate(TOC):
        yy = 0.305 - i * 0.042
        ax.text(0.075, yy, "第 %d 页" % (i + 2), transform=ax.transAxes,
                fontsize=11, fontweight="bold", color=BLUE)
        ax.text(0.20, yy, title, transform=ax.transAxes, fontsize=11.5, color=INK)
        ax.plot([0.06, 0.94], [yy - 0.022, yy - 0.022], transform=ax.transAxes,
                color="#eef2f6", lw=0.8)

    # —— 页脚 ——
    today = date.today().isoformat()
    ax.text(0.5, 0.052, "生成日期 %s   ·   数据来源: Fenton第三代2025 "
            "(doi:10.1111/ppe.70035) 续接 WHO 2006 · 中国 WS/T 423-2022" % today,
            transform=ax.transAxes, ha="center", fontsize=8.5, color=GRAY)
    ax.text(0.5, 0.028, "本报告供儿科医生参考，不替代临床判断",
            transform=ax.transAxes, ha="center", fontsize=9, color="#9aa6b0",
            style="italic")


def _zoom_lim(child):
    if child:
        cgas = [m["cga_weeks"] for m in child["measurements"] if m.get("cga_weeks")]
        if cgas:
            return (34, min(50, int(max(cgas)) + 3))
    return None


def build_fenton_weight(fig, child):
    """Fenton 体重页(2行): 连续体重(Fenton→WHO) + 体重放大"""
    gs = fig.add_gridspec(2, 1)
    draw_fenton_who(fig.add_subplot(gs[0]), child)
    zlim = _zoom_lim(child)
    draw_fenton(fig.add_subplot(gs[1]), "weight_kg", child, xlim=zlim, with_box=False,
                title="体重 (放大%s)" % ("%d-%dw" % zlim if zlim else ""))  # 评估框挪到中国放大图
    fig.suptitle("Fenton 第三代(2025) 早产男婴 — 体重 (连续 + 放大)",
                 fontsize=15, fontweight="bold")
    fig.supxlabel("数据来源: Fenton第三代2025(peditools反解) 续接 WHO2006; doi:10.1111/ppe.70035",
                  fontsize=8, color="gray")


def build_fenton_growth(fig, child):
    """Fenton 身长/头围 + 百分位历史页(2行)"""
    gs = fig.add_gridspec(2, 1)
    top = gs[0].subgridspec(1, 2)
    draw_fenton(fig.add_subplot(top[0]), "length_cm", child, xlim=(34, 50), title="身长")
    draw_fenton(fig.add_subplot(top[1]), "hc_cm", child, xlim=(34, 50), title="头围")
    if child:
        draw_percentile_history(fig.add_subplot(gs[1]), child)
    fig.suptitle("Fenton 第三代(2025) — 身长 / 头围 + 百分位追赶历史",
                 fontsize=15, fontweight="bold")
    fig.supxlabel("数据来源: Fenton第三代2025(peditools反解) 续接 WHO2006; doi:10.1111/ppe.70035",
                  fontsize=8, color="gray")


def plot_fenton_weight(child, out_fname):
    fig = plt.figure(figsize=(13, 13), layout="constrained")
    build_fenton_weight(fig, child)
    out = os.path.join(OUTPUT_DIR, out_fname)
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out


def plot_fenton_growth(child, out_fname):
    fig = plt.figure(figsize=(13, 13), layout="constrained")
    build_fenton_growth(fig, child)
    out = os.path.join(OUTPUT_DIR, out_fname)
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out


def _parse(d):
    y, m, dd = (int(x) for x in d.split("-"))
    return date(y, m, dd)


def ref_velocity(cga):
    """该矫正胎龄下中位线自身的增重速率 (g/kg/天); 用 Fenton→WHO 连续参照"""
    m0 = combined_value("weight_kg", cga, 50) * 1000.0
    m1 = combined_value("weight_kg", cga + 1, 50) * 1000.0
    return (m1 - m0) / 7.0 / (m0 / 1000.0)


CATCHUP_MARGIN = 5.0   # 追赶余量 g/kg/天 (目标上沿 = 维持线 + 余量)


def target_band(cga):
    """随胎龄自适应的增重目标带 (g/kg/天): 下沿=维持(中位速率), 上沿=积极追赶"""
    lo = ref_velocity(cga)
    return lo, lo + CATCHUP_MARGIN


def daily_target_rate(cga, weight_g, N_months=None, target_pct=50):
    """今日【瞬时】所需日增速 g/kg/天, 已含未来 g/kg 自然下降预期。
    沿轨迹: 从当前百分位 p0 线性爬升到 target_pct(历时 N_months), 取今日(到明日)的斜率。
    N_months=None 表示维持当前百分位。基于 Fenton→WHO 连续参照(目标=WHO/Fenton同源P50)。"""
    L0, M0, S0 = combined_lms("weight_kg", cga)
    p0 = lms_pctl(L0, M0, S0, weight_g / 1000.0)
    p_next = p0 if N_months is None else p0 + (target_pct - p0) / (N_months * 30.44)
    L1, M1, S1 = combined_lms("weight_kg", cga + 1.0 / 7.0)   # +1 天
    tw = lms_value(L1, M1, S1, p_next) * 1000.0
    return (tw - weight_g) / (weight_g / 1000.0)


CN_PCTS = [3, 10, 25, 50, 75, 90, 97]   # 中国表的7个百分位列


def _cn_cutoffs(table, cmo):
    """中国表(CN_BOY_*)在矫正月龄 cmo(<0按0月) 的7个百分位切点, 整月间线性插值"""
    cmo = max(0.0, cmo)
    lo = min(int(cmo), 12)
    hi = min(lo + 1, 12)
    f = cmo - lo
    return [table[lo][i] + (table[hi][i] - table[lo][i]) * f for i in range(7)]


def _pct_from_cutoffs(cuts, val):
    """val 落在7切点(对应 CN_PCTS)中的百分位, 切点间线性插值; 超界夹到 1/99"""
    if val <= cuts[0]:
        return max(1.0, CN_PCTS[0] * val / cuts[0])
    if val >= cuts[-1]:
        return 99.0
    for i in range(6):
        if cuts[i] <= val <= cuts[i + 1]:
            return CN_PCTS[i] + (CN_PCTS[i + 1] - CN_PCTS[i]) * (val - cuts[i]) / (cuts[i + 1] - cuts[i])
    return 50.0


def _val_from_cutoffs(cuts, pct):
    """给定百分位 pct, 在7切点中插值出对应数值"""
    if pct <= CN_PCTS[0]:
        return cuts[0]
    if pct >= CN_PCTS[-1]:
        return cuts[-1]
    for i in range(6):
        if CN_PCTS[i] <= pct <= CN_PCTS[i + 1]:
            return cuts[i] + (cuts[i + 1] - cuts[i]) * (pct - CN_PCTS[i]) / (CN_PCTS[i + 1] - CN_PCTS[i])
    return cuts[3]


# 中国身长 LMS (由 SD 表 B.3 反解, 已验证复原 A.3 偏差≤0.05cm; 体重因舍入不可靠故不用)
_WST423_LMS = json.load(open(os.path.join(REFERENCE_DIR, "wst423_boys_lms.json")))
CN_LEN_LMS = {int(k): v for k, v in _WST423_LMS["length_cm"].items()}


def cn_length_lms(cmo):
    """中国年龄别身长 LMS @ 矫正月龄(<0按0, 整月间线性插值)"""
    return interp_lms(CN_LEN_LMS, max(0.0, cmo))


def cn_length_pct(cmo, length_cm):
    """身长在中国 WS/T423 年龄别身长上的百分位 @ 矫正月龄 —— 精确 LMS(表B.3反解)"""
    return lms_pctl(*cn_length_lms(cmo), length_cm)


def fit_length_at(child, target_cga):
    """用已有身长点线性拟合 身长~矫正胎龄, 外推到 target_cga(cm)。
    早产宝宝当前身长是 0月前的值, 外推到 cga40(=0月)才是匀称目标的正确标的。
    点数<2 时退回最近一次身长。返回 (身长cm, 点数)。"""
    pts = [(m["cga_weeks"], m["length_cm"]) for m in child["measurements"]
           if m.get("length_cm") and m.get("cga_weeks")]
    if not pts:
        return None, 0
    if len(pts) < 2:
        return pts[-1][1], 1
    n = len(pts)
    mx = sum(c for c, _ in pts) / n
    my = sum(l for _, l in pts) / n
    sxx = sum((c - mx) ** 2 for c, _ in pts)
    sxy = sum((c - mx) * (l - my) for c, l in pts)
    slope = sxy / sxx if sxx else 0.0
    return my + slope * (target_cga - mx), n


def china_target_who_pct(date_str, N_months, due, cn_pct=50):
    """把'N月后中国体重第cn_pct百分位'换算成它在 WHO/Fenton 参照上的百分位。
    cn_pct=目标在中国标准上的百分位(默认50; 现用'他的中国身长百分位'做匀称目标)。"""
    cmo = (_parse(date_str).toordinal() + int(N_months * 30.44) - due.toordinal()) / 30.44
    pma = 40.0 + max(0.0, cmo) * 30.44 / 7.0
    cn_wt = _val_from_cutoffs(_cn_cutoffs(CN_BOY_WEIGHT, cmo), cn_pct)  # 中国该百分位体重(kg)
    return lms_pctl(*combined_lms("weight_kg", pma), cn_wt)


def growth_stats(child, window_days=7):
    """计算最新体重状态与近 window_days 增重速度。返回 dict 或 None。"""
    ms = sorted((m for m in child.get("measurements", []) if m.get("weight_kg")),
                key=lambda m: m["date"])
    if len(ms) < 2:
        return None
    last = ms[-1]
    ld = _parse(last["date"])
    w_last = last["weight_kg"] * 1000.0
    # 取最接近 window_days 之前的一条作为基准
    tgt = ld.toordinal() - window_days
    prev = min(ms[:-1], key=lambda m: abs(_parse(m["date"]).toordinal() - tgt))
    days = (ld - _parse(prev["date"])).days
    w_prev = prev["weight_kg"] * 1000.0
    g_day = (w_last - w_prev) / days if days else 0.0
    avg_kg = (w_last + w_prev) / 2000.0
    g_kg_day = g_day / avg_kg if avg_kg else 0.0
    L, M, S = fenton_lms("weight_kg", last["cga_weeks"])
    pct = lms_pctl(L, M, S, last["weight_kg"])
    kg = w_last / 1000.0
    # 窗口内逐日(逐次)增重: 取 prev..last 区间的连续测量两两差
    win = [m for m in ms if _parse(m["date"]) >= _parse(prev["date"])]
    daily = []
    for a, b in zip(win[:-1], win[1:]):
        gap = (_parse(b["date"]) - _parse(a["date"])).days
        dg = (b["weight_kg"] - a["weight_kg"]) * 1000.0
        avg = (a["weight_kg"] + b["weight_kg"]) / 2.0   # kg
        gkg = dg / gap / avg if (gap and avg) else 0.0   # g/kg/天
        mo, da = b["date"].split("-")[1:]
        daily.append(("%d/%d" % (int(mo), int(da)), dg, gkg, gap))
    # 最新奶量 (mL/kg/天) — 仅取窗口完整(次日凌晨数据齐)的天
    feeds = [m for m in ms if m.get("feed_ml") and m.get("feed_window_complete")]
    feed = None
    if feeds:
        fm = feeds[-1]
        actual_ml = fm.get("feed_ml_actual", fm["feed_ml"])   # 实际奶量(配方折算)
        feed = {"date": fm["date"], "ml": actual_ml,
                "ml_kg": actual_ml / fm["weight_kg"]}
    # 多窗口均速 (两端点法): 3/7/14/21 天, 取最接近目标日的实测为基准
    def _rate(W):
        t = ld.toordinal() - W
        cands = [m for m in ms[:-1]]
        if not cands:
            return None
        p = min(cands, key=lambda m: abs(_parse(m["date"]).toordinal() - t))
        dd = (ld - _parse(p["date"])).days
        if dd <= 0:
            return None
        wp = p["weight_kg"] * 1000.0
        gd = (w_last - wp) / dd
        return (W, dd, gd, gd / ((w_last + wp) / 2000.0))
    multi = [r for r in (_rate(W) for W in (3, 7, 14, 21, 28)) if r]
    # 随胎龄自适应目标带 (g/kg/天)
    gk_lo, gk_hi = target_band(last["cga_weeks"])
    return {
        "date": last["date"], "weight": w_last, "cga": last["cga_weeks"],
        "pct": pct, "days": days, "g_day": g_day, "g_kg_day": g_kg_day,
        "gk_lo": gk_lo, "gk_hi": gk_hi,
        "target_lo": gk_lo * kg, "target_hi": gk_hi * kg,
        "ok": g_kg_day >= gk_lo, "daily": daily, "feed": feed, "multi": multi,
    }


def stats_box_text(s):
    lo, hi = s["gk_lo"], s["gk_hi"]
    # 逐日增重, 每天单起一行: 日期 +g g/kg; 跨多天的差标注 (Nd)
    lines = []
    for d, dg, gkg, gap in s["daily"]:
        tag = "  %-5s %+4.0f g   %4.1f g/kg" % (d, dg, gkg) + ("" if gap == 1 else " (%dd)" % gap)
        lines.append(tag)
    daily_block = "逐日增重(近%d天):\n" % s["days"] + "\n".join(lines)
    multi_line = ""
    if s.get("multi"):
        rows = ["  %-4s %+4.0f g   %4.1f g/kg" % ("%d日" % (W if dd == W else dd), gd, gk)
                for W, dd, gd, gk in s["multi"]]
        multi_line = "多窗口均速:\n" + "\n".join(rows) + "\n"
    feed_line = ""
    if s.get("feed"):
        f = s["feed"]
        feed_line = "奶量(%s): %.0f mL = %.0f mL/kg/天" % (
            f["date"][5:], f["ml"], f["ml_kg"])
    return (
        "■ 生长记录 (截至 %s)\n"
        "当前体重 %.0fg  矫正胎龄 %.1fw  第%.0f百分位\n"
        "%s"
        "参照(矫正%.0fw P50增速带): %.1f–%.1f g/kg/天 (%.0f–%.0f g/天)\n"
        "%s\n%s"
        % (s["date"], s["weight"], s["cga"], s["pct"],
           multi_line, s["cga"], lo, hi,
           s["target_lo"], s["target_hi"], daily_block, feed_line)
    )


def derive_ages(child):
    """根据 date 自动计算每条记录的 cga_weeks(矫正胎龄,周) 与 age_months(矫正月龄).
    已显式给出的 cga_weeks/age_months 不覆盖。早产: 矫正胎龄=出生胎龄+生后周数;
    矫正月龄=从预产期起算的月数(预产期前为负,落不进中国图)。"""
    birth = _parse(child["birth_date"]) if child.get("birth_date") else None
    due = _parse(child["due_date"]) if child.get("due_date") else None
    ga = child.get("birth_ga_weeks")
    feed_cfg = feeding_settings(child)
    day_start = feed_cfg["day_start_hour"]
    fallback_feeds = feed_cfg["fallback_feeds"]
    for m in child.get("measurements", []):
        if not m.get("date"):
            continue
        dt = _parse(m["date"])
        if m.get("cga_weeks") is None and birth and ga is not None:
            m["cga_weeks"] = round(ga + (dt - birth).days / 7.0, 2)
        if m.get("age_months") is None and due is not None:
            m["age_months"] = round((dt - due).days / 30.4375, 2)
        if m.get("age_months_actual") is None and birth is not None:
            m["age_months_actual"] = round((dt - birth).days / 30.4375, 2)

    # 喂养日窗口对齐到 9:00 (体重 8:30 量): 增重 8:30(D)->8:30(D+1) 对应的喂养窗口
    # = 当日 hour>=9 的顿 + 次日 hour<9(0/3/6) 的顿。这样柱与增重线因果对齐。
    by_date = {m["date"]: m for m in child.get("measurements", []) if m.get("date")}
    has = lambda x: isinstance(x, list) and x and isinstance(x[0], (list, tuple))
    for m in child.get("measurements", []):
        fl = m.get("feeds")
        if not has(fl):
            continue
        cur = [f for f in fl if f[FEED_HOUR] >= day_start]         # 本日称重后第一顿起
        nxt = by_date.get((_parse(m["date"]) + timedelta(days=1)).isoformat())
        nxt_tail = ([f for f in nxt.get("feeds", []) if f[FEED_HOUR] < day_start] if nxt else [])
        real = bool(nxt_tail)
        if real:
            tail = nxt_tail
        else:    # 缺次日实测: 次晨按 fallback_feeds 的 hour<9 顿估算
            tail = [f for f in fallback_feeds if f[FEED_HOUR] < day_start]
        win = cur + tail
        summary = summarize_feeds(win, feed_cfg)
        m["feed_breast_ml"] = summary["breast_ml"]
        m["feed_formula_ml"] = summary["formula_water_ml"]  # 所有配方加水量(兼容旧字段)
        m["feed_formula_solution_ml"] = summary["formula_solution_ml"]
        m["feed_formula_components"] = summary["formulas"]
        m["feed_ml"] = summary["actual_ml"]
        m["feed_ml_actual"] = summary["actual_ml"]
        m["feed_kcal"] = summary["kcal"]
        m["feeds_n"] = len(win)
        m["feed_window_complete"] = bool(real)
    return child


def load_child():
    path = os.path.join(DATA_DIR, "child_data.json")
    if not os.path.exists(path):
        return None
    child = json.load(open(path))
    child = derive_ages(child)
    has_data = any(
        m.get("weight_kg") or m.get("length_cm") or m.get("hc_cm")
        for m in child.get("measurements", [])
    )
    return child if has_data else None


def weight_at(child, dt):
    """按日期线性插值体重(kg); 超界取端点"""
    ws = sorted(((_parse(m["date"]), m["weight_kg"])
                 for m in child["measurements"] if m.get("weight_kg")))
    if not ws:
        return None
    if dt <= ws[0][0]:
        return ws[0][1]
    if dt >= ws[-1][0]:
        return ws[-1][1]
    for (d0, w0), (d1, w1) in zip(ws[:-1], ws[1:]):
        if d0 <= dt <= d1:
            f = (dt - d0).days / max((d1 - d0).days, 1)
            return w0 + (w1 - w0) * f
    return ws[-1][1]


def plot_feeding(child, out_fname):
    """摄入(mL/kg/天) vs 增重(g/kg/天) 双轴关联图"""
    feeds = [m for m in child["measurements"] if m.get("feed_ml")]
    if not feeds:
        return None
    # 摄入序列: mL/kg/天 (用当日插值体重)
    fx, fy = [], []
    for m in feeds:
        dt = _parse(m["date"])
        w = weight_at(child, dt)
        if w:
            fx.append(dt.toordinal())
            fy.append(m["feed_ml"] / w)
    # 增重序列: 逐日 g/kg/天; 仅展示有奶量数据的时段(对齐, 避开出生降重段)
    lo_ord = min(fx) - 1 if fx else None
    ws = sorted((m for m in child["measurements"] if m.get("weight_kg")),
                key=lambda m: m["date"])
    gx, gy = [], []
    for a, b in zip(ws[:-1], ws[1:]):
        da, db = _parse(a["date"]), _parse(b["date"])
        if lo_ord and db.toordinal() < lo_ord:
            continue
        gap = (db - da).days
        avg = (a["weight_kg"] + b["weight_kg"]) / 2.0
        if gap and avg:
            gx.append(db.toordinal())
            gy.append((b["weight_kg"] - a["weight_kg"]) * 1000.0 / gap / avg)

    fig, axL = plt.subplots(figsize=(10, 6))
    axR = axL.twinx()
    # 目标带
    axL.axhspan(150, 180, color="#cfe8ff", alpha=0.45, zorder=0)
    axR.axhspan(15, 20, color="#d7f0d0", alpha=0.0)  # 占位(同尺度不冲突)
    lL, = axL.plot(fx, fy, "-o", color="#1f77b4", lw=2, ms=6, label="摄入 mL/kg/天")
    lR, = axR.plot(gx, gy, "-s", color="#2ca02c", lw=2, ms=6, label="增重 g/kg/天")
    axR.axhline(15, color="#2ca02c", ls=":", lw=1, alpha=0.7)
    axR.axhline(20, color="#2ca02c", ls=":", lw=1, alpha=0.7)

    axL.set_ylabel("摄入量 (mL/kg/天)", color="#1f77b4", fontsize=12)
    axR.set_ylabel("增重速度 (g/kg/天)", color="#2ca02c", fontsize=12)
    axL.tick_params(axis="y", colors="#1f77b4")
    axR.tick_params(axis="y", colors="#2ca02c")
    axL.set_title("喂养摄入 vs 增重速度 (蓝带=摄入目标150-180, 绿线=增重目标15-20)",
                  fontsize=13, fontweight="bold", pad=12)
    # x 轴日期标签
    allx = sorted(set(fx + gx))
    axL.set_xticks(allx)
    axL.set_xticklabels([date.fromordinal(x).strftime("%-m/%-d") for x in allx],
                        rotation=45, fontsize=8)
    axL.set_xlabel("日期", fontsize=12)
    axL.grid(True, ls=":", lw=0.5, alpha=0.6)
    axL.legend(handles=[lL, lR], loc="upper left", fontsize=10)
    fig.tight_layout()
    out = os.path.join(OUTPUT_DIR, out_fname)
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def plot_intake(child, out_fname):
    """每日摄入趋势 + 奶粉/母乳配比 (堆叠柱状图)"""
    ds = sorted((m for m in child["measurements"] if m.get("feed_ml")),
                key=lambda m: m["date"])
    if not ds:
        return None
    cfg = feeding_settings(child)
    specs = formula_specs(cfg)
    x = list(range(len(ds)))
    formula_series = {
        spec["field"]: [m.get("feed_formula_components", {}).get(
            spec["field"], {}).get("solution_ml", 0) for m in ds]
        for spec in specs
    }
    formula = [sum(formula_series[spec["field"]][i] for spec in specs) for i in x]
    breast = [m.get("feed_breast_ml", 0) for m in ds]
    total = [f + b for f, b in zip(formula, breast)]
    labels = [m["date"][5:] for m in ds]

    fig, ax = plt.subplots(figsize=(11, 6))
    bottom = [0.0] * len(ds)
    for spec in specs:
        values = formula_series[spec["field"]]
        ax.bar(x, values, width=0.7, bottom=bottom, color=spec["color"],
               label="%s(冲调奶量)" % spec["name"])
        bottom = [a + b for a, b in zip(bottom, values)]
    ax.bar(x, breast, width=0.7, bottom=bottom, color="#fd9d4b", label="母乳")
    # 柱顶标注: 总量 + 母乳占比
    for i in x:
        bf = breast[i] / total[i] * 100 if total[i] else 0
        ax.text(i, total[i] + 6, "%d\n母乳%.0f%%" % (total[i], bf),
                ha="center", va="bottom", fontsize=8)
    # 母乳量数字标在母乳段中间(若有)
    for i in x:
        if breast[i] >= 15:
            ax.text(i, formula[i] + breast[i] / 2, "%d" % breast[i],
                    ha="center", va="center", fontsize=7, color="#7a3b00")

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9)
    ax.set_ylabel("每日摄入量 (mL)", fontsize=12)
    ax.set_xlabel("日期", fontsize=12)
    ax.set_ylim(0, max(total) * 1.18)
    ax.set_title("每日摄入量趋势 + 奶粉/母乳配比", fontsize=14, fontweight="bold", pad=12)
    ax.legend(loc="upper left", fontsize=10)
    ax.grid(True, axis="y", ls=":", lw=0.5, alpha=0.6)
    fig.tight_layout()
    out = os.path.join(OUTPUT_DIR, out_fname)
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def feeding_settings(child):
    """读取私人数据文件里的喂养参数；公开源码只提供中性默认值。"""
    defaults = {
        "formula_name": "配方奶",
        "formula_kcal_per_ml_water": 0.67,
        "breast_milk_kcal_per_ml": 0.67,
        "formula_water_to_solution_ratio": 1.0,
        "day_start_hour": 9,
        "feed_order": list(FEED_ORDER),
        "fallback_feeds": [],
    }
    provided = (child or {}).get("feeding_config", {})
    if provided and "feed_order" not in provided:
        raise ValueError("feeding_config 缺少 feed_order；请先迁移为母乳在前、配方在后")
    defaults.update(provided)
    order = defaults["feed_order"]
    if len(order) < 3 or tuple(order[:2]) != FEED_ORDER[:2] or len(set(order)) != len(order):
        raise ValueError("feeding_config.feed_order 必须以 %s 开头，后接一个或多个配方奶加水量字段"
                         % (list(FEED_ORDER[:2]),))
    # 兼容旧单配方配置；新配置用 formulas 为每个配方列声明独立参数。
    if "formulas" not in defaults:
        defaults["formulas"] = {
            order[2]: {
                "name": defaults["formula_name"],
                "kcal_per_ml_water": defaults["formula_kcal_per_ml_water"],
                "water_to_solution_ratio": defaults["formula_water_to_solution_ratio"],
                "color": "#6baed6",
            }
        }
    missing = [field for field in order[2:] if field not in defaults["formulas"]]
    if missing:
        raise ValueError("feeding_config.formulas 缺少字段定义: %s" % missing)
    for field in order[2:]:
        spec = defaults["formulas"][field]
        for key in ("name", "kcal_per_ml_water", "water_to_solution_ratio"):
            if key not in spec:
                raise ValueError("feeding_config.formulas.%s 缺少 %s" % (field, key))
        spec.setdefault("color", "#6baed6")
        spec.setdefault("short_name", spec["name"])
    return defaults


def draw_feeding(axL, child, standard="who"):
    """在指定 axL 上画 feeding 图(堆叠柱+增重线+目标线). standard: who/cn"""
    cfg = feeding_settings(child)
    ds = sorted((m for m in child["measurements"] if m.get("feed_ml")),
                key=lambda m: m["date"])[-28:]   # 柱只保留近28天(4周), 更早的看历史报告
    if not ds:
        return False
    ws = sorted((m for m in child["measurements"] if m.get("weight_kg")),
                key=lambda m: m["date"])
    gain_by_date = {}
    for a, b in zip(ws[:-1], ws[1:]):
        gap = (_parse(b["date"]) - _parse(a["date"])).days
        avg = (a["weight_kg"] + b["weight_kg"]) / 2.0
        if gap and avg:
            gain_by_date[a["date"]] = (b["weight_kg"] - a["weight_kg"]) * 1000.0 / gap / avg

    x = list(range(len(ds)))
    specs = formula_specs(cfg)
    formula_series = {
        spec["field"]: [m.get("feed_formula_components", {}).get(
            spec["field"], {}).get("solution_ml", 0) for m in ds]
        for spec in specs
    }
    formula = [sum(formula_series[spec["field"]][i] for spec in specs) for i in x]
    breast = [m.get("feed_breast_ml", 0) for m in ds]
    total = [f + b for f, b in zip(formula, breast)]
    labels = [m["date"][5:] for m in ds]
    # 体重缺失时前向填充, 仅供画目标线
    is_plan = [m.get("weight_kg") is None for m in ds]
    # 次晨按本日估(缺次日凌晨实测, 用本日凌晨顿填充)
    tail_est = [not m.get("feed_window_complete") for m in ds]

    def eff_w(m):
        if m.get("weight_kg"):
            return m["weight_kg"]
        prior = [w for w in ws if _parse(w["date"]) <= _parse(m["date"])]
        return (prior[-1] if prior else ws[0])["weight_kg"] if ws else None
    eff = [eff_w(m) for m in ds]

    axR = axL.twinx()
    bottom = [0.0] * len(ds)
    formula_bars = []
    for spec in specs:
        values = formula_series[spec["field"]]
        bars = axL.bar(x, values, width=0.68, bottom=bottom, color=spec["color"],
                       label="%s(冲调奶量)" % spec["name"], zorder=2)
        formula_bars.append((spec, values, list(bottom), bars))
        bottom = [a + b for a, b in zip(bottom, values)]
    bB = axL.bar(x, breast, width=0.68, bottom=bottom, color="#fd9d4b",
                 label="母乳", zorder=2)
    for i in x:  # 预估/次晨估: 斜纹+半透明区分, 不冒充完整实测
        if is_plan[i] or tail_est[i]:
            for bb in [bars[i] for _, _, _, bars in formula_bars] + [bB[i]]:
                bb.set_hatch("//"); bb.set_alpha(0.5)
    for i in x:
        bf = breast[i] / total[i] * 100 if total[i] else 0
        tag = "\n(预估)" if is_plan[i] else ("\n(次晨估)" if tail_est[i] else "")
        mlkg = "\n%.0f mL/kg" % (total[i] / eff[i]) if eff[i] else ""   # 按当天体重
        # 柱顶: 总量 + mL/kg(当天体重) + 母乳占比 (预估/未满日加标注)
        axL.text(i, total[i] + 6, "%d mL%s\n母乳%.0f%%%s" % (total[i], mlkg, bf, tag),
                 ha="center", va="bottom", fontsize=5.5, zorder=4)
        # 母乳量(橙段内)
        if breast[i] >= 8:
            axL.text(i, formula[i] + breast[i] / 2, "母乳\n%d" % breast[i],
                     ha="center", va="center", fontsize=6.5, color="#5b2c00", zorder=4)
        # 各配方冲调液量标在各自色段中部。
        for spec, values, starts, _bars in formula_bars:
            if values[i] >= 8:
                axL.text(i, starts[i] + values[i] / 2,
                         "%s\n%d" % (spec["short_name"], values[i]),
                         ha="center", va="center", fontsize=5.8, color="white",
                         fontweight="bold", zorder=4)
        # 热量按各配方自己的加水量系数分别计算。
        wkg = eff[i]   # 预估日用前向填充体重估算 kcal/kg
        if wkg:
            kcal = ds[i].get("feed_kcal", 0)
            axL.text(i, total[i] * 0.04, "≈%d kcal\n%d kcal/kg" % (kcal, kcal / wkg),
                     ha="left", va="center", rotation=90, rotation_mode="anchor",
                     multialignment="center", fontsize=5.3, color="#fff3b0",
                     fontweight="bold", zorder=4)

    gx = [i for i in x if ds[i]["date"] in gain_by_date]
    gy = [gain_by_date[ds[i]["date"]] for i in gx]
    due = _parse(child["due_date"]) if child.get("due_date") else None
    # 匀称目标: 体重追到"他身长所在的百分位"(而非人群50%); 各标准用各自身长参照。
    # 身长用拟合外推到 0月(cga40)的标的——当前身长是足月前的值, 直接用会低估。
    L0, n_len = fit_length_at(child, 40.0)
    if L0:
        lp_who = lms_pctl(*combined_lms("length_cm", 40.0), L0)        # WHO/Fenton @40w
        lp_cn = cn_length_pct(0.0, L0)                                 # 中国 @0月
    else:
        lp_who = lp_cn = 50.0
    tgt_pct = lp_cn if standard == "cn" else lp_who
    mny = [daily_target_rate(ds[i]["cga_weeks"], eff[i] * 1000.0, None) for i in x]
    axR.plot(x, mny, color="#888888", ls=":", lw=1.4, alpha=0.9, zorder=1)
    axR.text(x[-1] + 0.15, mny[-1], "维持", fontsize=7.5, color="#888888",
             va="center", ha="left")
    # 追赶时间线: 2周/3周(短、激进) + 1/2/3月; N 单位=月
    horizons = [("1周", 7 / 30.44, "#c2185b"), ("2周", 14 / 30.44, "#9b59b6"),
                ("3周", 21 / 30.44, "#16a085"), ("1月", 1.0, "#d62728"),
                ("2月", 2.0, "#e6820a"), ("3月", 3.0, "#1f77b4")]
    for lab, N, cc in horizons:
        if standard == "cn" and due:
            # 中国标准无足月前数据: 仅当目标未来点(D+N) 已达预产期(0月)才画, 否则置NaN断开
            ys = []
            for i in x:
                fut = _parse(ds[i]["date"]).toordinal() + int(N * 30.44)
                ys.append(daily_target_rate(ds[i]["cga_weeks"], eff[i] * 1000.0, N,
                          china_target_who_pct(ds[i]["date"], N, due, lp_cn))
                          if fut >= due.toordinal() else float("nan"))
        else:
            ys = [daily_target_rate(ds[i]["cga_weeks"], eff[i] * 1000.0, N, lp_who)
                  for i in x]
        axR.plot(x, ys, color=cc, ls="--", lw=1.2, alpha=0.8, zorder=1)
        # 标签放在该线最后一个有效(非NaN)点
        valid = [i for i in x if not math.isnan(ys[i])]
        if valid:
            xi = valid[-1]
            axR.text(xi + 0.15, ys[xi], lab, fontsize=7, color=cc,
                     va="center", ha="left", fontweight="bold")
    lG, = axR.plot(gx, gy, "-o", color="#2ca02c", lw=2.4, ms=6,
                   markerfacecolor="white", markeredgewidth=2,
                   label="该日喂养→增重", zorder=5)

    axL.set_ylabel("每日实际奶量 (mL,溶液; 各配方按各自冲调比折算)", fontsize=10)
    axR.set_ylabel("增重速度 (g/kg/天)", color="#2ca02c", fontsize=11)
    axR.tick_params(axis="y", colors="#2ca02c")
    axL.set_ylim(0, max(total) * 1.2)
    axR.set_ylim(0, max(gy + [22]) * 1.25 if gy else 30)
    axL.set_xticks(x); axL.set_xticklabels(labels, fontsize=8)
    axL.set_xlim(-1.0, len(x) + 0.8)
    axL.set_xlabel("日期", fontsize=11)
    std_txt = "中国WS/T423" if standard == "cn" else "WHO(=Fenton续接)"
    axL.set_title("目标=%s · 匀称(体重追到0月身长%.1fcm=第%.0f百分位)  (虚线=N月达标所需今日增速; 维持=守当前%%ile)"
                  % (std_txt, L0 if L0 else 0, tgt_pct), fontsize=11, fontweight="bold", pad=10)
    h1, l1 = axL.get_legend_handles_labels()
    axL.legend(h1 + [lG], l1 + ["该日喂养→增重"], loc="upper left", fontsize=8)
    axL.grid(True, axis="y", ls=":", lw=0.5, alpha=0.5)
    return True


def plot_feeding_combined(child, out_fname, standard="who"):
    fig, axL = plt.subplots(figsize=(12, 6.5))
    if not draw_feeding(axL, child, standard):
        plt.close(fig)
        return None
    cfg = feeding_settings(child)
    formula_text = "；".join(
        "%s≈%.0fkcal/100mL水" % (spec["name"], spec["kcal_per_ml_water"] * 100)
        for spec in formula_specs(cfg))
    fig.text(0.01, 0.01,
             "绿点=(次日−当日体重)÷两日均重×1000(标喂养日); 热量: %s；"
             "母乳≈%.0fkcal/100mL; 假设每日同时称重" %
             (formula_text, cfg["breast_milk_kcal_per_ml"] * 100),
             fontsize=8, color="gray")
    fig.tight_layout(rect=[0, 0.03, 1, 1])
    out = os.path.join(OUTPUT_DIR, out_fname)
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def build_feeding_panel(fig, child):
    """在 fig 上绘制 WHO/中国 双标准 feeding (2行). 返回是否有数据"""
    axes = fig.subplots(2, 1)
    ok = draw_feeding(axes[0], child, "cn") & draw_feeding(axes[1], child, "who")
    if not ok:
        return False
    fig.suptitle("每日摄入与增重 (近28日) — 中国WS/T423标准 vs WHO标准 (两套追赶目标对比)",
                 fontsize=15, fontweight="bold")
    cfg = feeding_settings(child)
    fig.supxlabel(
        f"喂养日按{cfg['day_start_hour']}:00起算至次日同一时点前(对齐称重); "
        "柱=该窗口奶粉+母乳(mL,柱内≈总kcal与kcal/kg); "
        "缺次晨实测时按兜底估(斜纹/次晨估); 绿线=该窗口喂养换来的增重(因果对齐)\n"
        "虚线=今日达匀称所需瞬时增速(含未来下降); 目标=各标准上他自己的身长百分位(非人群50%); "
        "中国偏重→同身长百分位更低→目标更缓",
        fontsize=8, color="gray")
    return True


def build_recent_feeding_detail(fig, child, days=7):
    """最近若干自然日逐顿奶量/热量明细表。"""
    ax = fig.add_subplot(111)
    ax.set_axis_off()
    cfg = feeding_settings(child)
    records = sorted(
        (m for m in child.get("measurements", [])
         if isinstance(m.get("feeds"), list) and m["feeds"]),
        key=lambda m: m["date"],
    )[-days:]
    if not records:
        ax.text(0.5, 0.5, "暂无喂养数据", ha="center", va="center", fontsize=14)
        return False

    specs = formula_specs(cfg)
    breast_kcal = cfg["breast_milk_kcal_per_ml"]
    hours = sorted({feed[FEED_HOUR] for m in records for feed in m["feeds"]})
    feed_maps = [{feed[FEED_HOUR]: feed for feed in m["feeds"]} for m in records]

    columns = ["时点"] + [
        "%s\n%s" % (m["date"][5:].replace("-", "/"),
                     ("体重 %.3g kg" % m["weight_kg"])
                     if m.get("weight_kg") else "体重待录")
        for m in records
    ]
    rows = []
    for hour in hours:
        row = ["%02d:00" % hour]
        for fmap in feed_maps:
            feed = fmap.get(hour)
            if feed is None:
                row.append("—")
                continue
            summary = summarize_feeds([feed], cfg)
            amounts = [summary["breast_ml"]] + [
                summary["formulas"][spec["field"]]["water_ml"] for spec in specs]
            row.append("%s mL\n≈%.0f mL · %.1f kcal" %
                       ("+".join("%g" % value for value in amounts),
                        summary["actual_ml"], summary["kcal"]))
        rows.append(row)

    total_row = ["全天合计"]
    for m in records:
        summary = summarize_feeds(m["feeds"], cfg)
        amounts = [summary["breast_ml"]] + [
            summary["formulas"][spec["field"]]["water_ml"] for spec in specs]
        ml_per_kg = summary["actual_ml"] / m["weight_kg"] if m.get("weight_kg") else None
        kcal_per_kg = summary["kcal"] / m["weight_kg"] if m.get("weight_kg") else None
        total_row.append("%s mL\n≈%.0f mL · %.1f kcal\n%s" %
                         ("+".join("%g" % value for value in amounts),
                          summary["actual_ml"], summary["kcal"],
                          ("%.0f mL/kg · %.1f kcal/kg" %
                           (ml_per_kg, kcal_per_kg)) if ml_per_kg else ""))
    rows.append(total_row)

    ax.text(0.5, 0.97, "近七日自然日喂养明细 — 每顿奶量与估算热量",
            transform=ax.transAxes, ha="center", va="top",
            fontsize=17, fontweight="bold", color="#22303c")
    ax.text(0.5, 0.915,
            "每格第1行=%s；第2行=冲调后实际总奶量 · 估算热量" %
            "+".join(["母乳"] + [spec["short_name"] + "加水" for spec in specs]),
            transform=ax.transAxes, ha="center", va="top",
            fontsize=9.5, color="#5f6f7f")

    table = ax.table(cellText=rows, colLabels=columns, cellLoc="center",
                     colWidths=[0.075] + [0.925 / len(records)] * len(records),
                     bbox=[0.02, 0.135, 0.96, 0.73])
    table.auto_set_font_size(False)
    table.set_fontsize(6.5)
    last_row = len(rows)
    for (r, c), cell in table.get_celld().items():
        cell.set_edgecolor("#c7d3df")
        cell.set_linewidth(0.7)
        if r == 0:
            cell.set_facecolor("#3b6fb0")
            cell.get_text().set_color("white")
            cell.get_text().set_fontweight("bold")
            cell.get_text().set_fontsize(7.8)
        elif r == last_row:
            cell.set_facecolor("#fff3cd")
            cell.get_text().set_fontweight("bold")
            cell.get_text().set_fontsize(6.2)
        elif c == 0:
            cell.set_facecolor("#edf3f8")
            cell.get_text().set_fontweight("bold")
        else:
            cell.set_facecolor("#ffffff" if r % 2 else "#f7fafc")

    formula_note = "；".join(
        "%s冲调奶量=加水×%.3f、热量=加水×%.3f" %
        (spec["name"], spec["water_to_solution_ratio"], spec["kcal_per_ml_water"])
        for spec in specs)
    ax.text(0.02, 0.085,
            "计算口径：自然日 00:00–23:59；%s；母乳热量=mL×%.2f。" %
            (formula_note, breast_kcal),
            transform=ax.transAxes, fontsize=8.3, color="#5f6f7f", va="top")
    ax.text(0.02, 0.04,
            "注：热量为估算值，母乳实际热量随泌乳阶段和个体成分波动；请始终按产品说明保持奶粉粉水比例。",
            transform=ax.transAxes, fontsize=8.3, color="#8a6d3b", va="top")
    return True


def plot_feeding_panel(child, out_fname):
    fig = plt.figure(figsize=(13, 14), layout="constrained")
    if not build_feeding_panel(fig, child):
        plt.close(fig)
        return None
    out = os.path.join(OUTPUT_DIR, out_fname)
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out


def draw_cn_overlay(ax, metric_key, lo, hi, scale=1):
    """在 PMA(周)坐标上叠加中国 WS/T423 百分位，紫色虚线。

    中国标准按矫正月龄，从40w/矫正0月起；scale 仅供连续体重图把 kg 转成 g。
    """
    start = max(40.0, lo)
    if hi <= start:
        return
    metric_tables = {
        "weight_kg": CN_BOY_WEIGHT,
        "length_cm": CN_BOY_LENGTH,
        "hc_cm": CN_BOY_HC,
    }
    metric_names = {"weight_kg": "体重", "length_cm": "身长", "hc_cm": "头围"}
    metric_dict = metric_tables[metric_key]
    pct_col = {"3%": 0, "10%": 1, "50%": 3, "90%": 5, "97%": 6}
    cn_x = [start + i * 0.25 for i in range(int((hi - start) / 0.25) + 1)]
    for p, col in pct_col.items():
        ys = []
        for w in cn_x:
            mo = (w - 40) * 7.0 / 30.44
            a = min(int(mo), 12); b = min(a + 1, 12); f = mo - a
            ys.append((metric_dict[a][col] + (metric_dict[b][col] - metric_dict[a][col]) * f) * scale)
        ax.plot(cn_x, ys, color="#8e44ad", ls=(0, (4, 2)), lw=1.0, alpha=0.75, zorder=2)
        ax.annotate("中" + p, xy=(cn_x[0], ys[0]), xytext=(3, 0),
                    textcoords="offset points", ha="left", va="center",
                    fontsize=6.5, color="#8e44ad")
    ax.plot([], [], color="#8e44ad", ls=(0, (4, 2)), lw=1.0,
            label="中国WS/T423%s(矫正龄,≥40w)" % metric_names[metric_key])


def draw_fenton_who(ax, child, lo=None, hi=None):
    """在指定 ax 上画 Fenton(早产)续接 WHO(足月后) 连续体重曲线。
    lo/hi 缺省时固定从34w开始，右端到75w。"""
    lo = 34 if lo is None else lo
    hi = 75 if hi is None else hi
    xs = [lo + i * 0.25 for i in range(int((hi - lo) / 0.25) + 1)]
    ax.axvspan(lo, FENTON_MAX_W, color="#eef5ff", alpha=0.6, zorder=0)
    ax.axvspan(FENTON_MAX_W, hi, color="#fff6ec", alpha=0.6, zorder=0)
    for p in FENTON_LINES:
        pp = float(p.rstrip("%"))
        y = [combined_value("weight_kg", x, pp) * 1000 for x in xs]
        c, lw, ls = FENTON_STYLE[p]
        ax.plot(xs, y, color=c, lw=lw, ls=ls, zorder=3)
        ax.annotate(p, xy=(xs[-1], y[-1]), xytext=(4, 0), textcoords="offset points",
                    va="center", fontsize=9, color=c, fontweight="bold")
    # 叠加中国 WS/T423 标准 (矫正龄, 从 40w/矫正0月 起), 紫色虚线对比 (连续图纵轴=克)
    draw_cn_overlay(ax, "weight_kg", lo, hi, scale=1000)
    if child:
        pts = sorted((m["cga_weeks"], m["weight_kg"] * 1000) for m in child["measurements"]
                     if m.get("weight_kg") and m.get("cga_weeks"))
        if pts:
            ax.plot([a for a, _ in pts], [b for _, b in pts], "-o", color="black",
                    lw=1.6, ms=5, mfc="white", mec="black", mew=1.5, zorder=10,
                    label=child.get("name", "宝宝"))
            ax.legend(loc="upper left", fontsize=10)
    for w, txt, col in [(40, "足月40w(矫正0月)", "#555555"),
                        (FENTON_MAX_W, "Fenton→WHO衔接", "#b06000")]:
        ax.axvline(w, color=col, ls="--", lw=1.1, alpha=0.7)
        ax.text(w, ax.get_ylim()[1] * 0.99, " " + txt, fontsize=8, color=col, va="top")
    ax.set_title("Fenton(早产)续接WHO(足月后) 连续体重曲线  [蓝区=Fenton 34-50w, 橙区=WHO]",
                 fontsize=13, fontweight="bold", pad=10)
    ax.set_xlabel("矫正胎龄 PMA (周)   [40w=矫正0月, ~52.8w=矫正3月, ~57w=矫正4月]", fontsize=11)
    ax.set_ylabel("体重 (g)", fontsize=11)
    ax.set_xlim(lo, hi)
    style_grid(ax, 2, 1, 500, 100)


def plot_fenton_who(child, out_fname, lo=34, hi=60):
    fig, ax = plt.subplots(figsize=(13, 7.5))
    draw_fenton_who(ax, child, lo, hi)
    ax.text(0.005, -0.1, "≤50w: Fenton第三代2025(含40-50w WHO拼接); >50w: WHO2006(矫正龄); 50w重合故连续。",
            transform=ax.transAxes, fontsize=8, color="gray")
    fig.tight_layout()
    out = os.path.join(OUTPUT_DIR, out_fname)
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def draw_percentile_history(ax, child):
    """在指定 ax 上画百分位追赶历史(体重/身长/头围, Fenton→WHO参照)"""
    metr = [("weight_kg", "体重", "black", "-o"),
            ("length_cm", "身长", "#2ca02c", "-s"),
            ("hc_cm", "头围", "#8e44ad", "-^")]
    anymark = False
    ymax = 50.0   # 至少覆盖到 P50 参照线
    for mk, name, col, sty in metr:
        pts = []
        for m in child["measurements"]:
            if m.get(mk) and m.get("cga_weeks"):
                p = lms_pctl(*combined_lms(mk, m["cga_weeks"]), m[mk])
                pts.append((_parse(m["date"]).toordinal(), p, m["date"]))
        if not pts:
            continue
        pts.sort()
        xs = [a for a, _, _ in pts]
        ys = [b for _, b, _ in pts]
        ymax = max(ymax, max(ys))
        ax.plot(xs, ys, sty, color=col, lw=1.8, ms=5, mfc="white",
                mec=col, label=name, zorder=5)
        anymark = True
    if not anymark:
        return False
    # 参照百分位线
    for pv, txt in [(3, "P3"), (10, "P10"), (25, "P25"), (50, "P50")]:
        ax.axhline(pv, color="gray", ls=":", lw=0.8, alpha=0.6)
        ax.text(ax.get_xlim()[1], pv, " " + txt, fontsize=8, color="gray", va="center")
    # 标注体重轨迹的 头(出生)→谷底→尾(现在)
    wpts = sorted((_parse(m["date"]).toordinal(), lms_pctl(*combined_lms("weight_kg", m["cga_weeks"]), m["weight_kg"]), m["date"])
                  for m in child["measurements"] if m.get("weight_kg") and m.get("cga_weeks"))
    if wpts:
        nad = min(wpts, key=lambda t: t[1])
        ax.annotate("谷底 %.0f%%\n(%s)" % (nad[1], nad[2][5:]), xy=(nad[0], nad[1]),
                    xytext=(0, -34), textcoords="offset points", ha="center",
                    fontsize=8, color="#c0392b",
                    arrowprops=dict(arrowstyle="->", color="#c0392b"))
        head, tail = wpts[0], wpts[-1]          # 出生 / 现在
        ax.annotate("出生 %.0f%%\n(%s)" % (head[1], head[2][5:]), xy=(head[0], head[1]),
                    xytext=(6, 12), textcoords="offset points", ha="left",
                    fontsize=8, color="#1f4e8c",
                    arrowprops=dict(arrowstyle="->", color="#1f4e8c"))
        ax.annotate("现在 %.0f%%\n(%s)" % (tail[1], tail[2][5:]), xy=(tail[0], tail[1]),
                    xytext=(-6, 16), textcoords="offset points", ha="right",
                    fontsize=8, fontweight="bold", color="#1f4e8c",
                    arrowprops=dict(arrowstyle="->", color="#1f4e8c"))
    xs_all = sorted(_parse(m["date"]).toordinal() for m in child["measurements"] if m.get("cga_weeks"))
    ax.set_xticks(xs_all[::2])
    ax.set_xticklabels([date.fromordinal(o).strftime("%-m/%-d") for o in xs_all[::2]],
                       rotation=45, fontsize=8)
    # 自适应上限: 覆盖最高点 + 留头(给图例/标记), 最低到 55, 取整到 5
    ax.set_ylim(0, max(55, math.ceil((ymax + 10) / 5.0) * 5))
    ax.set_ylabel("百分位 (Fenton→WHO参照)", fontsize=12)
    ax.set_xlabel("日期", fontsize=12)
    ax.set_title("百分位追赶历史 — 体重/身长/头围 (出生→谷底→回升)",
                 fontsize=13, fontweight="bold", pad=10)
    ax.legend(loc="upper right", fontsize=9)
    ax.grid(True, axis="y", ls=":", lw=0.5, alpha=0.5)
    return True


def plot_percentile_history(child, out_fname):
    fig, ax = plt.subplots(figsize=(13, 7))
    if not draw_percentile_history(ax, child):
        plt.close(fig)
        return None
    fig.tight_layout()
    out = os.path.join(OUTPUT_DIR, out_fname)
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def rotate_pdf_page_to_portrait(pdf_path, page_idx, portrait=(595.44, 841.68)):
    """把指定页(横向绘制)的矢量内容旋转 90° 贴到纵向 A4 页。
    保持页面 MediaBox 纵向、内容矢量可选; 打印后转纸阅读。"""
    from pypdf import PdfReader, PdfWriter, Transformation, PageObject
    PW, PH = portrait
    reader = PdfReader(pdf_path)
    writer = PdfWriter()
    for i, pg in enumerate(reader.pages):
        if i == page_idx:
            new = PageObject.create_blank_page(width=PW, height=PH)
            # rotate +90(CCW): (x,y)->(-y,x); 横向[0,PH]x[0,PW] -> 平移 tx=PW 回到纵向页内
            # 用 merge_transformed_page 确保 CTM 在合并时真正生效(add_transformation+merge_page 不可靠)
            new.merge_transformed_page(
                pg, Transformation().rotate(90).translate(PW, 0), expand=False)
            writer.add_page(new)
        else:
            writer.add_page(pg)
    with open(pdf_path, "wb") as f:
        writer.write(f)


def main():
    font = setup_cjk_font()
    print("CJK font:", font)
    child = load_child()
    print("child data:", "loaded" if child else "none (仅画标准曲线)")

    if child:
        report_percentiles(child)

    # 唯一交付物: 矢量 A4 多页 PDF (文字可选/可搜索); 每个面板=一页 A4纵向
    # 注: Noto CJK 是 CFF/OTF, 与 PDF fonttype=42(TrueType) 不匹配会乱码;
    #     故 PDF 改用 DroidSansFallback.ttf(真TrueType+含中文), 能干净嵌入、可选、各阅读器正常。
    if child:
        from matplotlib.backends.backend_pdf import PdfPages
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        droid = "/usr/share/fonts/google-droid/DroidSansFallback.ttf"
        prev_family = plt.rcParams["font.family"]
        if os.path.exists(droid):
            fm.fontManager.addfont(droid)
            plt.rcParams["font.family"] = fm.FontProperties(fname=droid).get_name()
        plt.rcParams["pdf.fonttype"] = 42   # TrueType, 文字可选/可搜索
        A4, A4L = (8.27, 11.69), (11.69, 8.27)   # 纵向 / 横向(绘图比例)
        # feeding 页柱子随天数增多, 内容按横向画, 最后旋转贴到纵向A4页(转纸阅读)
        pages = [(build_cover, A4), (build_china_weight, A4),
                 (build_china_growth, A4),
                 (build_fenton_weight, A4), (build_fenton_growth, A4),
                 (build_feeding_panel, A4L), (build_recent_feeding_detail, A4L)]
        landscape_idxs = [i for i, (_, size) in enumerate(pages) if size == A4L]
        pdf = os.path.join(OUTPUT_DIR, "growth_report.pdf")
        with PdfPages(pdf) as pp:
            for build, size in pages:
                fig = plt.figure(figsize=size, layout="constrained")  # 自动避让重叠
                build(fig, child)
                pp.savefig(fig)
                plt.close(fig)
        plt.rcParams["font.family"] = prev_family   # 还原(PNG 仍用 Noto)
        for page_idx in landscape_idxs:
            rotate_pdf_page_to_portrait(pdf, page_idx)  # 全页纵向A4, 横向内容转90°
        print("已生成矢量 A4 PDF:", pdf,
              "(%d 页全纵向A4; 喂养内容横向(转纸看), 文字可选)" % len(pages))


def report_percentiles(child):
    """打印每条实测在 Fenton 第三代上的百分位 (官方 LMS 反算)"""
    print("\n=== Fenton 第三代(2025) 百分位评估 ===")
    for m in child["measurements"]:
        ga = m.get("cga_weeks")
        if ga is None:
            continue
        parts = ["%s (CGA %.2fw)" % (m["date"], ga)]
        for mk, (lms_key, scale, _, name, _grid) in FENTON_METRICS.items():
            if m.get(mk) is None:
                continue
            L, M, S = fenton_lms(mk, ga)   # 官方 peditools 表(按实际胎龄)
            pct = lms_pctl(L, M, S, m[mk])
            parts.append("%s=%.3g→第%.1f百分位" % (name, m[mk], pct))
        print("  " + "  ".join(parts))


if __name__ == "__main__":
    main()

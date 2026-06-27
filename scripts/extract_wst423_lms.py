#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 wst423.txt 的标准差(SD)表反解 WS/T 423-2022 男童 LMS 参数。
B 表给的是 -3SD..中位数..+3SD 的测量值(非 LMS)。生长标准本就是 LMS/GAMLSS 拟合,
故由 M=中位数 + 6 个 SD 点最小二乘反解 L,S, 可高保真复原原始 LMS。
产出 wst423_boys_lms.json: {"weight_kg":{月:[L,M,S]}, "length_cm":{...}}。
用 A 表(百分位)交叉验证: LMS 复原的 P3/P50/P97 应与 A 表发布值吻合。
"""
import re, json, math
from statistics import NormalDist

OS = __import__("os")
ROOT = OS.path.dirname(OS.path.dirname(OS.path.abspath(__file__)))
SOURCE_DIR = OS.path.join(ROOT, "data", "sources")
REFERENCE_DIR = OS.path.join(ROOT, "data", "reference")
ND = NormalDist()
TXT = open(OS.path.join(SOURCE_DIR, "wst423.txt"), encoding="utf-8").read().splitlines()

# 男童 SD 表区段标记 -> 指标键
SECTIONS = {"weight_kg": "表 B.1", "length_cm": "表 B.3"}
SD_Z = [-3, -2, -1, 0, 1, 2, 3]


def age_to_months(tok):
    """'0月'/'10 月'/'1岁'/'1岁1月'/'1 岁 10 月'/'2岁3月' -> 月数; 失败返回 None"""
    t = tok.replace(" ", "")
    m = re.fullmatch(r"(?:(\d+)岁)?(?:(\d+)月)?", t)
    if not m or (m.group(1) is None and m.group(2) is None):
        return None
    return (int(m.group(1) or 0)) * 12 + int(m.group(2) or 0)


def solve_lms(M, pts):
    """pts=[(z,value)] (z!=0). 反解 L,S 使 value≈M(1+L S z)^(1/L)。
    对每个 L: q=((v/M)^L-1)/L 应 = S*z, 线性解 S=Σzq/Σz²; 取残差最小的 L。"""
    best = None
    L = -3.0
    while L <= 3.0:
        zs, qs = [], []
        ok = True
        for z, v in pts:
            r = v / M
            if r <= 0:
                ok = False; break
            q = math.log(r) if abs(L) < 1e-9 else (r ** L - 1) / L
            zs.append(z); qs.append(q)
        if ok:
            S = sum(z * q for z, q in zip(zs, qs)) / sum(z * z for z in zs)
            err = sum((q - S * z) ** 2 for z, q in zip(zs, qs))
            if best is None or err < best[2]:
                best = (L, S, err)
        L += 0.002
    return best[0], best[1]


def parse_section(marker):
    """读取以 marker 开头的男童 SD 表(含'续'), 到下一个 '表 B.' 为止。返回 {月:[7个SD值]}"""
    rows = {}
    i = 0
    while i < len(TXT):
        if marker in TXT[i] and "表 B" in TXT[i]:
            j = i + 1
            while j < len(TXT):
                line = TXT[j]
                # 遇到下一个不同的 B 表标题则停 (但'续'继续)
                if "表 B" in line and marker not in line and "（续）" not in line and "(续)" not in line:
                    break
                nums = re.findall(r"\d+\.\d+", line)
                if len(nums) == 7:
                    tok = line[:line.find(nums[0])]
                    mo = age_to_months(tok.strip())
                    if mo is not None and mo not in rows:
                        rows[mo] = [float(x) for x in nums]
                j += 1
            i = j
        else:
            i += 1
    return rows


def main():
    A_check = {  # A表发布的 0月 P3/P50/P97 用于验证
        "weight_kg": (0, 2.8, 3.5, 4.2),
        "length_cm": (0, 47.6, 51.2, 54.8),
    }
    out = {}
    for key, marker in SECTIONS.items():
        sd = parse_section(marker)
        lms = {}
        for mo, vals in sd.items():
            M = vals[3]  # 中位数列
            pts = [(z, v) for z, v in zip(SD_Z, vals) if z != 0]
            L, S = solve_lms(M, pts)
            lms[mo] = [round(L, 5), round(M, 4), round(S, 6)]
        out[key] = lms
        # 交叉验证 0 月
        mo, p3, p50, p97 = A_check[key]
        L, M, S = lms[mo]
        def val(p):
            z = ND.inv_cdf(p / 100.0)
            return M * (1 + L * S * z) ** (1 / L) if abs(L) > 1e-9 else M * math.exp(S * z)
        print("%s: %d月 LMS=[%.3f,%.2f,%.4f]  复原P3/P50/P97=%.2f/%.2f/%.2f  A表=%.2f/%.2f/%.2f" %
              (key, mo, L, M, S, val(3), val(50), val(97), p3, p50, p97))
        print("   月龄范围 %d-%d, 共%d行" % (min(lms), max(lms), len(lms)))
    out_path = OS.path.join(REFERENCE_DIR, "wst423_boys_lms.json")
    json.dump(out, open(out_path, "w"), indent=1)
    print("已存", out_path)


if __name__ == "__main__":
    main()

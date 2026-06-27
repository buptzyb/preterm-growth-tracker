#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从官方 peditools fenton2025 计算器逐周反解 Fenton 第三代 LMS。
对每个胎龄(实际年龄, cga) 与每个指标(weight/length/head):
  1. 仅传 cga -> 读 50th 参照值 = M
  2. 传两个探针测量值 -> 读各自 z -> 反解 L, S
得到按实际年龄索引的官方 LMS, 存 JSON。peditools 已内置完成周/WHO 过渡,
故重建出的曲线与官方计算器一致, 无需再做 shift/splice。
"""
import re, json, math, os, time, urllib.parse, urllib.request

URL = "https://peditools.org/fenton2025/index.php"
# 指标: peditools 字段名 / 结果行标签 / 单位换算(存储单位)
METRICS = {
    "weight_g":  ("weight", r"Weight \(g\)"),
    "length_cm": ("length", r"Length \(cm\)"),
    "hc_cm":     ("head",   r"Head \(cm\)"),
}


def post(sex, cga, field=None, value=None):
    data = {"sex": str(sex), "cga": cga, "weight": "", "head": "", "length": ""}
    if field:
        data[field] = str(value)
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(URL, data=body,
                                 headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            if attempt == 3:
                raise
            time.sleep(1.5)


def parse_row(html, label):
    """返回该指标结果行的 (value, pct, z)。仅有 value 时 pct/z 为 None。"""
    t = re.sub(r"<[^>]+>", " ", html)
    t = re.sub(r"[ \t]+", " ", t)
    m = re.search(label + r"\s+([0-9,]+(?:\.[0-9]+)?)(?:\s+[^%\n]*?([0-9]+)%\s+(-?[0-9.]+))?", t)
    if not m:
        return None
    val = float(m.group(1).replace(",", ""))
    pct = int(m.group(2)) if m.group(2) else None
    z = float(m.group(3)) if m.group(3) else None
    return val, pct, z


def solve_LS(M, x1, z1, x2, z2):
    """由 (M, 两个 (x,z)) 反解 LMS 的 L,S。 z = ((x/M)^L - 1)/(L*S)。
    对每个 L, S_i = ((xi/M)^L - 1)/(L*zi); 真 L 使 S1==S2。一维求根。"""
    def S_of(L, x, z):
        if abs(L) < 1e-9:
            return math.log(x / M) / z
        return ((x / M) ** L - 1.0) / (L * z)

    def diff(L):
        return S_of(L, x1, z1) - S_of(L, x2, z2)

    lo, hi = -3.0, 3.0
    flo, fhi = diff(lo), diff(hi)
    # 扫描找变号区间
    if flo * fhi > 0:
        prevL, prevF = lo, flo
        found = False
        steps = 240
        for i in range(1, steps + 1):
            L = lo + (hi - lo) * i / steps
            f = diff(L)
            if prevF * f <= 0 and abs(L) > 1e-6:
                lo, hi = prevL, L
                found = True
                break
            prevL, prevF = L, f
        if not found:
            return None
    for _ in range(80):
        mid = (lo + hi) / 2
        if diff(lo) * diff(mid) <= 0:
            hi = mid
        else:
            lo = mid
    L = (lo + hi) / 2
    S = S_of(L, x1, z1)
    return L, S


def extract(sex=1, weeks=range(22, 51)):
    out = {k: {} for k in METRICS}
    for w in weeks:
        cga = "%d 0/7" % w
        for key, (field, label) in METRICS.items():
            # 1) M = 50th
            html = post(sex, cga)
            r = parse_row(html, label)
            if not r or r[0] <= 0:
                continue
            M = r[0]
            # 2) 两个探针 (远离中位, z 稳定)
            x1, x2 = round(M * 0.7, 2), round(M * 1.3, 2)
            h1 = post(sex, cga, field, x1); r1 = parse_row(h1, label)
            h2 = post(sex, cga, field, x2); r2 = parse_row(h2, label)
            if not r1 or not r2 or r1[2] is None or r2[2] is None:
                continue
            z1, z2 = r1[2], r2[2]
            ls = solve_LS(M, x1, z1, x2, z2)
            if ls is None:
                continue
            L, S = ls
            out[key][w] = [round(L, 5), round(M, 4), round(S, 6)]
            print("  %s w%d: M=%.1f L=%.4f S=%.5f (probe z=%.2f,%.2f)" %
                  (key, w, M, L, S, z1, z2), flush=True)
    return out


if __name__ == "__main__":
    print("提取官方 peditools fenton2025 LMS (男婴, 按实际年龄)...")
    data = extract(sex=1)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_path = os.path.join(root, "data", "reference", "fenton2025_boys_lms_peditools.json")
    json.dump(data, open(out_path, "w"), indent=1)
    for k, v in data.items():
        ks = sorted(v)
        print("%s: %d-%dw, %d点" % (k, ks[0], ks[-1], len(ks)))

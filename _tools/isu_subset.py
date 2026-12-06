#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ISU-ILCC 子集打包：下载 10.2 GB → 解压 → 按充电倍率筛选 → 打包上传

在 GitHub runner 上运行。参数由环境变量给：
  FILE_ID    figshare 文件 id（Cycling_json.zip）
  BAND_LO    充电倍率下界（默认 1.2）
  BAND_HI    充电倍率上界（默认 2.2）
  MAX_CELLS  最多选多少块（默认 24）
输出：
  out/subset.zip        选中电芯的 JSON（保持 Cycling_json/<组>/<电芯>.json 结构）
  out/manifest.csv      全部电芯的倍率/容量/圈数清单（便于以后按别的档挑）
  out/structure.txt     第一个 JSON 的结构诊断（键名）
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124 Safari/537.36")
FILE_ID = os.environ.get("FILE_ID", "43777470")
LO = float(os.environ.get("BAND_LO", "1.2"))
HI = float(os.environ.get("BAND_HI", "2.2"))
MAXC = int(os.environ.get("MAX_CELLS", "24"))

os.makedirs("out", exist_ok=True)

# ---------- 1. 下载 ----------
z = "Cycling_json.zip"
if not os.path.exists(z) or os.path.getsize(z) < 9e9:
    url = "https://iastate.figshare.com/ndownloader/files/%s" % FILE_ID
    print("下载", url, flush=True)
    r = subprocess.run(["curl", "-sS", "-L", "-k", "-A", UA,
                        "--retry", "3", "--retry-all-errors",
                        "--max-time", "7200", "-o", z, url])
    print("curl rc =", r.returncode, "size =", os.path.getsize(z) if os.path.exists(z) else 0, flush=True)
print("zip 大小 %.2f GB" % (os.path.getsize(z) / 1e9), flush=True)

# ---------- 2. 解压（只解 Cycling_json/*.json）----------
if not os.path.isdir("Cycling_json"):
    with zipfile.ZipFile(z) as zf:
        names = [n for n in zf.namelist() if n.lower().endswith(".json")]
        print("zip 内 JSON %d 个，例如 %s" % (len(names), names[:3]), flush=True)
        zf.extractall(".")
print("解压后目录：", [d for d in os.listdir(".") if os.path.isdir(d)][:6], flush=True)

cells = sorted(glob.glob("**/*.json", recursive=True))
print("找到 JSON %d 个" % len(cells), flush=True)


def 读(path):
    with open(path, "r") as f:
        s = f.read()
    try:
        d = json.loads(s)
        if isinstance(d, str):
            d = json.loads(d)
        return d
    except Exception as e:
        print("解析失败", path, e, flush=True)
        return None


# ---------- 3. 结构诊断（第一个）----------
if cells:
    d0 = 读(cells[0])
    if d0:
        with open("out/structure.txt", "w") as f:
            f.write("file=%s\n" % cells[0])
            f.write("top_keys=%s\n" % list(d0.keys()))
            ts = d0.get("time_series_charge") or {}
            f.write("time_series_charge_keys=%s\n" % list(ts.keys()))
            for k, v in ts.items():
                f.write("  %s: type=%s len=%s\n" % (
                    k, type(v).__name__,
                    (len(v) if hasattr(v, "__len__") else "-")))
            qv = d0.get("QV_charge")
            f.write("QV_charge type=%s\n" % type(qv).__name__)
            if isinstance(qv, dict):
                f.write("QV_charge_keys=%s\n" % list(qv.keys()))
                for k, v in qv.items():
                    f.write("  %s: type=%s len=%s\n" % (
                        k, type(v).__name__,
                        (len(v) if hasattr(v, "__len__") else "-")))
            else:
                f.write("QV_charge_head=%s\n" % str(qv)[:400])
        print(open("out/structure.txt").read(), flush=True)


def 中位(x):
    x = sorted(x)
    n = len(x)
    return 0.0 if n == 0 else (x[n // 2] if n % 2 else 0.5 * (x[n // 2 - 1] + x[n // 2]))


def 取数组(d, keys):
    for k in keys:
        v = d.get(k)
        if isinstance(v, list) and v:
            return v
    return None


# ---------- 4. 逐电芯算倍率 ----------
清单 = []
for p in cells:
    d = 读(p)
    if not d:
        continue
    组 = os.path.basename(os.path.dirname(p))
    名 = os.path.splitext(os.path.basename(p))[0]
    ts = d.get("time_series_charge") or {}
    圈数 = 0
    for k in ("start", "I", "Current", "current", "i"):
        v = ts.get(k)
        if isinstance(v, list):
            圈数 = max(圈数, len(v))
    # 电流：取中段若干圈的中位数
    电流 = 取数组(ts, ["I", "Current", "current", "i", "current_mA", "I_mA"])
    if 电流 is None:
        # 退化：从 start/stop 的时间差与容量推（先跳过，记为 nan）
        电流中位 = float("nan")
    else:
        vals = []
        for seg in 电流[:min(len(电流), 40)]:
            if isinstance(seg, list):
                vals += [abs(float(x)) for x in seg[:50] if x is not None]
            else:
                try:
                    vals.append(abs(float(seg)))
                except Exception:
                    pass
        电流中位 = 中位(vals) / (1e3 if 中位(vals) > 10 else 1.0) if vals else float("nan")
    倍率 = 电流中位 / 0.25 if 电流中位 == 电流中位 else float("nan")
    清单.append(dict(组=组, 电芯=名, 圈数=圈数, 电流A=round(电流中位, 4) if 电流中位 == 电流中位 else None,
                    倍率C=round(倍率, 3) if 倍率 == 倍率 else None, 文件=p))

import csv  # noqa: E402
with open("out/manifest.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=["组", "电芯", "圈数", "电流A", "倍率C", "文件"])
    w.writeheader()
    for r in 清单:
        w.writerow({k: r[k] for k in w.fieldnames})
print("清单 %d 行" % len(清单), flush=True)
if 清单:
    cs = [r["倍率C"] for r in 清单 if r["倍率C"]]
    if cs:
        print("倍率分布：min %.2f 中位 %.2f max %.2f" % (min(cs), 中位(cs), max(cs)), flush=True)

# ---------- 5. 筛选并打包 ----------
选 = [r for r in 清单 if r["倍率C"] is not None and LO <= r["倍率C"] <= HI]
选.sort(key=lambda r: abs(r["倍率C"] - 0.5 * (LO + HI)))
选 = 选[:MAXC]
print("选中 %d 块（%.1f–%.1fC）：%s" % (len(选), LO, HI, [(r["电芯"], r["倍率C"]) for r in 选][:12]), flush=True)

with zipfile.ZipFile("out/subset.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=1) as zf:
    for r in 选:
        zf.write(r["文件"], arcname=r["文件"])
print("subset.zip %.1f MB" % (os.path.getsize("out/subset.zip") / 1e6), flush=True)

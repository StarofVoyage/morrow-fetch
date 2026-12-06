#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ISU-ILCC 子集打包 v2：倍率从 QV_charge['I'] 取

v1 的错：电流不在 time_series_charge（那里只有 start/stop），而在 QV_charge['I']。
"""
import csv
import glob
import json
import os
import statistics
import subprocess
import zipfile

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124 Safari/537.36")
FILE_ID = os.environ.get("FILE_ID", "43777470")
LO = float(os.environ.get("BAND_LO", "1.2"))
HI = float(os.environ.get("BAND_HI", "2.2"))
MAXC = int(os.environ.get("MAX_CELLS", "24"))
RATED_AH = 0.25

os.makedirs("out", exist_ok=True)
z = "Cycling_json.zip"

if not os.path.exists(z) or os.path.getsize(z) < 9e9:
    url = "https://iastate.figshare.com/ndownloader/files/%s" % FILE_ID
    print("下载", url, flush=True)
    r = subprocess.run(["curl", "-sS", "-L", "-k", "-A", UA,
                        "--retry", "3", "--retry-all-errors",
                        "--max-time", "7200", "-o", z, url])
    print("curl rc =", r.returncode, flush=True)
print("zip %.2f GB" % (os.path.getsize(z) / 1e9), flush=True)

if not os.path.isdir("Cycling_json"):
    with zipfile.ZipFile(z) as zf:
        names = [n for n in zf.namelist() if n.lower().endswith(".json")]
        print("JSON %d 个" % len(names), flush=True)
        zf.extractall(".")
cells = sorted(glob.glob("Cycling_json/**/*.json", recursive=True))
print("找到 %d 个" % len(cells), flush=True)


def med(x):
    return statistics.median(x) if x else float("nan")


def 电流_倍率(d):
    qv = d.get("QV_charge") or {}
    I = qv.get("I") or []
    值 = []
    for seg in I[:20]:                      # 前 20 圈
        if isinstance(seg, (list, tuple)):
            值 += [abs(float(x)) for x in seg[:200] if x is not None]
        else:
            try:
                值.append(abs(float(seg)))
            except Exception:
                pass
    if not 值:
        return float("nan"), float("nan")
    m = med(值)
    # 判单位：典型 0.25 Ah 电芯，0.5C 是 0.125 A；若数值 > 10 则按 mA
    单位 = 1e-3 if m > 10 else 1.0
    安培 = m * 单位
    return 安培, 安培 / RATED_AH


清单 = []
结构 = None
for p in cells:
    try:
        s = open(p, "r").read()
        d = json.loads(s)
        if isinstance(d, str):
            d = json.loads(d)
    except Exception as e:
        print("解析失败", p, e, flush=True)
        continue
    if 结构 is None:
        qv = d.get("QV_charge") or {}
        q0 = (qv.get("Q") or [None])[0]
        结构 = ("file=%s\ntop_keys=%s\nQV_charge_keys=%s\n"
                "每圈 Q 的类型=%s 长度=%s\n" %
                (p, list(d.keys()), list(qv.keys()), type(q0).__name__,
                 (len(q0) if hasattr(q0, "__len__") else "-")))
        open("out/structure.txt", "w").write(结构)
        print(结构, flush=True)
    电流, 倍率 = 电流_倍率(d)
    圈数 = len(d.get("QV_charge", {}).get("Q") or [])
    清单.append(dict(组=os.path.basename(os.path.dirname(p)),
                    电芯=os.path.splitext(os.path.basename(p))[0],
                    圈数=圈数,
                    电流A=round(电流, 4) if 电流 == 电流 else None,
                    倍率C=round(倍率, 3) if 倍率 == 倍率 else None,
                    文件=p))

with open("out/manifest.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=["组", "电芯", "圈数", "电流A", "倍率C", "文件"])
    w.writeheader()
    for r in 清单:
        w.writerow({k: r[k] for k in w.fieldnames})

cs = [r["倍率C"] for r in 清单 if r["倍率C"]]
if cs:
    cs.sort()
    print("倍率：min %.2f ｜ p25 %.2f ｜ 中位 %.2f ｜ p75 %.2f ｜ max %.2f"
          % (cs[0], cs[len(cs) // 4], med(cs), cs[3 * len(cs) // 4], cs[-1]), flush=True)

选 = [r for r in 清单 if r["倍率C"] and LO <= r["倍率C"] <= HI]
规则 = "%.1f–%.1fC" % (LO, HI)
if len(选) < 8:
    选 = [r for r in 清单 if r["倍率C"] and 1.0 <= r["倍率C"] <= 2.5]
    规则 = "兜底 1.0–2.5C"
if len(选) < 8:
    选 = [r for r in 清单 if r["倍率C"]]
    选.sort(key=lambda r: abs(r["倍率C"] - 1.7))
    规则 = "兜底 最接近 1.7C"
选 = 选[:MAXC]
print("选中 %d 块（%s）：%s" % (len(选), 规则,
      [(r["电芯"], r["倍率C"]) for r in 选][:12]), flush=True)

with zipfile.ZipFile("out/subset.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=1) as zf:
    for r in 选:
        zf.write(r["文件"], arcname=r["文件"])
print("subset.zip %.1f MB" % (os.path.getsize("out/subset.zip") / 1e6), flush=True)
open("out/selection.txt", "w").write("规则=%s\n选中=%s\n" %
                                    (规则, [(r["电芯"], r["倍率C"]) for r in 选]))

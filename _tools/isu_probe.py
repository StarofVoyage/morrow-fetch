#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ISU-ILCC 探测：figshare 可达性、文件清单、Range 支持、磁盘"""
import json
import os
import subprocess
import sys

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124 Safari/537.36")


def sh(cmd, timeout=300):
    try:
        p = subprocess.run(cmd, shell=True, capture_output=True, text=True,
                           timeout=timeout)
        return (p.stdout or "") + (p.stderr or "")
    except Exception as e:
        return "ERR %s" % e


print("=== 磁盘 ===")
print(sh("df -h / /mnt 2>/dev/null || df -h"))

print("=== 文章 API ===")
out = sh('curl -sS -A "%s" --max-time 120 '
         '"https://api.figshare.com/v2/articles/22582234" -o art.json '
         '-w "api_http=%%{http_code}\\n"' % UA)
print(out)
files = []
try:
    j = json.load(open("art.json"))
    print("title:", j.get("title"))
    for f in j.get("files", []):
        files.append(f)
        print("FILE %-26s %12.1f MB  id=%s" % (f["name"], f["size"] / 1e6, f["id"]))
except Exception as e:
    print("JSON 解析失败:", e)

cid = None
for f in files:
    if f["name"].startswith("Cycling"):
        cid = f["id"]
        break
print("Cycling file id =", cid)

if cid:
    print("=== Range 支持测试（请求前 1024 字节）===")
    url = "https://iastate.figshare.com/ndownloader/files/%s" % cid
    print(sh('curl -sS -A "%s" --max-time 180 -r 0-1023 -o probe.bin '
             '-w "range_http=%%{http_code} size=%%{size_download}\\n" "%s"' % (UA, url)))
    print(sh("ls -l probe.bin 2>/dev/null"))
    print(sh("file probe.bin 2>/dev/null"))

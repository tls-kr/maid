#!/usr/bin/env python3
"""Rewrite entry modals: point downloaded remote audio at /audio/remote/.

Uses data/remote_audio_map.json (url -> local filename) produced by
fetch_remote_audio.py. Idempotent; rewrites data/entries/*.html.gz in place.
"""
import gzip
import json
import os
import re
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
ENT = os.path.join(DATA, "entries")
amap = json.load(open(os.path.join(DATA, "remote_audio_map.json"), encoding="utf-8"))
URL_RE = re.compile(r'(?:src|href)="(https?://tekstlab\.uio\.no[^"]+)"')

changed = 0
localized = 0
remaining = set()
files = 0
for shard in sorted(os.listdir(ENT)):
    d = os.path.join(ENT, shard)
    if not os.path.isdir(d):
        continue
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".html.gz"):
            continue
        path = os.path.join(d, fn)
        with gzip.open(path, "rt", encoding="utf-8") as f:
            html = f.read()
        files += 1
        urls = set(URL_RE.findall(html))
        if not urls:
            continue
        new = html
        touched = False
        for u in urls:
            local = amap.get(u)
            if local:
                new = new.replace(u, "/audio/remote/" + urllib.parse.quote(local))
                localized += 1
                touched = True
            else:
                remaining.add(u)
        if touched:
            tmp = path + ".tmp"
            with gzip.open(tmp, "wt", encoding="utf-8") as f:
                f.write(new)
            os.replace(tmp, path)
            changed += 1
    if files % 5000 < 200:
        print(f"scanned {files} files, changed {changed}", flush=True)
print(f"DONE. files={files} changed={changed} url-occurrences localized={localized}")
print(f"unique URLs still remote: {len(remaining)}")
json.dump(sorted(remaining),
          open(os.path.join(DATA, "remote_audio_remaining.json"), "w",
               encoding="utf-8"), ensure_ascii=False, indent=1)

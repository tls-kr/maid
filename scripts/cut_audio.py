#!/usr/bin/env python3
"""Cut autosplit segments out of the uncut/ recordings with ffmpeg."""
import gzip
import json
import os
import re
import subprocess
import sys
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOBS = os.path.join(ROOT, "data", "cut_jobs.json")
OUT = os.path.join(ROOT, "audio", "cut")
os.makedirs(OUT, exist_ok=True)
NAME_RE = re.compile(r"^(.*)-(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)-([^-]+)\.mp3$")

def rebuild_jobs():
    """Derive cut jobs from the rewritten entry HTML (ground truth)."""
    uncut = {n[:-4].lower(): n for n in os.listdir(os.path.join(ROOT, "uncut"))
             if n.lower().endswith(".mp3")}
    jobs = {}
    ent = os.path.join(ROOT, "data", "entries")
    urlre = re.compile(r'/audio/cut/([^"]+)')
    for shard in sorted(os.listdir(ent)):
        d = os.path.join(ent, shard)
        if not os.path.isdir(d):
            continue
        for fn in os.listdir(d):
            if not fn.endswith(".html.gz"):
                continue
            with gzip.open(os.path.join(d, fn), "rt", encoding="utf-8") as f:
                html = f.read()
            for u in urlre.findall(html):
                name = urllib.parse.unquote(u)
                m = NAME_RE.match(name)
                if not m:
                    continue
                base, t0, t1, word = m.groups()
                local = uncut.get(base.lower())
                if local:
                    jobs[name] = {"uncut": local, "start": float(t0),
                                  "end": float(t1)}
    with open(JOBS, "w", encoding="utf-8") as f:
        json.dump(jobs, f, ensure_ascii=False)
    print(f"rebuilt {len(jobs)} cut jobs from entry HTML")
    return jobs

if "--rebuild" in sys.argv:
    jobs = rebuild_jobs()
else:
    jobs = json.load(open(JOBS, encoding="utf-8"))

def run(item):
    name, j = item
    out = os.path.join(OUT, name)
    if os.path.exists(out) and os.path.getsize(out) > 500:
        return None
    src = os.path.join(ROOT, "uncut", j["uncut"])
    dur = j["end"] - j["start"]
    if dur <= 0:
        return (name, "bad duration")
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error",
           "-ss", f"{j['start']:.3f}", "-i", src, "-t", f"{dur:.3f}",
           "-c:a", "copy", "-y", out + ".tmp.mp3"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        return (name, p.stderr[-300:])
    os.replace(out + ".tmp.mp3", out)
    return None

def main():
    fails = []
    with ThreadPoolExecutor(max_workers=16) as ex:
        futs = [ex.submit(run, it) for it in jobs.items()]
        for i, fut in enumerate(as_completed(futs), 1):
            r = fut.result()
            if r:
                fails.append(r)
            if i % 500 == 0:
                print(f"cut {i}/{len(jobs)} fails={len(fails)}", flush=True)
    json.dump(fails, open(os.path.join(ROOT, "data", "cut_failed.json"), "w"),
              ensure_ascii=False)
    print(f"DONE cut={len(jobs)} fails={len(fails)}", flush=True)

if __name__ == "__main__":
    main()

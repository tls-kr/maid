#!/usr/bin/env python3
"""Crawl the MAID / Paremiology database from https://maid.dict.ws.

Phase 1: full entry list via the DataTables server-side endpoint (/ajax).
Phase 2: every entry modal (/entry/?id=N), stored gzipped. Audio URLs that
         reference autosplit segments of recordings present in uncut/ are
         rewritten to local /audio/cut/... paths; cut jobs are recorded.
Resumable: already-downloaded entries are skipped.
"""
import gzip
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock

BASE = "https://maid.dict.ws"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
UNCUT = os.path.join(ROOT, "uncut")
ENTRIES_DIR = os.path.join(DATA, "entries")
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) maid-local-rebuild/1.0"}

os.makedirs(ENTRIES_DIR, exist_ok=True)

def get(url, tries=5):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"GET failed {url}: {last}")

ROW_RE = re.compile(r'data-word="(.*?)"\s+data-id="(\d+)"', re.S)
PY_RE = re.compile(r"<br />\s*(.*?)\s*</div>", re.S)
ENG_RE = re.compile(r'<div style="text-align: left">(.*)</div>', re.S)

def parse_row(row):
    m = ROW_RE.search(row[0])
    word, eid = m.group(1), int(m.group(2))
    pinyin = PY_RE.search(row[0]).group(1)
    english = ENG_RE.search(row[1]).group(1) if row[1] else ""
    flags = [c == "\u2705" for c in row[2:8]]
    return {"id": eid, "headword": word, "pinyin": pinyin,
            "english": english, "flags": flags}

def fetch_list():
    out = os.path.join(DATA, "entries.jsonl")
    entries, start, total = [], 0, None
    while True:
        url = (f"{BASE}/ajax?draw=1&start={start}&length=500"
               "&search%5Bvalue%5D=&search%5Bregex%5D=false")
        d = json.loads(get(url))
        total = d["recordsTotal"]
        for row in d["data"]:
            entries.append(parse_row(row))
        start += 500
        print(f"list: {len(entries)}/{total}", flush=True)
        if start >= total or not d["data"]:
            break
    with open(out, "w", encoding="utf-8") as f:
        for e in entries:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    return entries

# ---- audio rewriting ----------------------------------------------------
uncut_map = {}
for name in os.listdir(UNCUT):
    if name.lower().endswith(".mp3"):
        uncut_map[name[:-4].lower()] = name

AUDIO_URL_RE = re.compile(r'(?:src|href)="(https?://tekstlab\.uio\.no[^"]+)"')
AUTOSPLIT_RE = re.compile(r"/autosplit/(.*)-(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)-([^/]+)\.mp3$")
cut_jobs = {}
cut_lock = Lock()
jobs_path = os.path.join(DATA, "cut_jobs.json")
if os.path.exists(jobs_path):
    cut_jobs = json.load(open(jobs_path, encoding="utf-8"))

def rewrite_audio(html):
    urls = set(AUDIO_URL_RE.findall(html))
    for url in urls:
        if "/autosplit/" not in url:
            continue
        fn = urllib.parse.unquote(url.rsplit("/", 1)[1])
        m = AUTOSPLIT_RE.search("/autosplit/" + fn)
        if not m:
            continue
        base, t0, t1, word = m.groups()
        local = uncut_map.get(base.lower())
        if not local:
            continue
        with cut_lock:
            cut_jobs[fn] = {"uncut": local, "start": float(t0), "end": float(t1)}
        html = html.replace(url, "/audio/cut/" + urllib.parse.quote(fn))
    return html

def save_jobs():
    with cut_lock:
        merged = {}
        if os.path.exists(jobs_path):
            try:
                merged = json.load(open(jobs_path, encoding="utf-8"))
            except Exception:
                pass
        merged.update(cut_jobs)
        with open(jobs_path, "w", encoding="utf-8") as f:
            json.dump(merged, f, ensure_ascii=False)

def entry_path(eid):
    return os.path.join(ENTRIES_DIR, f"{eid // 1000:03d}", f"{eid}.html.gz")

def fetch_entry(e):
    path = entry_path(e["id"])
    if os.path.exists(path) and os.path.getsize(path) > 200:
        return ("skip", e["id"])
    time.sleep(0.02)
    html = get(f"{BASE}/entry/?id={e['id']}")
    if "pills-tabContent" not in html:
        return ("bad", e["id"])
    html = rewrite_audio(html)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        f.write(html)
    os.replace(tmp, path)
    return ("ok", e["id"])

def main():
    entries = fetch_list()
    print(f"entries: {len(entries)}; uncut files: {len(uncut_map)}", flush=True)
    done = 0
    failed = []
    lock = Lock()
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(fetch_entry, e): e for e in entries}
        for fut in as_completed(futs):
            e = futs[fut]
            try:
                status, eid = fut.result()
                if status == "bad":
                    failed.append(eid)
            except Exception as exc:
                failed.append(e["id"])
                print(f"FAIL {e['id']}: {exc}", flush=True)
            with lock:
                done += 1
                if done % 500 == 0:
                    print(f"entries: {done}/{len(entries)} failed={len(failed)}", flush=True)
                    save_jobs()
    # retry failures once, sequentially
    still = []
    for eid in failed:
        try:
            status, _ = fetch_entry({"id": eid})
            if status == "bad":
                still.append(eid)
        except Exception:
            still.append(eid)
    save_jobs()
    json.dump(still, open(os.path.join(DATA, "failed.json"), "w"))
    print(f"DONE. failed={len(still)} cut_jobs={len(cut_jobs)}", flush=True)

if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""List all non-local (remote) audio resources referenced by entry modals.

Scans data/entries/*.html.gz, extracts <audio> URLs, keeps everything that
is not served locally (/audio/cut/...), and writes:
  data/remote_audio.tsv        one row per (entry, tab, URL)
  data/remote_audio_urls.txt   deduplicated URL list
  data/remote_audio.json       structured list with entry metadata
"""
import gzip
import json
import os
import re
import urllib.parse
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
ENT = os.path.join(DATA, "entries")

meta = {}
with open(os.path.join(DATA, "entries.jsonl"), encoding="utf-8") as f:
    for line in f:
        e = json.loads(line)
        meta[e["id"]] = e

URL_RE = re.compile(r'<audio src="([^"]+)"')
PANE_RE = re.compile(r'<div class="tab-pane[^"]*" id="pills-([^"]+)"')

rows = []
urls = Counter()
hosts = Counter()
kinds = Counter()
entries_with_remote = set()

for shard in sorted(os.listdir(ENT)):
    d = os.path.join(ENT, shard)
    if not os.path.isdir(d):
        continue
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".html.gz"):
            continue
        eid = int(fn[:-8])
        with gzip.open(os.path.join(d, fn), "rt", encoding="utf-8") as f:
            html = f.read()
        # map each audio URL to the tab (word or character) it appears in
        panes = [(m.start(), m.group(1)) for m in PANE_RE.finditer(html)]
        for m in URL_RE.finditer(html):
            url = m.group(1)
            if url.startswith(("/audio/cut/", "/audio/remote/", "/uncut/")):
                continue
            tab = "home"
            for pos, name in panes:
                if pos < m.start():
                    tab = name
                else:
                    break
            e = meta.get(eid, {})
            rows.append({
                "entry_id": eid,
                "headword": e.get("headword", ""),
                "tab": "word" if tab == "home" else tab,
                "url": url,
            })
            urls[url] += 1
            hosts[urllib.parse.urlparse(url).netloc] += 1
            if "/autosplit/" in url:
                kinds["autosplit (recording not in uncut/)"] += 1
            else:
                kinds["other collection"] += 1
            entries_with_remote.add(eid)

rows.sort(key=lambda r: (r["entry_id"], r["tab"]))
with open(os.path.join(DATA, "remote_audio.tsv"), "w", encoding="utf-8") as f:
    f.write("entry_id\theadword\ttab\turl\n")
    for r in rows:
        f.write(f"{r['entry_id']}\t{r['headword']}\t{r['tab']}\t{r['url']}\n")
with open(os.path.join(DATA, "remote_audio_urls.txt"), "w", encoding="utf-8") as f:
    for u in sorted(urls):
        f.write(u + "\n")
json.dump(rows, open(os.path.join(DATA, "remote_audio.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)

print(f"remote audio references : {len(rows)}")
print(f"unique remote URLs      : {len(urls)}")
print(f"entries affected        : {len(entries_with_remote)} / {len(meta)}")
print("hosts:")
for h, c in hosts.most_common():
    print(f"  {h}: {c}")
print("kinds:")
for k, c in kinds.most_common():
    print(f"  {k}: {c}")
print("top-level path prefixes:")
pref = Counter()
for u in urls:
    p = urllib.parse.urlparse(u).path
    pref["/".join(p.split("/")[:6])] += 1
for p, c in pref.most_common(10):
    print(f"  {p}: {c}")

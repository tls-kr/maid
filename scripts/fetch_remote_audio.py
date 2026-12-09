#!/usr/bin/env python3
"""Download all remote audio files referenced by the entry modals.

Reads data/remote_audio_urls.txt, downloads each unique URL into
audio/remote/, and writes data/remote_audio_map.json (url -> local name).
Resumable: existing files are skipped. Failures: data/remote_audio_failed.json
"""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "audio", "remote")
os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) maid-local-rebuild/1.0"}

urls = [u.strip() for u in open(os.path.join(DATA, "remote_audio_urls.txt"),
                                encoding="utf-8") if u.strip()]

# url -> local filename (decoded, sanitized, collision-safe)
names = {}
used = {}
for u in urls:
    fn = urllib.parse.unquote(u.rsplit("/", 1)[1])
    fn = fn.replace("/", "_").replace("\\", "_").replace("..", "_")
    fn = re.sub(r"[\x00-\x1f]", "_", fn).strip() or "audio.mp3"
    base = fn
    i = 2
    while fn in used and used[fn] != u:
        stem, ext = os.path.splitext(base)
        fn = f"{stem}~{i}{ext}"
        i += 1
    used[fn] = u
    names[u] = fn

map_path = os.path.join(DATA, "remote_audio_map.json")
done_map = {}
if os.path.exists(map_path):
    done_map = json.load(open(map_path, encoding="utf-8"))
lock = Lock()
failed = []

def fetch(u):
    fn = names[u]
    path = os.path.join(OUT, fn)
    if os.path.exists(path) and os.path.getsize(path) > 200:
        return ("skip", u, fn)
    # IRI -> URI: percent-encode any raw non-ASCII characters
    req_url = "".join(c if ord(c) < 128 else urllib.parse.quote(c) for c in u)
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(req_url, headers=UA)
            with urllib.request.urlopen(req, timeout=90) as r:
                data = r.read()
            if len(data) < 200:
                raise RuntimeError(f"tiny response {len(data)}B")
            tmp = path + ".tmp"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, path)
            return ("ok", u, fn)
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 404 and "?" in req_url:
                try:
                    req = urllib.request.Request(req_url.replace("?", "%3F"), headers=UA)
                    with urllib.request.urlopen(req, timeout=90) as r:
                        data = r.read()
                    if len(data) >= 200:
                        tmp = path + ".tmp"
                        with open(tmp, "wb") as f:
                            f.write(data)
                        os.replace(tmp, path)
                        return ("ok", u, fn)
                except Exception as e2:
                    last = e2
            time.sleep(2 * (attempt + 1))
        except Exception as e:
            last = e
            time.sleep(2 * (attempt + 1))
    return ("fail", u, str(last))

def main():
    n = 0
    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = {ex.submit(fetch, u): u for u in urls}
        for fut in as_completed(futs):
            status, u, info = fut.result()
            with lock:
                n += 1
                if status in ("ok", "skip"):
                    done_map[u] = info
                else:
                    failed.append({"url": u, "error": info})
                if n % 500 == 0:
                    print(f"{n}/{len(urls)} failed={len(failed)}", flush=True)
                    json.dump(done_map, open(map_path, "w", encoding="utf-8"),
                              ensure_ascii=False)
    json.dump(done_map, open(map_path, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(failed, open(os.path.join(DATA, "remote_audio_failed.json"), "w",
                           encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"DONE. downloaded={len(done_map)} failed={len(failed)}", flush=True)

if __name__ == "__main__":
    main()

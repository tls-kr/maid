#!/usr/bin/env python3
"""Local re-creation of https://maid.dict.ws (MAID / Paremiology).

Serves the original front-end (index.html), the DataTables server-side
endpoint (/ajax), entry modals (/entry/?id=N) and local audio cut from the
recordings in uncut/. Pure Python standard library; no dependencies.

Usage: python3 serve.py [--host 127.0.0.1] [--port 8000]
"""
import argparse
import gzip
import html
import json
import os
import re
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")

TONES = {
    "ā": ("a", "1"), "á": ("a", "2"), "ǎ": ("a", "3"), "à": ("a", "4"),
    "ē": ("e", "1"), "é": ("e", "2"), "ě": ("e", "3"), "è": ("e", "4"),
    "ī": ("i", "1"), "í": ("i", "2"), "ǐ": ("i", "3"), "ì": ("i", "4"),
    "ō": ("o", "1"), "ó": ("o", "2"), "ǒ": ("o", "3"), "ò": ("o", "4"),
    "ū": ("u", "1"), "ú": ("u", "2"), "ǔ": ("u", "3"), "ù": ("u", "4"),
    "ǖ": ("v", "1"), "ǘ": ("v", "2"), "ǚ": ("v", "3"), "ǜ": ("v", "4"),
}

def pinyin_numbered(py):
    """Convert tone-marked pinyin to numbered pinyin (xiān fā -> xian1 fa1)."""
    out, syll, tone = [], "", ""
    def flush():
        nonlocal syll, tone
        if syll:
            out.append(syll + tone)
            syll, tone = "", ""
    for ch in py:
        if ch in TONES:
            base, t = TONES[ch]
            syll += base
            tone = t
        elif ch == ":" and syll in ("nu", "lu", "nv", "lv"):
            # legacy "u:" notation for ü (nu:3, lu:e4); a colon after any
            # other syllable is a variant separator and follows the number
            syll = syll.replace("v", "u") + ":"
            if tone:
                out.append(syll + tone)
                syll, tone = "", ""
        elif ch.isalpha():
            syll += ch.lower()
        else:
            flush()
            out.append(ch)
    flush()
    return "".join(out)

def load_entries():
    es = []
    with open(os.path.join(DATA, "entries.jsonl"), encoding="utf-8") as f:
        for line in f:
            e = json.loads(line)
            e["hw_l"] = e["headword"].lower()
            e["eng_l"] = html.unescape(re.sub(r"<[^>]+>", "", e["english"])).lower()
            pn = pinyin_numbered(e["pinyin"])
            e["py_num"] = pn
            e["py_cat"] = pn.replace(" ", "")
            es.append(e)
    return es

ENTRIES = load_entries()
TOTAL = len(ENTRIES)

CELL0 = ('<div style="text-align: left">\n'
         '    <a href="#modalScrollable" class="open-modal" data-toggle="modal" data-word="{w}"\n'
         '    data-id="{i}" data-target="#modalScrollable">{w}</a>\n'
         '    <br />\n'
         '    {p}\n'
         '</div>')

def ajax_response(q):
    draw = int(q.get("draw", ["1"])[0])
    start = max(0, int(q.get("start", ["0"])[0]))
    length = max(1, min(int(q.get("length", ["10"])[0]), 2000))
    sv = q.get("search[value]", [""])[0].strip().lower()
    ticks = {i - 2 for i in range(2, 8)
             if q.get(f"columns[{i}][search][value]", [""])[0] == "tick"}
    rows = []
    for e in ENTRIES:
        if sv and not (sv in e["hw_l"] or sv in e["eng_l"]
                       or e["py_num"].startswith(sv) or e["py_cat"].startswith(sv)):
            continue
        if ticks and not all(e["flags"][t] for t in ticks):
            continue
        rows.append(e)
    data = []
    for e in rows[start:start + length]:
        w = html.escape(e["headword"], quote=True)
        p = html.escape(e["pinyin"], quote=True)
        c0 = CELL0.format(w=w, i=e["id"], p=p)
        c1 = (f'<div style="text-align: left">{e["english"]}</div>'
              if e["english"] else "")
        data.append([c0, c1] + ["\u2705" if f else "" for f in e["flags"]])
    return {"draw": draw, "recordsTotal": TOTAL,
            "recordsFiltered": len(rows), "data": data}

class Handler(BaseHTTPRequestHandler):
    server_version = "MaidLocal/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _file(self, path, ctype):
        if not os.path.isfile(path):
            return self._send(404, b"not found", "text/plain; charset=utf-8")
        size = os.path.getsize(path)
        start, end, code = 0, size - 1, 200
        rng = self.headers.get("Range")
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m:
                if m.group(1):
                    start = int(m.group(1))
                    if m.group(2):
                        end = int(m.group(2))
                elif m.group(2):
                    start = max(0, size - int(m.group(2)))
                end = min(end, size - 1)
                if start > end or start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
                code = 206
        length = end - start + 1
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(path, "rb") as f:
            f.seek(start)
            remaining = length
            while remaining > 0:
                chunk = f.read(min(65536, remaining))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    return
                remaining -= len(chunk)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        p = u.path
        try:
            if p in ("/", "/index.html"):
                self._file(os.path.join(ROOT, "index.html"),
                           "text/html; charset=utf-8")
            elif p == "/ajax":
                body = json.dumps(ajax_response(q)).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
            elif p in ("/entry/", "/entry"):
                eid = q.get("id", [""])[0]
                if not eid.isdigit():
                    return self._send(400, b"bad id", "text/plain")
                path = os.path.join(DATA, "entries", f"{int(eid) // 1000:03d}",
                                    f"{eid}.html.gz")
                if not os.path.isfile(path):
                    return self._send(404, b"entry not downloaded yet",
                                      "text/plain; charset=utf-8")
                with gzip.open(path, "rt", encoding="utf-8") as f:
                    text = f.read()
                self._send(200, text.encode("utf-8"), "text/html; charset=utf-8")
            elif p == "/img/maid-logo.jpg":
                self._file(os.path.join(ROOT, "img", "maid-logo.jpg"), "image/jpeg")
            elif p.startswith("/vendor/"):
                rel = urllib.parse.unquote(p[len("/vendor/"):])
                if ".." in rel or rel.startswith("/"):
                    return self._send(400, b"bad path", "text/plain")
                path = os.path.join(ROOT, "vendor", rel)
                ext = os.path.splitext(path)[1].lower()
                ctype = {".css": "text/css; charset=utf-8",
                         ".js": "application/javascript; charset=utf-8",
                         ".png": "image/png", ".jpg": "image/jpeg",
                         ".gif": "image/gif", ".svg": "image/svg+xml",
                         ".woff": "font/woff", ".woff2": "font/woff2",
                         ".ttf": "font/ttf"}.get(ext, "application/octet-stream")
                self._file(path, ctype)
            elif p.startswith(("/audio/cut/", "/audio/remote/", "/uncut/")):
                sub = next(s for s in ("audio/cut", "audio/remote", "uncut")
                           if p.startswith("/" + s + "/"))
                name = urllib.parse.unquote(p[len(sub) + 2:])
                if "/" in name or "\\" in name or ".." in name:
                    return self._send(400, b"bad path", "text/plain")
                self._file(os.path.join(ROOT, sub, name), "audio/mpeg")
            else:
                self._send(404, b"not found", "text/plain; charset=utf-8")
        except Exception as exc:
            self._send(500, str(exc).encode("utf-8"), "text/plain; charset=utf-8")

    do_HEAD = do_GET

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    print(f"MAID local: {TOTAL} entries loaded")
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    srv.daemon_threads = True
    print(f"Serving on http://{args.host}:{args.port}")
    srv.serve_forever()

if __name__ == "__main__":
    main()

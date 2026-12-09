# MAID / Paremiology — local re-creation

A self-contained re-creation of the web application at **https://maid.dict.ws**
(the *Mandarin Audio Idiolect Dictionary* / Paremiology database, associated
with Christoph Harbsmeier and the Thesaurus Linguae Sericae project).

Database snapshot crawled from the live site on 2026-12-08/09: all 40,146
entries and all entry modals, zero failures. Search and table output were
verified byte-for-byte against the live site.

## Run

```sh
./run.sh                 # or: python3 serve.py --port 8017
# open http://localhost:8017
```

The server binds to all interfaces (0.0.0.0) by default. Port 8000 is
avoided because another service on this host occupies it.

No third-party Python packages are required (standard library only).
jQuery / Bootstrap / DataTables are vendored in `vendor/`, so the app
works fully offline (the original site loads them from public CDNs).

## What is included

| Path | Content |
|---|---|
| `index.html` | Original front-end (DataTables table, search, filters, entry modal) |
| `serve.py` | Local web server: `/`, `/ajax`, `/entry/?id=N`, images, audio (with HTTP range support) |
| `data/entries.jsonl` | All 40,146 table rows: id, headword, pinyin, English (Harbsmeier), source flags |
| `data/entries/` | Every entry modal (word tab + per-character TLS tabs), gzipped HTML |
| `uncut/` | Original uncut MAID recordings (provided with this repository) |
| `audio/cut/` | 4,173 segments cut from the 911 `uncut/` recordings with ffmpeg, matching the site's `autosplit` pieces |
| `audio/remote/` | 13,955 audio files (≈9.7 GB) downloaded from tekstlab.uio.no — all remaining collections |
| `img/maid-logo.jpg` | Site logo |
| `vendor/` | Local copies of jQuery 2.1.3, Bootstrap 4.3.1, DataTables 1.10.20 (+ icons) |
| `run.sh` | Convenience launcher (PORT env var overrides the port) |
| `scripts/fetch_maid.py` | Crawler that rebuilds `data/` from maid.dict.ws (resumable) |
| `scripts/cut_audio.py` | Rebuilds `audio/cut/` from `data/cut_jobs.json` |
| `scripts/verify.py` | Compares local search behaviour with the live site |
| `scripts/fetch_remote_audio.py` | Downloads the remote audio collections (resumable) |
| `scripts/localize_remote_audio.py` | Rewrites entry modals to play downloaded audio locally |
| `scripts/list_remote_audio.py` | Inventories any audio still served remotely |

## Behaviour reproduced

* Server-side DataTables protocol (`/ajax`): pagination, global search,
  per-column "Choose" checkbox filters (✅ presence flags), entry counts.
* Search semantics (verified against the live site):
  * case-insensitive **substring** match on the Chinese headword and the
    English (Harbsmeier) translation;
  * **prefix** match on numbered pinyin, both spaced (`xian1 fa1`) and
    concatenated (`xian1fa1zhi4ren2`); `ü` is written `v` (`nv3`, `lv3`);
  * tone-marked pinyin and transcription texts are *not* searched.
* Entry modal: word tab (English, MAID audio + transcription, 成语大全,
  中国成语辞典, 名賢集) and one tab per character with its TLS dictionary
  article — identical markup to the original.
* Audio: fully local. `autosplit` segments of recordings present in `uncut/`
  are cut from the local files (`/audio/cut/...`); all other collections were
  downloaded from `tekstlab.uio.no` into `audio/remote/` and the modals
  rewritten to play them locally. Only 3 URLs (403 Forbidden at the origin,
  broken links on the live site too) still point at the remote host.

## Rebuilding the data

```sh
python3 scripts/fetch_maid.py          # crawl list + all entry modals (resumable)
python3 scripts/cut_audio.py --rebuild # cut local audio segments (needs ffmpeg)
python3 scripts/fetch_remote_audio.py  # download remaining remote audio
python3 scripts/localize_remote_audio.py  # rewire modals to local audio
python3 scripts/verify.py              # sanity-check search against live counts
```

## Credits / licensing

* MAID audio and transcriptions: Mandarin Audio Idiolect Dictionary
  (tekstlab.uio.no, University of Oslo).
* English glosses: Christoph Harbsmeier.
* Character articles: Thesaurus Linguae Sericae (TLS Project),
  CC BY-SA 4.0 — https://creativecommons.org/licenses/by-sa/4.0/
* 成语大全 / 中国成语辞典 / 名賢集 content is reproduced from the original
  site for research convenience; rights remain with the respective sources.

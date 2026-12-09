#!/usr/bin/env python3
"""Check local search behaviour against counts observed on maid.dict.ws."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import serve  # noqa: E402

EXPECTED = {
    "ai4": 55, "AI4": 55, "love": 10, "LOVE": 10,
    "xian1fa1zhi4ren2": 1, "xian1 fa1": 1, "fa1 zhi4": 0,
    "n1fa1": 0, "xian1fa1": 1, "ai": 288,
    "\u5236\u4eba": 2, "\u5148\u53d1\u5236\u4eba": 1,
    "\u0101i": 0, "zh\u00ec": 0, "ancestry": 0,
    "first move": 1, "Make the first": 1,
    "nv3": 17, "lv3": 30, "ai4ze2": 1,
    "\u7275\u7740\u654c\u4eba\u7684\u9f3b\u5b50\u8d70": 0,
    "nu:3": 1, "nu3:": 0, "an1le4tu3:": 1, "an1le4tu:3": 0,
    "yi1shan1lan2lu:3": 1, "yi1shan1lan2lu3:": 0, "zhan4lu:e4": 1,
}

def count(q):
    r = serve.ajax_response({"search[value]": [q]})
    return r["recordsFiltered"]

def main():
    print(f"entries loaded: {serve.TOTAL}")
    ok = True
    for q, exp in EXPECTED.items():
        got = count(q)
        mark = "OK " if got == exp else "DIFF"
        if got != exp:
            ok = False
        print(f"{mark} {q!r}: local={got} live={exp}")
    # column filter sanity
    r = serve.ajax_response({"columns[2][search][value]": ["tick"]})
    print("audio-flag entries:", r["recordsFiltered"], "(live: 11864)")
    print("ALL OK" if ok else "DIFFERENCES FOUND")

if __name__ == "__main__":
    main()

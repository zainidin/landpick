#!/usr/bin/env python3
"""Mirror plot statuses of Al Qasimiya 1/2/3 from the developer's interactive map into data.js.

The developer map (interactive-map.alrasikhoon.ae) is the source of truth since 08.12.2026 (Nick).
Mapping: sold/reserved -> sold on landpick, available -> free. Other projects are not touched.
Only status fields change; prices, areas and coordinates stay as they are.
"""
import json
import os
import re
import sys
import urllib.request

DATA = sys.argv[1] if len(sys.argv) > 1 else "data.js"
BASE = "https://interactive-map.alrasikhoon.ae/en/p/alqasimia-gate-{}/masterplan"
GATES = {"one": "qasimiya1", "two": "qasimiya2", "three": "qasimiya3"}
SOLD = {"sold", "reserved"}
FREE = {"available"}
# A sold plot loses its category in data.js. categories.json keeps the last known non-"wh" category
# of every plot (taken from the git history of data.js), so a re-released plot comes back as it was.
CATEGORIES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "categories.json")
DEFAULT_FREE_CATEGORY = "wh"
MIN_OVERLAP = 0.95  # refuse to sync when the developer map no longer matches our plot numbers
MAX_CHANGED = 0.30  # refuse when a third of a project flips in one run: more likely a broken page than real sales


def fetch_plots(gate):
    req = urllib.request.Request(BASE.format(gate), headers={"User-Agent": "landpick-status-sync"})
    with urllib.request.urlopen(req, timeout=60) as r:
        html = r.read().decode("utf-8")
    m = re.search(r'<script[^>]*data-page="app"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        raise SystemExit(f"gate {gate}: page data not found, page layout changed")
    plots = json.loads(m.group(1))["props"]["plots"]
    out = {}
    for p in plots:
        code, status = str(p.get("code") or ""), p.get("status")
        if not code:
            continue
        if status not in SOLD | FREE:
            raise SystemExit(f"gate {gate}: unknown status {status!r} for plot {code}")
        out[code] = status
    return out


def main():
    text = open(DATA, encoding="utf-8").read()
    a, b = text.index("["), text.rindex("]") + 1
    projects = json.loads(text[a:b])
    by_key = {p["key"]: p for p in projects}
    categories = json.load(open(CATEGORIES, encoding="utf-8"))

    # Fetch everything first: a failure on any gate leaves data.js untouched.
    partner = {key: fetch_plots(gate) for gate, key in GATES.items()}

    changes = []
    for key, remote in partner.items():
        start = len(changes)
        plots = by_key[key]["plots"]
        ours = {x[0] for x in plots}
        overlap = len(ours & set(remote)) / len(ours)
        if overlap < MIN_OVERLAP:
            raise SystemExit(f"{key}: only {overlap:.0%} of our plots found on the developer map, sync stopped")
        for x in plots:
            st = remote.get(x[0])
            if st is None:
                continue
            if st in SOLD and x[3] != 1:
                if x[4] != DEFAULT_FREE_CATEGORY:
                    categories.setdefault(key, {})[x[0]] = x[4]
                x[3], x[4] = 1, "sold"
                changes.append(f"{key} {x[0]} -> sold ({st})")
            elif st in FREE and x[3] == 1:
                x[3], x[4] = 0, categories.get(key, {}).get(x[0], DEFAULT_FREE_CATEGORY)
                changes.append(f"{key} {x[0]} -> free")
        if len(changes) - start > MAX_CHANGED * len(plots):
            raise SystemExit(f"{key}: {len(changes) - start} of {len(plots)} plots would change at once, sync stopped")

    if not changes:
        print("no changes")
        return
    new = text[:a] + json.dumps(projects, ensure_ascii=False, separators=(",", ":")) + text[b:]
    open(DATA, "w", encoding="utf-8").write(new)
    with open(CATEGORIES, "w", encoding="utf-8") as f:
        json.dump(categories, f, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"{len(changes)} changes")
    print("\n".join(changes))


if __name__ == "__main__":
    main()

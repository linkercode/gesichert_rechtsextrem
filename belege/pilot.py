"""Draw a fixed random sample across all source types (no hand-picking).

Usage: python -m belege.pilot data/exhibits.json data/pilot.json
"""
import json
import random
import sys

SIZE = {"web": 16, "youtube": 14, "telegram": 4, "x": 2, "facebook": 2, "instagram": 1, "other": 1}


def main():
    rows = json.load(open(sys.argv[1], encoding="utf-8"))
    rng = random.Random(20261204)
    ids = []
    for platform, n in SIZE.items():
        ids += sorted(rng.sample([r["id"] for r in rows if r["platform"] == platform], n))
    json.dump(ids, open(sys.argv[2], "w", encoding="utf-8"), indent=1)
    print(len(ids), "items drawn")


if __name__ == "__main__":
    main()

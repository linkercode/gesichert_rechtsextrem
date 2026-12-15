"""Step 4: open candidates for the chosen exhibits and apply the rules.

Usage: python -m belege.run data/exhibits.json data/pilot.json data/results.json

Optional inputs, both plain JSON in data/:
  candidates.json  {"<exhibit id>": ["https://...", ...]}   suggestions from any search
  accounts.json    {"telegram": {"<author>": {"handle": "...", "proof": "https://..."}}}
"""
import json
import os
import sys
from datetime import datetime, timezone

from . import fetch, match
from .extract import url_variants


def read(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def youtube_candidates(ex):
    """Every video the cited channel published on the cited day."""
    if not ex["published"]:
        return []
    day = match.de_date(ex["published"]).isoformat()
    ids = fetch.channel_ids(ex["channel"])
    if not ids:
        raise LookupError("no channel with this exact name found")
    return [u for cid in ids for u in fetch.channel_videos(cid, day, lambda m: print("   ", cid, m, flush=True))]


def candidates(ex, extra, accounts):
    cands, errors = [], []

    def keep(c, e, url):
        if c:
            cands.append(c)
        else:
            errors.append({"url": url, "error": e})

    p = ex["platform"]
    if p == "web":
        printed = url_variants(ex["url_printed"] or "")
        # "in: https://site.tv" only names the site; "abrufbar unter" or a path names the page itself.
        if "abrufbar unter" not in ex["citation"]:
            printed = [u for u in printed if len(u.split("/", 3)[-1]) > 1 and u.count("/") >= 3]
        for u in list(dict.fromkeys(printed + extra)):
            c, e = fetch.web(u)
            if c and u in printed:
                c["printed"] = True
            keep(c, e, u)
    elif p == "youtube" and ex["channel"]:
        for u in list(dict.fromkeys(extra + youtube_candidates(ex))):
            c, e = fetch.youtube(u, captions=bool(ex["quotes"]))
            keep(c, e, u)
    elif p == "telegram":
        acc = accounts.get("telegram", {}).get(ex["channel"] or ex["author"])
        if not acc:
            return [], []
        got, e = fetch.telegram_day(acc["handle"], match.de_date(ex["published"]).isoformat(), acc["proof"])
        cands += got
        if e:
            errors.append({"url": "https://t.me/s/" + acc["handle"], "error": e})
    return cands, errors


def main():
    rows = {r["id"]: r for r in read(sys.argv[1], [])}
    base = os.path.dirname(sys.argv[1])
    extra, accounts = read(os.path.join(base, "candidates.json"), {}), read(os.path.join(base, "accounts.json"), {})
    fixes = read(os.path.join(base, "corrections.json"), {})
    only = set(sys.argv[4:])
    results = read(sys.argv[3], {})
    for i in read(sys.argv[2], []):
        if only and i not in only and rows[i]["platform"] not in only:
            continue
        ex = {**rows[i], **fixes.get(i, {})}
        if ex["platform"] in ("x", "facebook", "instagram", "tiktok"):
            res = {"status": "login_needed", "reason": "the platform shows no searchable posts without login"}
        elif ex["platform"] == "other":
            res = {"status": "not_enough_info", "reason": "source type not covered yet"}
        else:
            try:
                cands, errors = candidates(ex, extra.get(i, []), accounts)
            except Exception as e:  # one broken source must not stop the run
                cands, errors = [], [{"url": None, "error": f"{type(e).__name__}: {e}"[:160]}]
            res = match.decide(ex, cands)
            res["errors"] = errors
            if not cands and errors:
                res["status"], res["reason"] = "unreachable", errors[0]["error"]
        res["checked"] = datetime.now(timezone.utc).date().isoformat()
        results[i] = res
        print(f"{i:17} {ex['platform']:9} {res['status']:15} {res.get('url') or res.get('reason')}", flush=True)
        with open(sys.argv[3], "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()

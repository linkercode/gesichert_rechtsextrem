"""Step 3: decide whether a candidate IS the cited exhibit.

Pure rules, no guessing. A candidate is a dict describing a page that was
actually opened. Every rule has to pass, and exactly one candidate may pass.
"""
import re
import unicodedata
from datetime import date

MIN_WORDS = 5          # shorter quotes are too common to prove anything
CAPTION_MIN = 0.90     # share of quote words an automatic caption must contain
STAMP_SLACK = 90       # seconds between printed and found timestamp


def words(s):
    s = unicodedata.normalize("NFKC", s or "").casefold().replace("\u00ad", "")
    s = re.sub(r"(?<=\w)[-‐‑–](?=\w)", "", s)
    return re.findall(r"\w+", s)


def squash(s):
    return "".join(words(s))


def segments(quote):
    """Split at omissions and drop the authors' own insertions in brackets."""
    parts = re.split(r"\[\s*(?:\.{2,}|…)\s*\]|\[[^\]]*\]", quote)
    return [p for p in parts if len(words(p)) >= 3]


def de_date(s):
    d, m, y = map(int, s.split("."))
    return date(y, m, d)


def quote_in_text(quote, text):
    """All parts of the quote, word for word, in order."""
    segs, hay, pos = segments(quote), squash(text), 0
    if sum(len(words(s)) for s in segs) < MIN_WORDS:
        return False
    for s in segs:
        i = hay.find(squash(s), pos)
        if i < 0:
            return False
        pos = i + len(squash(s))
    return True


def quote_in_captions(quote, cues):
    """Find the quote in [(seconds, text)]. Returns (share, start_seconds)."""
    from difflib import SequenceMatcher
    stream = [(w, t) for t, txt in cues for w in words(txt)]
    hay = [w for w, _ in stream]
    total = hit = pos = 0
    start = None
    for seg in segments(quote):
        q = words(seg)
        total += len(q)
        best = (0, None)
        index = {}
        for j in range(pos, len(hay)):
            index.setdefault(hay[j], []).append(j)
        starts = {j - k for k, w in enumerate(q[:12]) for j in index.get(w, []) if j - k >= pos}
        for s in starts:
            win = hay[s: s + len(q) + max(2, len(q) // 8)]
            if len(set(q) & set(win)) <= best[0] * 0.8:
                continue
            m = sum(b.size for b in SequenceMatcher(None, q, win, autojunk=False).get_matching_blocks())
            if m > best[0]:
                best = (m, s)
        if best[1] is None:
            continue
        hit += best[0]
        pos = best[1] + len(q) // 2
        if start is None:
            start = stream[best[1]][1]
    return (hit / total if total >= MIN_WORDS else 0.0), start


def same_title(cited, seen):
    c = squash(cited)
    if len(words(cited)) < 3:
        return any(c == squash(s) for s in seen)
    return any(c == squash(s) or (len(c) >= 25 and c in squash(s)) for s in seen)


def stamp_seconds(s):
    n = 0
    for p in s.split(":"):
        n = n * 60 + int(p)
    return n


def check(ex, cand):
    """Returns (ok, {rule: (passed, explanation)})."""
    r = {}
    if ex.get("conflicts"):
        r["exhibit"] = (False, "this number is used for two different items in the brief")
    if ex["platform"] == "web":
        ok = bool(ex["domain"]) and (cand["domain"] == ex["domain"] or cand["domain"].endswith("." + ex["domain"]))
        r["source"] = (ok, f"cited {ex['domain']}, found {cand['domain']}")
    elif ex.get("channel"):
        r["source"] = (squash(ex["channel"]) == squash(cand.get("channel")),
                       f"cited channel {ex['channel']!r}, found {cand.get('channel')!r}")
    else:
        r["source"] = (bool(cand.get("account_proof")),
                       f"account {cand.get('channel')!r}, proof: {cand.get('account_proof') or 'none'}")

    undated = not ex["published"]
    if undated:
        r["date"] = (True, "the brief gives no publication date")
    else:
        got = cand.get("dates") or []
        r["date"] = (de_date(ex["published"]).isoformat() in got, f"cited {ex['published']}, found {', '.join(got) or 'none'}")

    title = same_title(ex["title"], cand["titles"]) if ex.get("title") else None
    quote, why = None, []
    usable = [q for q in ex["quotes"] if sum(len(words(s)) for s in segments(q["text"])) >= MIN_WORDS]
    for q in usable:
        if cand.get("text") and quote_in_text(q["text"], cand["text"]):
            quote = True
            why.append("quote found word for word")
            break
        if cand.get("cues"):
            share, at = quote_in_captions(q["text"], cand["cues"])
            if share >= CAPTION_MIN:
                if q.get("at") and abs(stamp_seconds(q["at"]) - at) > STAMP_SLACK:
                    why.append(f"quote at {at:.0f}s, but the brief says {q['at']}")
                    quote = False
                    continue
                cand["at"] = int(at)
                quote = True
                why.append(f"quote found in captions ({share:.0%} of words) at {at:.0f}s")
                break
            why.append(f"captions contain only {share:.0%} of the quote")
        elif ex["platform"] == "youtube":
            why.append("no captions to check the quote")
        quote = False
    if ex["quotes"] and not usable:
        why.append("quote too short to prove anything, not checked")
    elif ex["platform"] == "web" and quote is False:
        why.append("the quote is not on the page word for word")
    if title is not None:
        why.append("title matches" if title else f"title differs: {cand['titles'][:1]}")
    if undated:
        # Without a date, only the address printed in the brief or the quote can settle it.
        exact = title and len(words(ex["title"])) >= 4 and squash(ex["title"]) in map(squash, cand["titles"])
        content = bool((title and quote) or exact or cand.get("printed"))
        if cand.get("printed"):
            why.append("this exact address is printed in the brief")
        if content and not quote:
            why.append("undated page: its content may have changed since it was cited")
    elif ex["platform"] == "web":
        content = bool(title) if title is not None else bool(quote)
    else:
        # A video or post must prove its quote; the title alone only counts if nothing is quoted.
        content = bool(quote) if usable else bool(title)
    if not ex["quotes"] and title is None:
        why.append("the brief gives neither title nor quote to compare")
    r["content"] = (content, "; ".join(why))
    return all(v[0] for v in r.values()), r


def decide(ex, cands):
    """Status for one exhibit, given every candidate that was opened."""
    seen, passed, log = set(), [], []
    for c in cands:
        if c["url"] in seen:
            continue
        seen.add(c["url"])
        ok, rules = check(ex, c)
        log.append({"url": c["url"], "ok": ok, "rules": rules})
        if ok:
            passed.append((c, rules))
    if len(passed) == 1:
        c, rules = passed[0]
        return {"status": "confirmed", "url": c["url"], "at": c.get("at"), "proof": rules, "log": log}
    if len(passed) > 1:
        return {"status": "ambiguous", "reason": f"{len(passed)} items fit equally well", "log": log}
    if ex.get("conflicts"):
        return {"status": "conflict", "reason": "number used for two different items in the brief", "log": log}
    if not cands:
        return {"status": "not_searched", "reason": "no candidate page could be opened yet", "log": log}
    if not ex["quotes"] and not ex.get("title"):
        return {"status": "not_enough_info", "reason": "no title or quote to compare", "log": log}
    near = [x for x in log if x["rules"]["source"][0] and x["rules"]["date"][0]]
    if near and ex["platform"] != "web":
        # Right account, right day, quote not provable by machine: a person has to look or listen.
        return {"status": "needs_check", "reason": "right account and day, but the quote could not be proven automatically",
                "look_at": [x["url"] for x in near], "log": log}
    return {"status": "not_found", "reason": "no opened page passed every rule", "log": log}

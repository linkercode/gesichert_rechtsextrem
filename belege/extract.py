"""Step 1: read every numbered exhibit citation out of the PDF.

Usage: python -m belege.extract BRIEF.pdf data/exhibits.json
"""
import json
import re
import sys
from bisect import bisect_right

COLL = r"(Materialsammlung|Belegkonvolut)"
CITE = re.compile(COLL + r" (\d\d\.\d\d\.20\d\d)\W{0,4}Beleg(?:e)? ?Nrn?\.? ?(\d{1,4})(?!\d)")
DATE = r"\d{1,2}\.\d{1,2}\.(?:19|20)\d\d"
OPEN, CLOSE = "„", "“”"

PLATFORMS = [
    ("facebook", r"Facebook"),
    ("x", r"Tweet|\bX-(?:Post|Beitrag|Eintrag)|Retweet"),
    ("telegram", r"Telegram"),
    ("instagram", r"Instagram"),
    ("youtube", r"you ?tube"),
    ("tiktok", r"tiktok"),
    ("web", r"www\.|https?:"),
]


def clean_page(text):
    """Drop letterhead, footer and OCR underscores, keep line breaks."""
    out = []
    for i, line in enumerate(text.split("\n")):
        s = line.replace("_", " ").strip()
        if re.fullmatch(r"www\.redeker\.de|Seite \d+", s):
            continue
        if i < 8 and (re.search(r"REDEKER|SELLN|DAHS", s) or re.fullmatch(r"\W*\w?\W*\d{0,2}\W*", s)):
            continue
        out.append(s)
    return "\n".join(out).strip() + "\n"


MAYBE = "\u2010"  # a hyphen at a line break inside a URL: printed or inserted?


def join_urls(text):
    """Join web addresses broken over several lines.

    A hyphen at the break is marked as uncertain, not silently kept or dropped.
    """
    broken = re.compile(r"(https?://[^\s,;„“]*[^\s,;.„“])\n(?=[^\s„“(]*[a-z0-9/=-])([^\s]+)")
    while True:
        m = broken.search(text)
        if not m or (m.group(1).endswith(".html") or m.group(1).endswith(".pdf")):
            return text
        left = m.group(1)
        if re.match(r"[A-ZÄÖÜ]", m.group(2)) or left.endswith("/") or re.search(r"\.\d{4,}$", left):
            text = text[: m.start()] + left + " " + text[m.end(1) + 1:]
            continue
        left = left[:-1] + MAYBE if left.endswith("-") else left
        text = text[: m.start()] + left + m.group(2) + text[m.end():]


def url_variants(url):
    """Every reading of an address with uncertain hyphens."""
    out = [""]
    for part in re.split(f"({MAYBE})", url):
        out = [o + x for o in out for x in (("-", "") if part == MAYBE else (part,))]
    return out


def join_lines(text):
    """Undo line-break hyphenation. A capital after the hyphen keeps it."""
    text = join_urls(text)
    text = re.sub(r"(\w)[-¬]\n([a-zäöüß])", r"\1\2", text)
    text = re.sub(r"(\w)-\n([A-ZÄÖÜ])", r"\1-\2", text)
    return re.sub(r"\s+", " ", text)


def load(pdf):
    import pymupdf
    chunks, starts, pos = [], [], 0
    for page in pymupdf.open(pdf):
        # Page text is joined on its own so every offset maps to one page.
        c = join_lines(clean_page(page.get_text()))
        starts.append(pos)
        chunks.append(c)
        pos += len(c)
    return "".join(chunks), starts


def attached_quote(before):
    """The quotation ending directly before the citation, or None.

    Only a quote that touches the citation counts. A timestamp in brackets
    may stand in between. Anything looser could belong to another exhibit.
    """
    m = re.search(r"[“”\"'‘’]+[.,]?\s*(?:\((\d{1,2}:\d\d(?::\d\d)?)[^)]{0,25}\)\.?)?\s*$", before)
    if not m:
        return None, None
    body = before[: m.start()]
    depth = 0
    for i in range(len(body) - 1, -1, -1):
        if body[i] in CLOSE:
            depth += 1
        elif body[i] == OPEN:
            if depth == 0:
                return body[i + 1:].strip(" „"), m.group(1)
            depth -= 1
    return None, None


def parse_citation(c):
    r = {}
    c = re.sub(r"(\d\d)[.,](\d\d)[.,]((?:19|20)\d\d)", r"\1.\2.\3", c)
    r["platform"] = next((n for n, p in PLATFORMS if re.search(p, c, re.I)), "other")
    r["kind"] = next((n for n, p in [("retweet", r"Retweet"), ("reply", r"Antwort auf"), ("story", r"Story")]
                      if re.search(p, c)), "post")
    acc = re.search(r"(?:abgerufen|angerufen) am (" + DATE + r")|\(Abruf vom (" + DATE + ")", c)
    r["accessed"] = (acc.group(1) or acc.group(2)) if acc else None
    head = re.split(r",? ?(?:alle )?(?:zuletzt )?(?:abgerufen|angerufen)|,? ?\(Abruf", c)[0]
    online = re.search(r"(?:veröffentlicht in|in): [^,]*? (?:am|vom) (" + DATE + ")", head)
    dates = re.findall(DATE, head)
    r["published"] = online.group(1) if online else (dates[0] if dates else None)
    r["dates"] = dates
    ch = re.search(r"Kanal:? ?[„\"“](.+?)[“\"”‘*]", head)
    own = re.match(r"You ?tube-Kanal (.+?), [A-Z]\w+: ", head, re.I)
    r["channel"] = ch.group(1).strip(" *") if ch else own.group(1).strip() if own else None
    rest = head[: ch.start()] if ch else head
    # A closing mark ends the title only where the citation goes on; inner quotes do not.
    ts = [t.strip(" ‘’“”\"") for t, nxt in
          re.findall(r"„(.+?)[“”](?=(\s*(?:[,;(]|vom |abruf|veröff|\d|$)))", rest) if t.strip()]
    r["title"] = ts[-1] if ts else None
    u = re.search(r"https?://[^\s,;]+", head)
    r["url_printed"] = u.group(0).rstrip(",.;") if u else None
    d = re.search(r"(?:https?://|www\.)([\w.-]+\.\w{2,})", head)
    r["domain"] = re.sub(r"^www\.", "", d.group(1)) if d else None
    a = re.match(r"([^:„]{2,70}?)(?::| vom )", head)
    r["author"] = a.group(1).strip() if a else None
    return r


def extract(text, starts):
    found = {}
    ms = list(CITE.finditer(text))
    for i, m in enumerate(ms):
        stop = ms[i + 1].start() if i + 1 < len(ms) else len(text)
        after = text[m.end(): min(stop, m.end() + 450)].lstrip(" :;,")
        e = re.search(r"(?:abgerufen|angerufen) am \d\d\.\d\d\.\d{4}|\(Abruf vom \d\d\.\d\d\.\d{4}\)", after)
        first = after[: e.end()] if e else re.split(r"(?<=\d{4}) (?=[A-ZÄÖÜ„(])|(?<=S\. \d) ", after)[0][:260]
        quote, stamp = attached_quote(text[max(0, m.start() - 6000): m.start()])
        page = bisect_right(starts, m.start())
        key = f"{m.group(2)}-{int(m.group(3))}"
        rec = {"id": key, "collection": f"{m.group(1)} {m.group(2)}", "nr": int(m.group(3)),
               "pages": [page], "citation": first, "complete": bool(e),
               "quotes": [{"text": quote, "at": stamp, "page": page}] if quote else [],
               **parse_citation(first)}
        if key not in found:
            found[key] = rec
            continue
        old = found[key]
        if page not in old["pages"]:
            old["pages"].append(page)
        old["quotes"] += rec["quotes"]
        if rec["complete"] and not old["complete"]:
            for k, v in rec.items():
                if k not in ("pages", "quotes"):
                    old[k] = v
        elif rec["complete"] and (rec["published"], rec["platform"]) != (old["published"], old["platform"]):
            old.setdefault("conflicts", []).append({"page": page, "citation": first})
    return sorted(found.values(), key=lambda r: (r["collection"][-4:], r["collection"], r["nr"]))


def main():
    text, starts = load(sys.argv[1])
    rows = extract(text, starts)
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    print(len(rows), "exhibits")


if __name__ == "__main__":
    main()

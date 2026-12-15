"""Open candidate pages and describe what is really there. Stores no media."""
import html
import json
import re
import subprocess
import time
import urllib.parse
import urllib.robotparser
from datetime import datetime, timedelta, timezone

import requests
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (compatible; exhibit-link-checker/0.1)"
PAUSE = 1.5
_robots, _last = {}, {}


def berlin_day(stamp):
    """Calendar day in Germany for an ISO timestamp (EU summer time rule)."""
    stamp = stamp.strip()
    if re.fullmatch(r"\d{4}-\d\d-\d\d", stamp):
        return stamp
    try:
        t = datetime.fromisoformat(re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", stamp.replace("Z", "+00:00")))
    except ValueError:
        return None
    if t.tzinfo is None:
        return t.date().isoformat()
    t = t.astimezone(timezone.utc)

    def last_sunday(month):
        d = datetime(t.year, month, 31, 1, tzinfo=timezone.utc)
        return d - timedelta(days=(d.weekday() + 1) % 7)

    summer = last_sunday(3) <= t < last_sunday(10)
    return (t + timedelta(hours=2 if summer else 1)).date().isoformat()


MONTHS = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()
DAY = re.compile(r"^\s*(\d{1,2})\.\s?(?:(\d{1,2})\.|(" + "|".join(MONTHS) + r"))\s?(20\d\d)\s*$")


def visible_day(text):
    d, m, name, y = DAY.match(text).groups()
    return f"{y}-{int(m) if m else MONTHS.index(name) + 1:02}-{int(d):02}"


def allowed(url):
    p = urllib.parse.urlsplit(url)
    root = f"{p.scheme}://{p.netloc}"
    if root not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            r = requests.get(root + "/robots.txt", headers={"User-Agent": UA}, timeout=20)
            rp.parse(r.text.splitlines() if r.ok else [])
        except requests.RequestException:
            rp.parse([])
        _robots[root] = rp
    return _robots[root].can_fetch(UA, url)


def get(url):
    host = urllib.parse.urlsplit(url).netloc
    time.sleep(max(0, PAUSE - (time.time() - _last.get(host, 0))))
    _last[host] = time.time()
    return requests.get(url, headers={"User-Agent": UA, "Accept-Language": "de"}, timeout=30)


def ld_nodes(soup):
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            stack = [json.loads(tag.string or "")]
        except ValueError:
            continue
        while stack:
            n = stack.pop()
            if isinstance(n, list):
                stack += n
            elif isinstance(n, dict):
                yield n
                stack += [v for v in n.values() if isinstance(v, (dict, list))]


def web(url):
    """Returns (candidate, error)."""
    if not allowed(url):
        return None, "robots.txt disallows automated access"
    try:
        r = get(url)
    except requests.RequestException as e:
        return None, type(e).__name__
    if r.status_code != 200:
        return None, f"HTTP {r.status_code}"
    if "html" not in r.headers.get("Content-Type", ""):
        return None, "not a web page"
    soup = BeautifulSoup(r.content, "html.parser")
    meta = lambda *n: [t["content"] for k in n for a in ("property", "name") for t in soup.find_all("meta", {a: k})
                       if t.get("content")]
    titles = meta("og:title", "twitter:title") + [h.get_text(" ", strip=True) for h in soup.find_all("h1")]
    stamps = meta("article:published_time", "date", "article:modified_time")
    for n in ld_nodes(soup):
        kind = n.get("@type")
        if any("Article" in str(k) or str(k) in ("VideoObject", "BlogPosting") for k in (kind if isinstance(kind, list) else [kind])):
            titles += [x for x in (n.get("headline"), n.get("name")) if isinstance(x, str)]
            stamps += [x for x in (n.get("datePublished"), n.get("dateModified"), n.get("uploadDate")) if isinstance(x, str)]
    if not stamps:
        stamps = [t["datetime"] for t in soup.find_all("time", datetime=True)[:1]]
    if not stamps:
        # No machine-readable date: take the first element that consists of a date and nothing else.
        for el in soup.find_all(string=DAY):
            stamps = [visible_day(el)]
            break
    if soup.title:
        titles.append(soup.title.get_text(" ", strip=True))
    canon = soup.find("link", rel="canonical")
    final = urllib.parse.urljoin(r.url, canon["href"]) if canon and canon.get("href") else r.url
    if urllib.parse.urlsplit(final).path in ("", "/") and urllib.parse.urlsplit(r.url).path not in ("", "/"):
        final = r.url
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    return {"url": final, "domain": re.sub(r"^www\.", "", urllib.parse.urlsplit(r.url).netloc),
            "titles": [html.unescape(t) for t in dict.fromkeys(titles)],
            "dates": sorted({d for d in map(berlin_day, stamps) if d}),
            "text": soup.get_text(" ", strip=True)}, None


# --- YouTube: metadata and captions only, never the video ------------------

def _ydl(*args):
    for wait in (4, 15, 0):
        p = subprocess.run(["yt-dlp", "--skip-download", "--no-warnings", "--ignore-config", "--no-cache-dir",
                            "--sleep-requests", "0.5", "--ignore-no-formats-error",
                            "--extractor-args", "youtube:lang=de", "-J", *args],
                           capture_output=True, timeout=180)
        data = json.loads(p.stdout) if p.stdout.strip() else None
        if data:
            return data
        err = p.stderr.decode("utf-8", "replace").strip().split("\n")[-1][:160] or "no answer"
        if re.search(r"private|removed|unavailable|terminated|does not have a|not exist", err, re.I):
            break  # a clear answer; asking again would not change it
        time.sleep(wait)
    raise RuntimeError(err)


def youtube_search(query, n=10):
    found = _ydl("--flat-playlist", f"ytsearch{n}:{query}").get("entries") or []
    return [(e["url"], e.get("channel"), e.get("title")) for e in found if e.get("url")]


def youtube(url, captions=True):
    cues, kind = [], None
    try:
        i = _ydl(url)
        if not (i.get("timestamp") or i.get("upload_date")):  # sometimes left out; ask once more
            time.sleep(3)
            i = _ydl(url)
    except (RuntimeError, ValueError, subprocess.TimeoutExpired) as e:
        return None, str(e)[:160]
    for k in ("subtitles", "automatic_captions") if captions else ():
        track = next((v for l, v in (i.get(k) or {}).items() if l in ("de", "de-orig", "de-DE")), None)
        js = next((f for f in track or [] if f.get("ext") == "json3"), None)
        if not js:
            continue
        data = None
        for wait in (5, 20, 60):
            try:
                data = get(js["url"]).json()
                break
            except (requests.RequestException, ValueError):
                time.sleep(wait)
        if data is None:
            # Captions exist but were refused: an error, never "there are no captions".
            return None, "captions exist but could not be read; try again later"
        cues = [(e.get("tStartMs", 0) / 1000, "".join(x.get("utf8", "") for x in e["segs"]))
                for e in data.get("events", []) if e.get("segs")]
        if cues:
            kind = k
            break
    ts = i.get("release_timestamp") or i.get("timestamp")
    day = berlin_day(datetime.fromtimestamp(ts, timezone.utc).isoformat()) if ts else None
    if not day and i.get("upload_date"):
        u = i["upload_date"]
        day = f"{u[:4]}-{u[4:6]}-{u[6:]}"
    days = {day} if day else set()
    if i.get("timestamp"):
        days.add(berlin_day(datetime.fromtimestamp(i["timestamp"], timezone.utc).isoformat()))
    return {"url": f"https://www.youtube.com/watch?v={i['id']}", "domain": "youtube.com", "channel": i.get("channel"),
            "channel_id": i.get("channel_id"), "titles": [i.get("title") or ""], "dates": sorted(days),
            "text": i.get("description") or "", "cues": cues, "captions": kind}, None


def channel_ids(name):
    """Every channel search offers whose name equals the cited one."""
    from .match import squash
    found = {}
    q = urllib.parse.quote(name)
    for url in (f"https://www.youtube.com/results?search_query={q}&sp=EgIQAg%3D%3D", f"ytsearch20:{name}"):
        for e in _ydl("--flat-playlist", "--playlist-end", "20", url).get("entries") or []:
            if squash(e.get("channel") or e.get("title")) == squash(name) and e.get("channel_id"):
                found[e["channel_id"]] = 1
    return list(found)


def channel_videos(cid, day, log=lambda m: None):
    """All videos and streams a channel published on one day.

    The lists are newest first, so a binary search finds the day; then the
    neighbours are read until the day is clearly over on both sides.
    """
    hits = []
    for tab in ("videos", "streams"):
        try:
            ids = [e["id"] for e in _ydl("--flat-playlist", f"https://www.youtube.com/channel/{cid}/{tab}").get("entries") or []]
        except RuntimeError as e:
            if "does not have a" in str(e):
                continue
            raise
        seen = {}

        def days(k):
            if k not in seen:
                c, _ = youtube("https://www.youtube.com/watch?v=" + ids[k], captions=False)
                seen[k] = c["dates"] if c else []
            return seen[k]

        def near(k):
            """Date at k, or at the next older video that has one."""
            while k < len(ids) and not days(k):
                k += 1
            return (min(days(k)) if k < len(ids) else "0000")

        lo, hi = 0, len(ids)
        while lo < hi:
            mid = (lo + hi) // 2
            if near(mid) > day:
                lo = mid + 1
            else:
                hi = mid
        for k in range(max(0, lo - 3), len(ids)):
            if day in days(k):
                hits.append("https://www.youtube.com/watch?v=" + ids[k])
            elif k > lo + 3 and days(k) and max(days(k)) < day:
                break
        log(f"{tab}: {len(ids)} listed, {len(seen)} opened")
    return hits


# --- Telegram: the public web preview of a channel --------------------------

def telegram_day(handle, day, proof, limit=80):
    """Every post of a public channel on one day, paging back from the newest."""
    before, hits = None, []
    for _ in range(limit):
        posts, err = telegram(handle, None, proof, before)
        if not posts:
            return hits, err
        hits += [p for p in posts if day in p["dates"]]
        before = min(int(p["url"].rsplit("/", 1)[1]) for p in posts)
        if min(p["dates"][0] for p in posts) < day or before <= 1:
            return hits, None
    return hits, "channel too long to page back to that day"


def telegram(handle, query, proof, before=None):
    """One page of a public channel: posts matching a query, or posts before a number."""
    arg = f"?q={urllib.parse.quote(query)}" if query else f"?before={before}" if before else ""
    url = f"https://t.me/s/{handle}{arg}"
    r = get(url)
    soup = BeautifulSoup(r.content, "html.parser")
    out = []
    for m in soup.select("div.tgme_widget_message[data-post]"):
        t, when = m.select_one(".tgme_widget_message_text"), m.select_one("a.tgme_widget_message_date time")
        name = m.select_one(".tgme_widget_message_owner_name")
        if when:
            out.append({"url": "https://t.me/" + m["data-post"], "domain": "t.me", "titles": [],
                        "channel": name.get_text(strip=True) if name else handle, "account_proof": proof,
                        "dates": [berlin_day(when["datetime"])], "text": t.get_text(" ", strip=True) if t else ""})
    return out, None if out else f"HTTP {r.status_code}, no posts"

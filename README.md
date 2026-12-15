# gesichert_rechtsextrem

Finds the public originals of the exhibits cited in the defence brief of 4 December 2026
(Verwaltungsgericht Köln, 13 K 3895/25) and lists them on one local page.

**Rule: no guesses.** A link is shown only if all of these hold for a page that was actually opened:

| Check | Requirement |
|---|---|
| Source | the cited website or channel name; for accounts cited only by a person's name, a link from that person's own site |
| Date | the cited day, in German time |
| Content | the quote; the title only counts where the brief quotes nothing that can be checked, or for articles |
| Unique | exactly one candidate passes |

Video quotes are compared with captions and need 90 % of the words. Pages cited without a date need the exact
title or an address printed in the brief. Everything else gets a reason instead of a link.

## Use

This builds the viewer page on your own computer. The page is not part of this repository, and neither is the brief.

**1. Install.** You need Python 3.11 or newer.

    pip install requests beautifulsoup4 pymupdf yt-dlp

**2. Get the brief.** Download the PDF (about 215 MB) from the
[Internet Archive](https://archive.org/details/afd-verfassungsschutz-klageerwiderung-2026) and save it as
`data/brief.pdf`. That copy is not an official publication.

**3. Build the page.** Run these in the main folder, in this order:

    python -m belege.extract data/brief.pdf data/exhibits.json
    python -m belege.pilot data/exhibits.json data/pilot.json
    python -m belege.run data/exhibits.json data/pilot.json data/results.json
    python -m belege.page data/exhibits.json data/results.json out/index.html

| Command | What it does |
|---|---|
| `extract` | reads the PDF and lists the 1,057 cited exhibits |
| `pilot` | draws a fixed random sample of 40 exhibits |
| `run` | looks for the originals of that sample and checks them; a YouTube video can take minutes |
| `page` | builds the page with all exhibits; those not checked yet are marked as such |

**4. View it.** Start a server that only your own computer can reach, then open http://127.0.0.1:8765/:

    python -m http.server 8765 --bind 127.0.0.1 --directory out

Opening `out/index.html` directly also works, but then YouTube videos are links only.

### Check all exhibits

Only the sample is checked by default. To check everything, put all numbers in the list and repeat `run` and `page`.
Expect this to take many hours:

    python -c "import json; json.dump([r['id'] for r in json.load(open('data/exhibits.json', encoding='utf-8'))], open('data/pilot.json', 'w'))"

### Help the search

There is no built-in web search. Web pages are opened only if the brief prints their address or you suggest one.
Telegram channels are read only if you name a proven account. Three optional files in `data/` do this. They are
not included here, so a first run confirms less than is possible. The rules apply to suggested links as well.

| File | Content |
|---|---|
| `candidates.json` | suggested links: `{"27.11.2026-117": ["https://..."]}` |
| `accounts.json` | Telegram accounts, with a page of the person that links to them: `{"telegram": {"Surname, First name": {"handle": "...", "proof": "https://..."}}}` |
| `corrections.json` | reading errors, corrected against the PDF: `{"<exhibit id>": {"quotes": [{"text": "...", "at": null, "page": 179}]}}` |

### Test the rules

    python -m unittest

## Limits

- No logins, no bypassing of blocks, no media downloads. `robots.txt` is respected.
- Facebook, X, Instagram and TikTok posts are listed but not searched.
- The quotes come from text recognition and can contain errors; the PDF page is authoritative.
- YouTube channels are matched by exact name and the cited day, not by a proof of who runs them.

## Privacy

The page loads nothing from other sites until you click. After a click, that site sees your IP address.
Exhibit data, results and the brief stay out of Git (`data/`, `out/`).

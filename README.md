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

Needs Python 3.11+, `requests`, `beautifulsoup4`, `pymupdf` and the `yt-dlp` program. Place the brief in `data/`.

    python -m belege.extract data/brief.pdf data/exhibits.json
    python -m belege.pilot data/exhibits.json data/pilot.json
    python -m belege.run data/exhibits.json data/pilot.json data/results.json
    python -m belege.page data/exhibits.json data/results.json out/index.html
    python -m http.server 8765 --bind 127.0.0.1 --directory out
    python -m unittest

Suggested links go into `data/candidates.json`, proven accounts into `data/accounts.json`, reading errors checked
against the PDF into `data/corrections.json`. The rules apply to suggested links as well.

## Limits

- No logins, no bypassing of blocks, no media downloads. `robots.txt` is respected.
- Facebook, X, Instagram and TikTok posts are listed but not searched.
- The quotes come from text recognition and can contain errors; the PDF page is authoritative.
- YouTube channels are matched by exact name and the cited day, not by a proof of who runs them.

## Privacy

The page loads nothing from other sites until you click. After a click, that site sees your IP address.
Exhibit data, results and the brief stay out of Git (`data/`, `out/`).

import copy
import unittest

from belege.extract import attached_quote, join_urls, parse_citation, url_variants
from belege.fetch import DAY, berlin_day, visible_day
from belege.match import decide, quote_in_captions, quote_in_text

Q = "Remigration rettet Leben und das ist ein Fakt, der nicht zu leugnen ist"
WEB = {"platform": "web", "domain": "beispiel.de", "published": "05.06.2025", "channel": None,
       "title": "Ein ganz bestimmter Artikel über die Partei", "quotes": []}
PAGE = {"url": "https://www.beispiel.de/a", "domain": "beispiel.de", "dates": ["2025-06-05"],
        "titles": ["Ein ganz bestimmter Artikel über die Partei"], "text": ""}
VID = {"platform": "youtube", "domain": "youtube.com", "published": "05.06.2025", "channel": "Kanal Eins",
       "title": None, "quotes": [{"text": Q, "at": None}]}
CUES = [(0, "guten tag"), (60, "remigration rettet leben und das ist"), (64, "ein fakt der nicht zu leugnen ist")]
CLIP = {"url": "https://youtu.be/a", "channel": "Kanal Eins", "dates": ["2025-06-05"], "titles": ["Rede"],
        "text": "", "cues": CUES}


def alter(base, **kw):
    return {**copy.deepcopy(base), **kw}


class Rejects(unittest.TestCase):
    def no(self, ex, *c):
        self.assertNotEqual(decide(ex, list(c))["status"], "confirmed")

    def test_wrong_date(self):
        self.no(WEB, alter(PAGE, dates=["2025-06-06"]))
        self.no(VID, alter(CLIP, dates=["2024-06-05"]))

    def test_missing_date(self):
        self.no(WEB, alter(PAGE, dates=[]))

    def test_wrong_source(self):
        self.no(WEB, alter(PAGE, domain="nichtbeispiel.de"))
        self.no(VID, alter(CLIP, channel="Kanal Eins Fanclub"))

    def test_wrong_title(self):
        self.no(WEB, alter(PAGE, titles=["Ein ganz anderer Artikel über die Partei"]))

    def test_title_does_not_replace_quote_for_video(self):
        self.no(alter(VID, title="Rede im Landtag von Thüringen"),
                alter(CLIP, titles=["Rede im Landtag von Thüringen"], cues=[(0, "etwas völlig anderes")]))

    def test_changed_word_in_text(self):
        self.assertFalse(quote_in_text(Q, Q.replace("nicht", "leicht")))

    def test_short_quote_proves_nothing(self):
        self.assertFalse(quote_in_text("Deutschland zuerst", "Deutschland zuerst"))
        self.assertEqual(quote_in_captions("Deutschland zuerst", [(0, "deutschland zuerst")])[0], 0)

    def test_wrong_timestamp(self):
        self.no(alter(VID, quotes=[{"text": Q, "at": "01:26:07"}]), CLIP)

    def test_two_candidates_are_ambiguous(self):
        r = decide(WEB, [PAGE, alter(PAGE, url="https://www.beispiel.de/b")])
        self.assertEqual(r["status"], "ambiguous")

    def test_conflicting_exhibit(self):
        self.no(alter(WEB, conflicts=[{}]), PAGE)

    def test_unproven_account(self):
        self.no(alter(VID, channel=None), CLIP)

    def test_undated_needs_the_exact_title(self):
        self.no(alter(WEB, published=None), alter(PAGE, titles=[PAGE["titles"][0] + " und mehr"]))
        self.no(alter(WEB, published=None, title="Über uns"), alter(PAGE, titles=["Über uns"]))

    def test_printed_address_on_other_site(self):
        self.no(alter(WEB, published=None, title="Programm"), alter(PAGE, printed=True, domain="anders.de"))

    def test_nothing_opened_is_not_called_missing(self):
        self.assertEqual(decide(WEB, [])["status"], "not_searched")

    def test_post_of_the_right_day_without_the_quote(self):
        post = alter(CLIP, account_proof="https://beispiel.de", text="Ein anderer Beitrag", cues=[])
        r = decide(alter(VID, platform="telegram", channel=None), [post])
        self.assertEqual(r["status"], "needs_check")


class Accepts(unittest.TestCase):
    def test_undated_exact_title(self):
        self.assertEqual(decide(alter(WEB, published=None), [PAGE])["status"], "confirmed")

    def test_visible_date(self):
        self.assertEqual([visible_day(x) for x in ("18. Juni 2025", "16.1.2026")], ["2025-06-18", "2026-01-16"])
        self.assertIsNone(DAY.match("18. Juni 2025 11:52"))

    def test_german_calendar_day(self):
        self.assertEqual([berlin_day(x) for x in ("2025-06-05T22:30:00Z", "2025-12-05T22:30:00Z")],
                         ["2025-06-06", "2025-12-05"])

    def test_web(self):
        self.assertEqual(decide(WEB, [PAGE])["status"], "confirmed")

    def test_video_with_timestamp(self):
        r = decide(alter(VID, quotes=[{"text": Q, "at": "00:01:05"}]), [copy.deepcopy(CLIP)])
        self.assertEqual((r["status"], r["at"]), ("confirmed", 60))

    def test_omission(self):
        self.assertTrue(quote_in_text("Remigration rettet Leben [...] der nicht zu leugnen ist", Q))
        self.assertFalse(quote_in_text("der nicht zu leugnen ist [...] Remigration rettet Leben", Q))


class Parsing(unittest.TestCase):
    def test_youtube_upload_date_wins_over_speech_date(self):
        r = parse_citation("Kirchner, Oliver: Rede vom 31.10.2025; veröffentlicht in: www.youtube.com am "
                           "01.11.2025, Kanal: „SIDAR“, abgerufen am 20.11.2025")
        self.assertEqual((r["published"], r["channel"], r["author"]), ("01.11.2025", "SIDAR", "Kirchner, Oliver"))

    def test_quote_must_touch_citation(self):
        self.assertEqual(attached_quote("„Das ist das Zitat.“ ")[0], "Das ist das Zitat.")
        self.assertIsNone(attached_quote("„Das ist das Zitat.“ Dazu schrieb er weiter. ")[0])
        self.assertEqual(attached_quote("„Das Zitat.“ (01:26:07) ")[1], "01:26:07")

    def test_broken_url(self):
        u = join_urls("in: https://x.de/afd-\nbundestag-rechts-100.html, abgerufen").split()[1].rstrip(",")
        self.assertIn("https://x.de/afd-bundestag-rechts-100.html", url_variants(u))


if __name__ == "__main__":
    unittest.main()

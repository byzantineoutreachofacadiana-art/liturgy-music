import datetime as dt
import unittest

import liturgy_email as m

LIT = [{"date": "2027-01-17", "community": c, "communityName": n, "time": t, "place": "P <1>", "day": "Sunday",
        "tone": 1, "sheet_music": "https://x/y.pdf", "music": [{"title": "Hymn", "recording": "https://x/h.mp3"}]}
       for c, n, t in (("acadiana", "Outreach", "5:00 PM"), ("st-nicholas", "St. Nicholas", "10:00 AM"))]
DAYS = {"2027-01-17": {"sets": [{"for": "Sunday", "readings": [
    {"label": "Matins Gospel", "cite": "John 1:1–2"}, {"label": "Epistle", "cite": "1 Timothy 4:9–15"}]}]}}


class Fake:
    def __init__(self, done=(), left=200, broken=()):
        self.done, self.left, self.broken, self.sent = set(done), left, set(broken), []

    def subscribers(self):
        return [{"id": "a", "first": "Ann", "email": "Ann@x.org"}, {"id": "b", "first": "", "email": "b@x.org"}]

    def emails_left(self):
        return self.left

    def already_sent(self, subject):
        return self.done

    def send(self, contact_id, subject, page):
        if contact_id in self.broken:
            raise SystemExit("Wix said 400")
        self.sent.append((contact_id, subject, page))


class Tests(unittest.TestCase):
    def test_due_five_days_before_with_catch_up(self):
        for day, want in ((11, []), (12, ["2027-01-17"]), (14, ["2027-01-17"]), (15, [])):
            self.assertEqual(m.due_dates(LIT, dt.date(2027, 1, day)), want, day)

    def test_compose_outreach_only(self):
        subject, _, page = m.compose("2027-01-17", m.apply_notes(LIT, {}), DAYS)
        self.assertEqual(subject, "Sunday \u00b7 Jan 17: readings and music")
        self.assertIn("Outreach", page)
        self.assertNotIn("St. Nicholas", page)
        self.assertIn("https://bible.usccb.org/bible/1timothy/4#62004009", page)
        self.assertIn("y.pdf", page)
        self.assertIn("P &lt;1&gt;", page)
        self.assertNotIn("Matins", page)

    def test_notes(self):
        _, _, page = m.compose("2027-01-17", m.apply_notes(LIT, {"2027-01-17": {"acadiana": {"service": "Typica"}}}), DAYS)
        self.assertIn("Typica, 5:00 PM", page)
        cancelled = m.apply_notes(LIT, {"2027-01-17": {"acadiana": {"cancelled": True}}})
        self.assertIsNone(m.compose("2027-01-17", cancelled, DAYS))

    def test_no_email_for_a_st_nicholas_only_sunday(self):
        only = [dict(x, date="2027-01-24") for x in LIT if x["community"] == "st-nicholas"]
        self.assertEqual(m.due_dates(m.apply_notes(only, {}), dt.date(2027, 1, 19)), [])

    def test_links_match_the_website(self):
        self.assertEqual(m.bible_url("Matthew 1:1").split("#")[1], "48001001")
        self.assertEqual(m.bible_url("Daniel 3:1").split("#")[1], "34003001")
        self.assertEqual(m.bible_url("Revelation 1:1").split("#")[1], "74001001")

    def test_deliver(self):
        email = ("S", "p", "<p>{{GREETING}}</p>")
        w = Fake()
        self.assertEqual(m.deliver(w, "send", email), "sent to 2")
        self.assertEqual(w.sent, [("a", "S", "<p>Good morning Ann,</p>"), ("b", "S", "<p>Good morning,</p>")])
        w = Fake(done={"a"})
        m.deliver(w, "send", email)
        self.assertEqual([x[0] for x in w.sent], ["b"])
        self.assertEqual(m.deliver(Fake(done={"a", "b"}), "send", email), "nobody left to send to")
        with self.assertRaises(SystemExit):
            m.deliver(Fake(left=1), "send", email)
        w = Fake(broken={"a"})
        with self.assertRaises(SystemExit):
            m.deliver(w, "send", email)
        self.assertEqual([x[0] for x in w.sent], ["b"])
        w = Fake()
        m.deliver(w, "test", email, "ann@x.org")
        self.assertEqual(w.sent, [("a", "[TEST] S", "<p>Good morning Ann,</p>")])
        with self.assertRaises(SystemExit):
            m.deliver(Fake(), "test", email, "stranger@x.org")

    def test_greeting_and_unsubscribe(self):
        _, _, page = m.compose("2027-01-17", m.apply_notes(LIT, {}), DAYS)
        self.assertIn("We hope to see you there.", page)
        self.assertIn("{{UNSUBSCRIBE_URL}}", page)
        self.assertIn("&lt;a", m.personalise(page, "<a href=x>"))


if __name__ == "__main__":
    unittest.main()

import datetime as dt
import unittest

import liturgy_email as m

LIT = [{"date": "2027-01-17", "community": c, "communityName": n, "time": t, "place": "P <1>", "day": "Sunday",
        "tone": 1, "sheet_music": "https://x/y.pdf", "music": [{"title": "Hymn", "recording": "https://x/h.mp3"}]}
       for c, n, t in (("acadiana", "Outreach", "5:00 PM"), ("st-nicholas", "St. Nicholas", "10:00 AM"))]
DAYS = {"2027-01-17": {"sets": [{"for": "Sunday", "readings": [
    {"label": "Matins Gospel", "cite": "John 1:1–2"}, {"label": "Epistle", "cite": "1 Timothy 4:9–15"}]}]}}


class Fake:
    def __init__(self, ids=("a", "b"), left=200, existing=None):
        self.ids, self.left, self.existing, self.calls = list(ids), left, existing, []

    def subscribers(self):
        return self.ids

    def emails_left(self):
        return self.left

    def find_campaign(self, subject):
        return self.existing

    def create(self, *a):
        self.calls.append(("create", a[0]))
        return "c1"

    def send_test(self, *a):
        self.calls.append(("test",) + a)

    def publish(self, cid, subject, ids):
        self.calls.append(("publish", cid, len(ids)))


class Tests(unittest.TestCase):
    def test_due_five_days_before_with_catch_up(self):
        for day, want in ((11, []), (12, ["2027-01-17"]), (14, ["2027-01-17"]), (15, [])):
            self.assertEqual(m.due_dates(LIT, dt.date(2027, 1, day)), want, day)

    def test_compose_outreach_only(self):
        subject, _, page = m.compose("2027-01-17", m.apply_notes(LIT, {}), DAYS)
        self.assertEqual(subject, "Sunday, January 17: readings and sheet music")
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
        email = ("S", "p", "<p>")
        w = Fake()
        self.assertEqual(m.deliver(w, "send", email), "sent to 2 subscribers")
        self.assertEqual(w.calls, [("create", "S"), ("publish", "c1", 2)])
        w = Fake(existing={"campaignId": "c0", "distributionStatus": "COMPLETED"})
        self.assertEqual(m.deliver(w, "send", email), "already sent")
        self.assertEqual(w.calls, [])
        w = Fake(existing={"campaignId": "c0", "distributionStatus": "NOT_STARTED"})
        m.deliver(w, "send", email)
        self.assertEqual(w.calls, [("publish", "c0", 2)])
        with self.assertRaises(SystemExit):
            m.deliver(Fake(left=1), "send", email)
        w = Fake()
        m.deliver(w, "test", email, "t@example.com")
        self.assertEqual(w.calls, [("create", "[TEST] S"), ("test", "c1", "t@example.com")])


if __name__ == "__main__":
    unittest.main()

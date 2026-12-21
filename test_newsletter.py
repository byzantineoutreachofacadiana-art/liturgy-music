"""Checks for newsletter.py (offline: no Wix, website or GitHub). Run: python3 -m unittest test_newsletter"""
import datetime as dt
import unittest

import newsletter

EVENTS = [
    {"id": "1", "slug": "march-21-palm-sunday", "title": "March 21: Palm Sunday", "status": "UPCOMING",
     "dateAndTimeSettings": {"startDate": "2027-03-21T22:00:00Z"}},
    {"id": "2", "slug": "old", "title": "Earlier", "status": "ENDED", "dateAndTimeSettings": {"startDate": "2027-03-07T22:00:00Z"}},
    {"id": "3", "slug": "april", "title": "April 18: Sunday of the Paralytic", "status": "UPCOMING",
     "dateAndTimeSettings": {"startDate": "2027-04-18T22:00:00Z"}},
]
FEASTS = [
    {"id": "annunciation", "title": "The Annunciation of the Theotokos", "about": "Gabriel&rsquo;s greeting.", "date": "03-25"},
    {"id": "pascha", "title": "Pascha", "about": "", "movable": 0},
    {"id": "ascension", "title": "The Ascension", "about": "", "movable": 39},
] + [{"id": f"x{i}", "title": f"Feast {i}", "about": "", "date": "09-01"} for i in range(8)]


class Draft(unittest.TestCase):
    def test_march_2027(self):
        subject, text, notes = newsletter.draft(2027, 3, EVENTS, FEASTS, None)
        self.assertEqual(subject, "Byzantine Catholic Louisiana: March 2027")
        self.assertIn("Sunday, March 21, 5:00 PM: Palm Sunday\n", text)            # date prefix dropped, Central time
        self.assertNotIn("Earlier", text)                                          # ended events left out
        self.assertNotIn("Paralytic", text)                                        # another month's event
        self.assertIn("event.html?e=march-21-palm-sunday", text)
        self.assertIn("Wednesdays at 6:00 PM: March 3, March 10, March 17.", text)  # Pascha 2027-03-28
        self.assertIn("March 1 to 27: the Great Fast.", text)                      # not broken by the Annunciation
        self.assertIn("Thursday, March 25: The Annunciation of the Theotokos\n  Gabriel’s greeting.", text)
        self.assertIn("Sunday, March 28: Pascha", text)
        self.assertIn("Friday, March 26: strict abstinence", text)
        self.assertTrue(text.startswith("Glory to Jesus Christ!"))
        self.assertEqual(notes, [])

    def test_paschal_greeting_and_missing_liturgy(self):
        subject, text, notes = newsletter.draft(2027, 5, EVENTS, FEASTS, None)
        self.assertTrue(text.startswith("Christ is risen!"))                       # May 1 is Pascha + 34
        self.assertIn("Thursday, May 6: The Ascension", text)
        self.assertIn("isn’t on the calendar yet", text)
        self.assertEqual(len(notes), 1)

    def test_fallbacks(self):
        _, text, notes = newsletter.draft(2027, 1, None, None, None)               # Wix and the website both unreachable
        self.assertIn("Theophany", text)                                           # from the lectionary instead
        self.assertEqual(len(notes), 2)

    def test_family_line(self):
        fam = {"months": {"1": {"label": "January 2027", "days": [{"day": 6, "title": "Theophany", "links": []}]}}}
        _, text, _ = newsletter.draft(2027, 1, EVENTS, FEASTS, fam)
        self.assertIn("Byzimom’s ByziKids", text)
        _, text, _ = newsletter.draft(2027, 1, EVENTS, FEASTS, None)
        self.assertNotIn("Byzimom", text)

    def test_issue(self):
        subject, text, notes = newsletter.draft(2027, 6, EVENTS, FEASTS, None)
        body = newsletter.issue_body(subject, text, notes, 2027, 6)
        self.assertIn("```text\n" + text + "\n```", body)
        self.assertIn("Check before sending", body)
        self.assertEqual(newsletter.issue_title(2027, 6), "Email draft: June 2027")
        self.assertEqual(newsletter.next_month(dt.date(2026, 12, 24)), (2027, 1))


if __name__ == "__main__":
    unittest.main()

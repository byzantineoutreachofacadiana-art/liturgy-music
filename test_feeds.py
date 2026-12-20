"""Checks for feeds.py. Run: python3 -m unittest test_feeds

The fasting rules were also compared with fastFor() in the website's site.js for every day of 2025-2028
(all 1,461 identical, December 20, 2026); the cases below pin a few of them."""
import datetime as dt
import unittest

import feeds


class Fasting(unittest.TestCase):
    def tag(self, y, m, d):
        return feeds.fasting_tag(feeds.fasting(dt.date(y, m, d)))

    def test_great_fast(self):
        self.assertEqual(self.tag(2027, 2, 8), "strict fast")      # Pure Monday (Pascha 2027-03-28)
        self.assertEqual(self.tag(2027, 2, 10), "no meat")         # a Wednesday of the Great Fast
        self.assertEqual(self.tag(2027, 3, 26), "strict fast")     # Great and Holy Friday
        self.assertEqual(self.tag(2027, 3, 21), "")                # Palm Sunday

    def test_fast_free_and_special(self):
        self.assertTrue(feeds.fasting(dt.date(2027, 3, 31))["free"])                     # Bright Week
        self.assertTrue(feeds.fasting(dt.date(2026, 12, 30))["free"])                    # Christmas season
        self.assertEqual(self.tag(2027, 9, 14), "fast and abstinence")                   # Exaltation of the Cross
        self.assertEqual(feeds.fasting(dt.date(2027, 12, 24))["special"], "the eve of the Nativity")  # a Friday
        self.assertIn("weekend", feeds.fasting(dt.date(2028, 12, 22))["special"])        # Dec 24, 2028 is a Sunday


class Calendar(unittest.TestCase):
    def test_fold_and_escape(self):
        line = "DESCRIPTION:" + feeds.esc("Saint Nicholas, Myra; “wonderworker”\n" * 6)
        folded = feeds.fold(line)
        self.assertTrue(all(len(x.encode("utf-8")) <= 75 for x in folded.split("\r\n")))
        self.assertEqual(folded.replace("\r\n ", ""), line)
        self.assertIn("\\,", line)
        self.assertIn("\;", line)
        self.assertIn("\\n", line)

    def test_church_year(self):
        events = feeds.church_year_events(dt.date(2027, 3, 26), dt.date(2027, 3, 28))
        titles = [next(x for x in e if x.startswith("SUMMARY:")) for e in events]
        self.assertEqual(titles[0], "SUMMARY:Great and Holy Friday · strict fast")
        self.assertTrue(titles[2].startswith("SUMMARY:Pascha"))

    def test_presanctified_wednesdays(self):
        events = feeds.st_nicholas_events(dt.date(2027, 1, 1))
        days = [next(x for x in e if x.startswith("DTSTART")) for e in events[1:7]]
        self.assertEqual(days[0], "DTSTART;TZID=America/Chicago:20270210T180000")  # first Wednesday of the Great Fast
        self.assertEqual(days[-1], "DTSTART;TZID=America/Chicago:20270317T180000")


if __name__ == "__main__":
    unittest.main()

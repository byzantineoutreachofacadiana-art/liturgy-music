"""Checks for family.py's reading of Byzimom's activities page. Run: python3 -m unittest test_family"""
import unittest

import family

PAGE = """<html><body>
<p>December 2026</p>
<p>4th; Feast of St. Barbara</p><p>Craft:</p>
<p><a href="https://www.byzimom.com/coffee-hour/st-barbara">Tower Vase</a></p>
<p><a href="/_files/ugd/2121a6_barbara.pdf">St. Barbara Coloring Page</a></p>
<p><a href="/_files/ugd/2121a6_barbara.pdf">St. Barbara Coloring Page</a></p>
<p>8th/9th: The Conception of St. Anna</p>
<p>10t</p><p><a href="https://drive.google.com/file/d/menas">h: St. Menas of Alexandria:</a></p>
<p>12th: St. Spyridon:</p><p><a href="https://drive.google.com/file/d/spyridon">Once Upon a Saint Stor</a></p><p>y</p>
<p>18th: St. Athanasius</p><p><a href="https://drive.google.com/file/d/ath">Once Upon a Saint: St. Athanasius</a></p>
<p><a href="https://www.byzimom.com/post/xenia">St. Xenia of Rome</a></p>
<p>Sunday of the Forefathers: Noah</p><p><a href="https://drive.google.com/file/d/noah">Coloring Page</a></p>
<p>20th: Sts Constantine &amp;</p><p><a href="https://drive.google.com/file/d/helen">Helen</a></p>
<p>25th: Feast of the Nativity</p><p><a href="https://www.byzimom.com/gift-shop">Countdown Calendar</a></p>
<p><a href="https://example.com/x.pdf">Somewhere else</a></p><p><a href="/_files/ugd/2121a6_magi.pdf">Adoration of the Magi</a></p>
<p><a href="/_files/ugd/2121a6_2020.pdf">2020</a></p>
<p><a href="https://www.byzimom.com/x">January 2027</a></p>
<p>January 1: Feast of the Circumcision of Our Lord</p><p>Feast of St. Basil the Great</p>
<p><a href="https://docs.google.com/document/d/vasilopita">Vasilopita Recipe</a></p>
<p><a href="https://drive.google.com/file/d/basil">St. Basil Coloring Page</a></p>
<p>10th: Zacchaeus Sunday (Western)</p><p><a href="https://docs.google.com/document/d/tree">Tree Craft</a></p>
<p>17th: Cheesefare Sunday (Eastern)</p><p><a href="https://docs.google.com/document/d/east">Eastern Craft</a></p>
</body></html>"""


class Reading(unittest.TestCase):
    def setUp(self):
        self.months = family.read_months(PAGE)
        self.dec = {d["day"]: d for d in self.months[12]["days"]}
        self.jan = {d["day"]: d for d in self.months[1]["days"]}

    def labels(self, d):
        return [x["label"] for x in d["links"]]

    def test_feast_links(self):
        self.assertEqual(self.dec[4]["title"], "Feast of St. Barbara")
        self.assertEqual(self.labels(self.dec[4]), ["Tower Vase", "St. Barbara Coloring Page"])  # no duplicate
        self.assertEqual(self.dec[4]["links"][1]["url"], "https://www.byzimom.com/_files/ugd/2121a6_barbara.pdf")

    def test_broken_lines(self):
        self.assertNotIn(8, self.dec)   # its only link belongs to a broken "10t" + "h: St. Menas" heading
        self.assertEqual(self.labels(self.dec[12]), ["Once Upon a Saint Story"])
        self.assertNotIn(20, self.dec)  # "Sts Constantine &" is half a heading

    def test_another_saints_link_ends_the_feast(self):
        self.assertEqual(self.labels(self.dec[18]), ["Once Upon a Saint: St. Athanasius"])
        self.assertEqual(self.labels(self.jan[1]), ["Vasilopita Recipe", "St. Basil Coloring Page"])  # Basil is named on Jan 1

    def test_only_byzimom_and_friends(self):
        self.assertEqual(self.labels(self.dec[25]), ["Adoration of the Magi"])  # no gift shop, other sites or "2020"

    def test_months_and_paschal_dates(self):
        self.assertEqual(self.months[1]["label"], "January 2027")  # a month heading written as a link
        self.assertEqual(self.jan[10]["title"], "Zacchaeus Sunday")
        self.assertTrue(self.jan[10]["movable"])
        self.assertNotIn(17, self.jan)  # dated by the Eastern Pascha


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Tests for readings.py against independent sources. Standard library only:

    python3 -m unittest test_readings -v      (or: python3 test_readings.py)

Each expected value carries the URL it was taken from. Sources:
  - Pascha dates: Wikipedia, "List of dates for Easter" (Western/Gregorian column)
  - MCI's Liturgical Calendars 2026 and 2027 (Sunday names, tones, Matins Gospels; the
    notes on the start of Luke): a separate MCI publication from the Lectionary page
    readings.py is built from
  - Dated Epistles and Gospels:
      byzantinela.com   St. Mary Byzantine Catholic Church, Van Nuys CA (Eparchy of
                        Phoenix, Ruthenian Metropolia of Pittsburgh): daily readings and
                        Sunday bulletins
      byzantinecatholicdailyreadings.substack.com   UNOFFICIAL daily readings blog
      sscyrilmethodius.org   Ss Cyril and Methodius Byzantine Catholic Church, Cary NC
                        (Eparchy of Passaic)
      oca.org/readings  Orthodox Church in America: a WEAK cross-check only (in 2025
                        Western and Orthodox Pascha coincide, so the moveable cycle
                        agrees; fixed feasts and some customs differ)
"""
import datetime as dt
import json
import re
import unittest

import readings

BLA = "https://byzantinela.com/{}/"
SUB = "https://byzantinecatholicdailyreadings.substack.com/p/{}"
OCA = "https://www.oca.org/readings/daily/{}"
MCI_CAL = "https://mci.archpitt.org/LiturgicalCalendar{}.html"


def _start(cite):
    """('mark', '15', '43') from 'Mark 15:43-16:8' (book, chapter, first verse)."""
    m = re.match(r"^((?:[1-3] )?[A-Za-z]+)\s+(\d+)(?::(\d+))?", cite.strip())
    return (m.group(1).lower(), m.group(2) if m.group(3) else "1", m.group(3) or m.group(2))


def _all(day, label):
    return [_start(r["cite"]) for s in day["sets"] for r in s["readings"] if r["label"] == label]


# ---------------------------------------------------------------- dated readings
# (date, Epistle, Gospel, source URL, note). Only book, chapter and first verse are
# compared, because sources print verse ranges slightly differently (e.g. "Mark
# 15:43-47; 16:1-8" for MCI's "Mark 15:43-16:8").
DATED = [
    # Paschal season
    ("2025-04-27", "Acts 5:12-20", "John 20:19-31", BLA.format("apr-27-2025"), "Thomas Sunday"),
    ("2025-05-04", "Acts 6:1-7", "Mark 15:43-16:8", BLA.format("may-4-2025"), "Myrrh-bearers"),
    ("2026-04-15", "Acts 4:13-22", "John 5:17-24", SUB.format("wednesday-april-15-2026"),
     "Wednesday of Thomas week (unofficial source)"),
    ("2025-05-29", "Acts 1:1-12", "Luke 24:36-53", BLA.format("may-29-2025"), "Ascension"),
    ("2025-06-08", "Acts 2:1-11", "John 7:37-52", BLA.format("june-8-2025"), "Pentecost"),
    # Matthew weeks
    ("2025-06-22", "Romans 2:10-16", "Matthew 4:18-23", OCA.format("2025/06/22"),
     "2nd Sunday after Pentecost (OCA, weak cross-check)"),
    ("2025-07-06", "Romans 6:18-23", "Matthew 8:5-13", BLA.format("july-6-2025"), "4th Sunday"),
    ("2024-07-21", "1 Corinthians 3:9-17", "Matthew 14:22-34", BLA.format("july-21-2024"), "9th Sunday"),
    ("2024-08-18", "1 Corinthians 16:13-24", "Matthew 21:33-42", BLA.format("aug-18-2024"), "13th Sunday"),
    ("2025-07-13", "Romans 10:1-10", "Matthew 8:28-9:1", OCA.format("2025/07/13"),
     "5th Sunday + Fathers of the six Councils (OCA, weak)"),
    ("2025-07-13", "Hebrews 13:7-16", "John 17:1-13", OCA.format("2025/07/13"),
     "Fathers of the first six Councils, read with the Sunday (OCA, weak)"),
    # the Lukan jump (2025: Sunday after the Exaltation = 15th Sunday, so Luke runs 2 weeks ahead)
    ("2025-09-21", "Galatians 2:16-20", "Mark 8:34-9:1", BLA.format("sept-21-2025"),
     "Sunday after the Exaltation"),
    ("2025-09-22", "Galatians 4:28-5:10", "Luke 3:19-22", BLA.format("sept-22-2025"),
     "Luke begins: Epistle of the 16th week, Gospel of the 18th"),
    ("2025-09-28", "2 Corinthians 6:1-10", "Luke 5:1-11", OCA.format("2025/09/28"),
     "16th Sunday, Gospel of the 18th (OCA, weak)"),
    ("2025-09-28", None, "Luke 5:1-11", "https://byzantinela.com/sunday-bulletin-9-28-2025/",
     "16th Sunday: the parish bulletin quotes Luke 5:11 as 'today's gospel'"),
    ("2025-10-05", "2 Corinthians 6:16-7:1", "Luke 6:31-36", BLA.format("oct-5-2025"),
     "17th Sunday, Gospel of the 19th"),
    ("2026-12-10", "Hebrews 7:1-6", "Luke 21:28-33", SUB.format("thursday-december-10-2026"),
     "no jump in 2026: Thursday of the 29th week (unofficial source)"),
    ("2026-12-06", "Colossians 1:12-18", "Luke 14:16-24", SUB.format("sunday-december-6-2026"),
     "28th Sunday (unofficial source)"),
    ("2026-12-06", "Hebrews 13:17-21", "Luke 6:17-23", SUB.format("sunday-december-6-2026"),
     "St Nicholas, read with the Sunday (unofficial source)"),
    # Forefathers and the Nativity
    ("2025-12-14", "Colossians 3:4-11", "Luke 14:16-24", BLA.format("dec-14-2025"), "Forefathers"),
    ("2024-12-22", "Hebrews 11:9-10", "Matthew 1:1-25", BLA.format("dec-22-2024"),
     "Sunday before the Nativity"),
    ("2025-12-25", "Galatians 4:4-7", "Matthew 2:1-12", BLA.format("dec-25-2025"), "Nativity"),
    ("2024-12-29", "Galatians 1:11-19", "Matthew 2:13-23", BLA.format("dec-29-2024"),
     "Sunday after the Nativity"),
    # Theophany
    ("2026-01-04", "2 Timothy 4:5-8", "Mark 1:1-8", BLA.format("jan-4-2026"), "Sunday before Theophany"),
    ("2025-01-06", "Titus 2:11-14", "Matthew 3:13-17", BLA.format("jan-6-2025"), "Theophany"),
    ("2025-01-12", "Ephesians 4:7-13", "Matthew 4:12-17", BLA.format("jan-12-2025"),
     "Sunday after Theophany"),
    # the weeks between Theophany and the Publican
    ("2025-01-19", "1 Timothy 1:15-17", "Luke 18:35-43", BLA.format("jan-19-2025"),
     "35th Sunday: the 31st Sunday's readings"),
    ("2014-01-19", None, "Luke 18:35-43",
     "https://www.sscyrilmethodius.org/2014/05/jan-19-35th-sunday-after-pentecost/",
     "35th Sunday in 2014 (same calendar as 2025)"),
    ("2025-01-26", "2 Corinthians 6:16-7:1", "Matthew 15:21-28", BLA.format("jan-26-2025"),
     "the Canaanite woman before Zacchaeus (marked uncertain)"),
    ("2025-01-20", "Hebrews 11:17-23", "Mark 9:42-10:1", BLA.format("jan-20-2025"),
     "36th week: the 31st week's readings"),
    ("2025-02-02", "1 Timothy 4:9-15", "Luke 19:1-10", BLA.format("feb-2-2025"),
     "Zacchaeus, with the Meeting"),
    ("2026-01-18", "1 Timothy 4:9-15", "Luke 19:1-10", BLA.format("jan-18-2026"), "Zacchaeus"),
    ("2026-01-20", "1 Peter 3:10-22", "Mark 12:18-27", BLA.format("jan-20-2026"),
     "33rd week: Gospel back in step with the Epistle"),
    # pre-Lenten Sundays and the Great Fast
    ("2025-02-09", "2 Timothy 3:10-15", "Luke 18:10-14", BLA.format("feb-9-2025"), "Publican"),
    ("2025-02-16", "1 Corinthians 6:12-20", "Luke 15:11-32", BLA.format("feb-16-2025"), "Prodigal Son"),
    ("2025-02-23", "1 Corinthians 8:8-9:2", "Matthew 25:31-46", BLA.format("feb-23-2025"), "Meatfare"),
    ("2025-03-02", "Romans 13:11-14:4", "Matthew 6:14-21", BLA.format("mar-2-2025"), "Cheesefare"),
    ("2026-02-22", "Hebrews 11:24-26", "John 1:43-51", BLA.format("feb-22-2026"), "Sunday of Orthodoxy"),
    ("2026-03-28", "Hebrews 12:28-13:8", "John 11:1-45", BLA.format("mar-28-2026"), "Lazarus Saturday"),
    ("2026-03-29", "Philippians 4:4-9", "John 12:1-18", BLA.format("mar-29-2026"), "Palm Sunday"),
]

# The day the Gospel of Luke begins, and the Gospel read on a given day, from the notes in
# MCI's calendars ("We begin the continuous reading of the Gospel of Saint Luke ... the
# Gospel read on September 25 is for the Eighteenth Week after Pentecost").
LUKE_NOTES = [
    # (year, Monday MCI names as the start of Luke or None where the note gives no date,
    #  date whose Gospel MCI names, the Gospel expected there)
    (2005, None, "2005-09-25", "Luke 5:1-11"),          # "Gospel read on September 25 is for the 18th week"
    (2006, "2006-09-18", "2006-09-24", "Luke 5:1-11"),
    (2007, "2007-09-17", None, None),                   # see report: MCI's note names Sept 24, a Monday
    (2009, "2009-09-21", "2009-09-27", "Luke 5:1-11"),
    (2011, None, "2011-09-25", "Luke 5:1-11"),
    (2012, "2012-09-17", None, None),                   # same note as 2007
    (2016, None, "2016-09-25", "Luke 5:1-11"),
    (2017, "2017-09-18", "2017-09-24", "Luke 5:1-11"),
    (2020, "2020-09-21", "2020-09-27", "Luke 5:1-11"),
    (2023, "2023-09-18", "2023-09-18", "Luke 3:19-22"),
    (2025, "2025-09-22", None, None),                   # "a discrepancy of two weeks"
    (2026, "2026-09-21", None, None),                   # "There is no Lucan Jump this year"
    (2027, "2027-09-20", None, None),
]

# Every Sunday in MCI's 2026 and 2027 calendars: (date, name, tone, Matins Gospel number)
MCI_2026 = [
    ("2026-01-04", "Sunday before Theophany", "5", "8"),
    ("2026-01-11", "Sunday after Theophany; Venerable Father Theodosius", "6", "9"),
    ("2026-01-18", "Thirty-second Sunday after Pentecost; Sunday of Zacchaeus", "7", "10"),
    ("2026-01-25", "Sunday of the Publican and the Pharisee; St. Gregory the Theologian", "8", "11"),
    ("2026-02-01", "Sunday of the Prodigal Son", "1", "1"),
    ("2026-02-08", "Meatfare Sunday", "2", "2"),
    ("2026-02-15", "Cheesefare Sunday", "3", "3"),
    ("2026-02-22", "First Sunday of the Great Fast (Sunday of Orthodoxy)", "4", "4"),
    ("2026-03-01", "Second Sunday of the Great Fast (St. Gregory Palamas)", "5", "5"),
    ("2026-03-08", "Third Sunday of the Great Fast (Veneration of the Holy Cross)", "6", "6"),
    ("2026-03-15", "Fourth Sunday of the Great Fast (St. John Climacus)", "7", "7"),
    ("2026-03-22", "Fifth Sunday of the Great Fast (St. Mary of Egypt)", "8", "8"),
    ("2026-03-29", "Palm (Flowery) Sunday", "*", ""),
    ("2026-04-05", "PASCHA: The Resurrection of our Lord, God and Savior, Jesus Christ", "1", ""),
    ("2026-04-12", "Thomas Sunday", "1", "1"),
    ("2026-04-19", "Sunday of the Myrrh-bearing Women", "2", "3"),
    ("2026-04-26", "Sunday of the Paralytic", "3", "4"),
    ("2026-05-03", "Sunday of the Samaritan Woman", "4", "7"),
    ("2026-05-10", "Sunday of the Man Born Blind", "5", "8"),
    ("2026-05-17", "Sunday of the Fathers of the First Nicean Council", "6", "10"),
    ("2026-05-24", "Pentecost Sunday", "*", ""),
    ("2026-05-31", "Sunday of All Saints", "8", "1"),
    ("2026-06-07", "Second Sunday after Pentecost", "1", "2"),
    ("2026-06-14", "Third Sunday after Pentecost", "2", "3"),
    ("2026-06-21", "Fourth Sunday after Pentecost", "3", "4"),
    ("2026-06-28", "Fifth Sunday after Pentecost", "4", "5"),
    ("2026-07-05", "Sixth Sunday after Pentecost, and our venerable father Athanasius of Mt. Athos", "5", "6"),
    ("2026-07-12", "Seventh Sunday after Pentecost", "6", "7"),
    ("2026-07-19", "Eighth Sunday after Pentecost; Fathers of the first six Ecumenical Councils", "7", "8"),
    ("2026-07-26", "Ninth Sunday after Pentecost", "8", "9"),
    ("2026-08-02", "Tenth Sunday after Pentecost", "1", "10"),
    ("2026-08-09", "Eleventh Sunday after Pentecost, and postfestive day of the Transfiguration; "
                   "St. Matthias the Apostle", "2", "11"),
    ("2026-08-16", "Twelfth Sunday after Pentecost, and postfestive day of the Dormition", "3", "1"),
    ("2026-08-23", "Thirteenth Sunday after Pentecost, and leave-taking of the Dormition", "4", "2"),
    ("2026-08-30", "Fourteenth Sunday after Pentecost, and postfestive day of the Beheading", "5", "3"),
    ("2026-09-06", "Fifteenth Sunday after Pentecost", "6", "4"),
    ("2026-09-13", "Sunday before the Exaltation of the Holy Cross", "7", "5"),
    ("2026-09-20", "Sunday after the Exaltation of the Holy Cross", "8", "6"),
    ("2026-09-27", "Eighteenth Sunday after Pentecost", "1", "7"),
    ("2026-10-04", "Nineteenth Sunday after Pentecost", "2", "8"),
    ("2026-10-11", "Sunday of the Fathers of the Seventh Ecumenical Council", "3", "9"),
    ("2026-10-18", "Twenty-first Sunday after Pentecost; the Holy Apostle Luke", "4", "10"),
    ("2026-10-25", "Twenty-second Sunday after Pentecost", "5", "11"),
    ("2026-11-01", "Twenty-third Sunday after Pentecost", "6", "1"),
    ("2026-11-08", "Twenty-fourth Sunday after Pentecost; Holy Archangel Michael and all the "
                   "Angelic Powers", "7", "2"),
    ("2026-11-15", "Twenty-fifth Sunday after Pentecost", "8", "3"),
    ("2026-11-22", "Twenty-sixth Sunday after Pentecost, and postfestive day of the Entrance", "1", "4"),
    ("2026-11-29", "Twenty-seventh Sunday after Pentecost", "2", "5"),
    ("2026-12-06", "Twenty-eighth Sunday after Pentecost; Holy Father Nicholas, Archbishop of Myra", "3", "6"),
    ("2026-12-13", "Second Sunday before the Nativity (Sunday of the Forefathers)", "4", "7"),
    ("2026-12-20", "Sunday before the Nativity (Sunday of the Ancestors)", "5", "8"),
    ("2026-12-27", "Sunday after Nativity; The Commemoration of the Relatives of the Lord: Saints "
                   "Joseph, James and David; the Holy Apostle and First Martyr Stephen", "6", "9"),
]
MCI_2027 = [
    ("2027-01-03", "Sunday before Theophany", "7", "10"),
    ("2027-01-10", "Sunday after Theophany", "8", "11"),
    ("2027-01-17", "Sunday of the Publican and the Pharisee", "1", "1"),
    ("2027-01-24", "Sunday of the Prodigal Son", "2", "2"),
    ("2027-01-31", "Meatfare Sunday", "3", "3"),
    ("2027-02-07", "Cheesefare Sunday", "4", "4"),
    ("2027-02-14", "First Sunday of the Great Fast (Sunday of Orthodoxy); Death of Cyril, Apostle "
                   "to the Slavs", "5", "5"),
    ("2027-02-21", "Second Sunday of the Great Fast (St. Gregory Palamas)", "6", "6"),
    ("2027-02-28", "Third Sunday of the Great Fast (Veneration of the Holy Cross)", "7", "7"),
    ("2027-03-07", "Fourth Sunday of the Great Fast (St. John Climacus)", "8", "8"),
    ("2027-03-14", "Fifth Sunday of the Great Fast", "1", "9"),
    ("2027-03-21", "Palm (Flowery) Sunday", "*", ""),
    ("2027-03-28", "PASCHA: The Resurrection of our Lord, God and Savior, Jesus Christ", "1", ""),
    ("2027-04-04", "Thomas Sunday", "1", "1"),
    ("2027-04-11", "Sunday of the Myrrh-bearing Women", "2", "3"),
    ("2027-04-18", "Sunday of the Paralytic; feast of the holy Apostle and Evangelist Mark", "3", "4"),
    ("2027-04-25", "Sunday of the Samaritan Woman", "4", "7"),
    ("2027-05-02", "Sunday of the Man Born Blind", "5", "8"),
    ("2027-05-09", "Sunday of the Fathers of the First Nicean Council", "6", "10"),
    ("2027-05-16", "Pentecost Sunday", "*", ""),
    ("2027-05-23", "Sunday of All Saints", "8", "1"),
    ("2027-05-30", "Second Sunday after Pentecost", "1", "2"),
    ("2027-06-06", "Third Sunday after Pentecost", "2", "3"),
    ("2027-06-13", "Fourth Sunday after Pentecost", "3", "4"),
    ("2027-06-20", "Fifth Sunday after Pentecost", "4", "5"),
    ("2027-06-27", "Sixth Sunday after Pentecost", "5", "6"),
    ("2027-07-04", "Seventh Sunday after Pentecost; Independence Day (in the United States)", "6", "7"),
    ("2027-07-11", "Eighth Sunday after Pentecost", "7", "8"),
    ("2027-07-18", "Ninth Sunday after Pentecost; Fathers of the first six Ecumenical Councils", "8", "9"),
    ("2027-07-25", "Tenth Sunday after Pentecost; Dormition of the Holy Anna, Mother of the Theotokos", "1", "10"),
    ("2027-08-01", "Eleventh Sunday after Pentecost; Procession of the Holy Cross", "2", "11"),
    ("2027-08-08", "Twelfth Sunday after Pentecost, and postfestive day of the Transfiguration", "3", "1"),
    ("2027-08-15", "Thirteenth Sunday after Pentecost, and Dormition of the Theotokos and "
                   "Ever-Virgin Mary", "4", "*"),
    ("2027-08-22", "Fourteenth Sunday after Pentecost, and postfestive day of the Dormition", "5", "3"),
    ("2027-08-29", "Fifteenth Sunday after Pentecost and Beheading of Saint John the Baptist", "6", "4"),
    ("2027-09-05", "Sixteenth Sunday after Pentecost", "7", "5"),
    ("2027-09-12", "Sunday before the Exaltation of the Holy Cross ; Leave-taking of the Nativity of "
                   "the Theotokos", "8", "6"),
    ("2027-09-19", "Sunday after the Exaltation of the Holy Cross", "1", "7"),
    ("2027-09-26", "Nineteenth Sunday after Pentecost; Dormition of Saint John the Theologian", "2", "8"),
    # MCI prints "Twentieth after Pentecost" (the word "Sunday" is missing on its page)
    ("2027-10-03", "Twentieth Sunday after Pentecost", "3", "9"),
    ("2027-10-10", "Twenty-first Sunday after Pentecost", "4", "10"),
    ("2027-10-17", "Sunday of the Fathers of the Seventh Ecumenical Council", "5", "11"),
    ("2027-10-24", "Twenty-third Sunday after Pentecost", "6", "1"),
    ("2027-10-31", "Twenty-fourth Sunday after Pentecost; Holy Martyr Theodore Romzha, Bishop of "
                   "Mukachevo", "7", "2"),
    ("2027-11-07", "Twenty-fifth Sunday after Pentecost", "8", "3"),
    ("2027-11-14", "Twenty-sixth Sunday after Pentecost; Holy Apostle Philip", "1", "4"),
    ("2027-11-21", "Twenty-seventh Sunday after Pentecost; Entrance of the Mother of God into the "
                   "Temple", "2", "*"),
    ("2027-11-28", "Twenty-eighth Sunday after Pentecost", "3", "6"),
    ("2027-12-05", "Twenty-ninth Sunday after Pentecost; Venerable Father Sabbas the Sanctified", "4", "7"),
    ("2027-12-12", "Second Sunday before the Nativity (Sunday of the Forefathers); Mother of God of "
                   "Guadalupe", "5", "8"),
    ("2027-12-19", "Sunday before the Nativity (Sunday of the Ancestors)", "6", "9"),
    ("2027-12-26", "Sunday after Nativity; The Commemoration of the Relatives of the Lord: Saints "
                   "Joseph, James and David", "7", "10"),
]

_NUM_WORDS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6,
              "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10, "eleventh": 11,
              "twelfth": 12, "thirteenth": 13, "fourteenth": 14, "fifteenth": 15,
              "sixteenth": 16, "seventeenth": 17, "eighteenth": 18, "nineteenth": 19,
              "twentieth": 20}


def _norm_name(s):
    """Compare names loosely: 'Twenty-eighth' = '28th', articles and punctuation ignored."""
    s = s.lower()
    s = re.sub(r"\b(twenty|thirty)-(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)\b",
               lambda m: str({"twenty": 20, "thirty": 30}[m.group(1)] + _NUM_WORDS[m.group(2)]), s)
    for w, n in sorted(_NUM_WORDS.items(), key=lambda x: -len(x[0])):
        s = re.sub(rf"\b{w}\b", str(n), s)
    s = re.sub(r"(\d+)(st|nd|rd|th)\b", r"\1", s)
    s = re.sub(r"\b(the|of|and|a)\b", " ", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return " ".join(s.split())


def _primary(name):
    """MCI's own designation of the Sunday: the part before '; ' or ', and ...'."""
    return re.split(r"\s*;\s*|,\s+and\s+|\s+and\s+(?=postfestive|leave-taking|beheading|dormition)", name)[0]


class TestPascha(unittest.TestCase):
    # https://en.wikipedia.org/wiki/List_of_dates_for_Easter (Western dates)
    def test_pascha_2025_2030(self):
        expected = {2025: "2025-04-20", 2026: "2026-04-05", 2027: "2027-03-28",
                    2028: "2028-04-16", 2029: "2029-04-01", 2030: "2030-04-21"}
        for y, d in expected.items():
            self.assertEqual(readings.pascha(y).isoformat(), d, y)

    def test_publican_and_palm_2027(self):
        # MCI calendar 2027 (https://mci.archpitt.org/LiturgicalCalendar2027.html)
        self.assertEqual(readings.readings_for("2027-01-17")["day"],
                         "Sunday of the Publican and the Pharisee")
        self.assertTrue(readings.readings_for("2027-03-21")["day"].startswith("Palm"))


class TestMCICalendarSundays(unittest.TestCase):
    """Every Sunday of MCI's calendar: our day (or feast) name, tone and Matins Gospel."""

    def check(self, rows, year):
        for date, name, tone, eothinon in rows:
            with self.subTest(date=date, source=MCI_CAL.format(year)):
                r = readings.readings_for(date)
                ours = _norm_name(r["day"] or "")
                theirs = _norm_name(_primary(name))
                feast = _norm_name(r["feast"] or "")
                self.assertTrue(theirs in ours or ours in theirs or (feast and theirs in feast),
                                f"MCI: {name!r} / ours: {r['day']!r}, feast {r['feast']!r}")
                self.assertEqual(str(r["tone"]) if r["tone"] else "*", tone)
                eo = [x.get("eothinon") for s in r["sets"] for x in s["readings"]
                      if x["label"] == "Matins Gospel" and x.get("eothinon")]
                if eothinon in ("", "*"):
                    self.assertEqual(eo, [], "no Resurrectional Matins Gospel expected")
                else:
                    self.assertEqual(eo[:1], [int(eothinon)])

    def test_2026(self):
        self.check(MCI_2026, 2026)

    def test_2027(self):
        self.check(MCI_2027, 2027)


class TestLukanJump(unittest.TestCase):
    """MCI's calendars state where Luke begins each year and which Gospel is read."""

    def test_luke_start_and_gospel(self):
        for year, start, date, gospel in LUKE_NOTES:
            with self.subTest(year=year, source=MCI_CAL.format(year)):
                if start:
                    self.assertEqual(readings._Cycle(year).luke_start.isoformat(), start)
                if date:
                    self.assertIn(_start(gospel), _all(readings.readings_for(date), "Gospel"))

    def test_two_week_discrepancy_2025(self):
        # MCI 2025: "there is a discrepency of two weeks between the Epistle and Gospel"
        c = readings._Cycle(2025)
        self.assertEqual(c.offset, 2)
        self.assertEqual(readings._Cycle(2026).offset, 0)

    def test_epistles_not_affected(self):
        # 2025-10-05: Epistle of the 17th Sunday, Gospel of the 19th (byzantinela, OCA)
        r = readings.readings_for("2025-10-05")
        self.assertIn(_start("2 Corinthians 6:16-7:1"), _all(r, "Epistle"))
        self.assertIn(_start("Luke 6:31-36"), _all(r, "Gospel"))


class TestDatedReadings(unittest.TestCase):
    def test_dated(self):
        self.assertGreaterEqual(len(DATED), 15)
        for date, epistle, gospel, url, what in DATED:
            with self.subTest(date=date, what=what, source=url):
                r = readings.readings_for(date)
                if epistle:
                    self.assertIn(_start(epistle), _all(r, "Epistle"), r["sets"])
                if gospel:
                    self.assertIn(_start(gospel), _all(r, "Gospel"), r["sets"])

    def test_canaanite_sunday_is_flagged(self):
        # matches the parish, but the rule is not documented by MCI: must stay flagged
        self.assertTrue(readings.readings_for("2025-01-26")["uncertain"])


class TestShape(unittest.TestCase):
    def test_december_6_2026(self):
        r = readings.readings_for("2026-12-06")
        self.assertEqual(r["day"], "28th Sunday after Pentecost")
        self.assertEqual(r["sets"][0]["for"], "Sunday")
        self.assertEqual([x["cite"] for x in r["sets"][0]["readings"] if x["label"] == "Epistle"],
                         ["Colossians 1:12\u201318"])
        self.assertIn("Nicholas", r["sets"][1]["for"])
        self.assertIn("in addition", r["sets"][1]["relation"])
        self.assertTrue(r["menaion_url"].endswith("/menaion/12-06.html"))
        self.assertTrue(any("Nicholas" in s["name"].title() for s in r["saints"]))
        self.assertFalse(r["uncertain"])

    def test_great_feast_replaces(self):
        r = readings.readings_for("2026-12-25")
        self.assertEqual(r["sets"][0]["relation"], readings.REPLACES)
        self.assertNotIn(_start("James 2:1-13"), _all(r, "Epistle"))

    def test_lenten_weekday(self):
        r = readings.readings_for("2027-02-09")       # Tuesday, 1st week of the Great Fast
        self.assertTrue(r["lenten_weekday"])
        self.assertEqual(_all(r, "Epistle"), [])
        self.assertTrue(any(x["label"] == "Sixth Hour reading" for s in r["sets"] for x in s["readings"]))

    def test_every_day_of_2026_2027(self):
        keys = {"date", "day", "feast", "sets", "lenten_weekday", "notes", "uncertain",
                "saints", "menaion_url"}
        for r in readings.days("2026-01-01", 730):
            self.assertTrue(keys <= set(r), r["date"])
            json.dumps(r)
            self.assertTrue(r["day"], r["date"])
            for s in r["sets"]:
                for x in s["readings"]:
                    self.assertTrue({"label", "cite", "book", "section", "verses"} <= set(x))
            if r["uncertain"]:
                self.assertTrue(r["notes"], f"{r['date']}: uncertain without a note")

    def test_lectionary_source(self):
        self.assertEqual(readings._data()["source"], "https://mci.archpitt.org/Lectionary.html")


if __name__ == "__main__":
    unittest.main()

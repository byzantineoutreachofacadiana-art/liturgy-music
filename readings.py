#!/usr/bin/env python3
"""Daily Scripture readings for the Byzantine Catholic (Ruthenian) Metropolitan Church
of Pittsburgh, computed from lectionary.json (MCI's lectionary, built by
build_lectionary.py).

    readings_for(date) -> dict      one day ('YYYY-MM-DD' or datetime.date)
    days(start, n)     -> list      n consecutive days

    python3 readings.py 2026-12-06 -n 7         # print a week
    python3 readings.py 2026-12-06 --json

Calendar: Gregorian dates for fixed feasts; Pascha on the Western (Gregorian) date.

Each rule cites its source. Where a rule is not clearly documented for the Ruthenian
Church the day (and the reading set concerned) is marked "uncertain": true with a note
saying what to confirm. Sources:
  [MCI-L]   MCI Lectionary            https://mci.archpitt.org/Lectionary.html
  [MCI-M]   MCI Menaion pages         https://mci.archpitt.org/menaion/MM-DD.html
  [MCI-C]   MCI Liturgical Calendars  https://mci.archpitt.org/LiturgicalCalendar{year}.html
            (2005-2027: their notes on the Lucan jump, their Sunday names, tones and
            Matins Gospels)
  [MCI-DL]  MCI, "The Divine Liturgy: The Readings"
            https://mci.archpitt.org/liturgy/Divine_Liturgy_Readings.html
            ("there may be two apostolic readings assigned to a particular day; when this
            happens, one reading may be chosen, or both readings may be chanted")
  [USP]     "The Lukan Jump", from the desk manual of the Moscow Patriarchate, at
            https://www.orthodox.net/ustav/lukan-jump.html
  [NKS]     Nastol'naya kniga svyashchennosluzhitelya, part VII, "The yearly cycle of
            Gospel readings" (Moscow Patriarchate), at
            https://azbyka.ru/otechnik/Pravoslavnoe_Bogosluzhenie/nastolnaja-kniga-svjashennosluzhitelja/12
  [BLA]     Daily readings posted by St. Mary Byzantine Catholic Church, Van Nuys (Eparchy
            of Phoenix, Pittsburgh Metropolia), https://byzantinela.com/ - evidence of
            current Ruthenian parish practice, not a rule book.
"""
import copy
import datetime as dt
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(HERE, "lectionary.json")
_DATA = None

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

REPLACES = "replaces the day's readings"
IN_ADDITION = ("in addition to the day's readings (MCI: one may be chosen, or both read)")
AFTER_SUNDAY = "read after the Sunday's readings (MCI Menaion: 'Of Sunday, and then for the Fathers')"
OPTIONAL = "optional: only where this saint is celebrated (MCI Menaion: 'Also on this day')"

# Great feasts of the Lord on fixed dates: on a Sunday their readings replace the
# Sunday's, and MCI's calendars show no Resurrectional Matins Gospel [MCI-C].
LORDS_FEASTS = {"09-14", "12-25", "01-06", "08-06"}
# the other Twelve Great Feasts on fixed dates (the Theotokos, and the Meeting)
TWELVE_OTHER = {"09-08", "11-21", "02-02", "03-25", "08-15"}
# Days of the festal cycle whose readings replace the day's when they fall on a weekday:
# MCI marks them "Great feast" in its Menaion index [MCI-M index] (the Twelve Great
# Feasts plus the Circumcision, the Nativity of the Forerunner, Ss Peter and Paul, the
# Beheading and the Protection), and the eves of the Nativity and Theophany.
RANK_ORDER = ["great feast", "vigil", "polyeleos", "great doxology", "six stichera"]


def _data():
    global _DATA
    if _DATA is None:
        with open(DATA_PATH, encoding="utf-8") as f:
            _DATA = json.load(f)
    return _DATA


# ------------------------------------------------------------------ calendar arithmetic
def pascha(year):
    """Western (Gregorian) Easter: the anonymous Gregorian computus (Meeus/Jones/Butcher).
    The Metropolia keeps the Gregorian calendar and the Western Paschalion (MCI, "The
    Typikon", https://mci.archpitt.org/liturgy/typikon.html)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return dt.date(year, month, day + 1)


def _as_date(d):
    if isinstance(d, dt.datetime):
        return d.date()
    if isinstance(d, dt.date):
        return d
    return dt.date.fromisoformat(str(d))


def _weekday_between(year, m1, d1, m2, d2, weekday=6):
    """The date with the given weekday (6 = Sunday) between two dates of one year."""
    day, end = dt.date(year, m1, d1), dt.date(year, m2, d2)
    while day <= end:
        if day.weekday() == weekday:
            return day
        day += dt.timedelta(days=1)
    return None


def ordinal(n):
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf}"


DAY = dt.timedelta(days=1)


class _Cycle:
    """The stretch from one Pentecost to the next year's Sunday of the Publican."""

    def __init__(self, year):
        self.pascha = pascha(year)
        self.pentecost = self.pascha + 49 * DAY
        self.all_saints = self.pentecost + 7 * DAY
        self.publican = pascha(year + 1) - 70 * DAY
        # Sunday after the Exaltation: the Sunday of Sept 15-21 [MCI-L festal cycle]
        self.sun_after_exaltation = _weekday_between(year, 9, 15, 9, 21)
        # its number among the Sundays after Pentecost (14 to 19)
        self.k = (self.sun_after_exaltation - self.pentecost).days // 7
        # Luke begins on the Monday after the Sunday after the Exaltation with the Gospel
        # of the 18th week, whatever was read before; the Epistles keep the Pentecost
        # count [USP]. MCI's calendars give the same start date every year (e.g. 2025:
        # Luke begins Sept 22, "a discrepancy of two weeks between the Epistle and
        # Gospel readings"; 2026: Sept 21, "There is no Lucan Jump this year") [MCI-C].
        self.luke_start = self.sun_after_exaltation + DAY
        self.offset = 17 - self.k              # Gospel week minus Epistle week
        # MCI's table has 33 weeks between Pentecost and the Publican [MCI-L]
        self.n_weeks = (self.publican - self.pentecost).days // 7
        self.gap = self.n_weeks - 33           # extra weeks to fill (0 to 5)
        self.sun_after_theophany = _weekday_between(self.publican.year, 1, 7, 1, 13)


def _cycle_for(d):
    """The _Cycle whose weeks after Pentecost contain d, or None."""
    c = _Cycle(d.year)
    if d > c.pentecost:
        return c
    prev = _Cycle(d.year - 1)
    return prev if prev.pentecost < d < prev.publican else None


# ------------------------------------------------------------------ lectionary access
def _entry(*path):
    o = _data()
    for p in path:
        o = o[p]
    return o


KEEP = ("label", "cite", "book", "section", "verses", "composite", "alternatives", "eothinon")


def _clean(readings):
    return [{k: v for k, v in r.items() if k in KEEP} for r in readings]


def _pick(entry, labels, index=0):
    return _clean([r for r in entry["sets"][index]["readings"] if r["label"] in labels])


def _week(week, dow):
    return _entry("moveable", "after_pentecost", str(week), dow)


def _eothina():
    """The eleven Resurrectional Matins Gospels: MCI's table gives the 1st-11th on the
    1st-11th Sundays after Pentecost [MCI-L]."""
    out = {}
    for w in range(1, 12):
        for r in _week(w, "sunday")["sets"][0]["readings"]:
            if r["label"] == "Matins Gospel" and r.get("eothinon"):
                out[r["eothinon"]] = r
    return out


def _resurrectional_matins_gospel(d):
    """The 11 Matins Gospels are read in turn from All Saints Sunday (the 1st) [MCI-L],
    through the pre-Lenten Sundays to the 5th Sunday of the Great Fast; MCI's calendars
    list the same numbers for every Sunday [MCI-C]."""
    all_saints = pascha(d.year) + 56 * DAY
    if d < all_saints:
        all_saints = pascha(d.year - 1) + 56 * DAY
    num = (d - all_saints).days // 7 % 11 + 1
    return _clean([_eothina()[num]])


def _tone(d):
    """Tone of the week for a Sunday: Thomas Sunday is Tone 1, then one tone per week
    through the 5th Sunday of the Great Fast [MCI-C lists every Sunday's tone]. None on
    Palm Sunday, Pascha and Pentecost."""
    if d.weekday() != 6:
        return None
    p = pascha(d.year)
    if d == p:
        return 1                                   # MCI's 2026 calendar: Pascha, Tone 1
    if d in (p - 7 * DAY, p + 49 * DAY):
        return None
    thomas = p + 7 * DAY
    if d < thomas:
        thomas = pascha(d.year - 1) + 7 * DAY
    return (d - thomas).days // 7 % 8 + 1


# ------------------------------------------------------------------ the weeks after Pentecost
def _otstupka_sunday(sunday, c):
    """Readings for a free Sunday between the Sunday after Theophany and the Publican:
    counting back from the Publican, the 32nd (Zacchaeus), the 17th (the Canaanite
    woman), the 31st, the 30th Sunday of MCI's table [NKS: "the zachala of the 30th,
    31st, 17th and 32nd Sundays"; BLA 2025: Jan 19 = 31st, Jan 26 = 17th, Feb 2 = 32nd].
    At most four such Sundays occur."""
    if sunday.weekday() != 6 or not (c.sun_after_theophany < sunday < c.publican):
        return None
    n = (c.publican - sunday).days // 7
    return [32, 17, 31, 30][n - 1] if n <= 4 else None


def _after_pentecost_slot(d, c):
    """Which week of MCI's table gives the Epistle and which the Gospel on d.
    Returns dict(week, epistle, gospel, notes, uncertain)."""
    week = ((d - c.pentecost).days - 1) // 7 + 1   # MCI: week N = Mon-Sat, then Sunday N
    dow = WEEKDAYS[d.weekday()]
    ep = gos = week
    notes, uncertain = [], False

    # The Lukan jump [USP; MCI-C]
    if d >= c.luke_start:
        gos = week + c.offset
    elif week > 17:
        # Matthew and Mark have run out before Luke may begin: earlier Gospels are
        # repeated ("turn back to the selections of Matthew already read") [USP]. Which
        # ones is not settled (the 17th week, or the 16th and 17th [NKS;
        # https://bogaiskov.ru/gospel-reading-arithmetic/]); MCI gives no rule.
        gos = 17 - ((c.luke_start - d).days - 1) // 7
        uncertain = True
        notes.append(f"Matthew and Mark have run out before Luke begins on "
                     f"{c.luke_start.isoformat()}: the Gospel shown repeats the "
                     f"{ordinal(gos)} week (usual Slavic practice). MCI gives no rule; "
                     f"confirm with the parish.")

    # The weeks before the Publican. MCI's table ends with the 33rd week (Mon-Sat) right
    # before the Publican, and MCI's calendars call the Sunday before the Publican the
    # Sunday of Zacchaeus (the 32nd) [MCI-L; MCI-C]. When the forward count reaches the
    # 33rd week, the remaining weeks are numbered back from the Publican (the week before
    # it is the 33rd, the one before the 32nd, ...), repeating earlier weeks - the
    # "Theophany otstupka" [NKS: "for a gap of three weeks, the readings of the 33rd,
    # 32nd and 31st weeks"]. Epistle and Gospel are then read as a pair of the same
    # week, as the parish did in Dec 2024 - Feb 2025 and Jan 2026 [BLA].
    switch = 33 - max(c.offset, 0)
    if dow != "sunday" and week >= switch:
        back = week - c.gap
        if dow == "saturday":
            s = _otstupka_sunday(d + DAY, c)
            if s is not None:
                back = s                           # a Saturday goes with its Sunday [BLA 2025]
        if (ep, gos) != (back, back):
            # Certain only where no other reading is possible: after the Sunday after
            # Theophany, with the forward counts past the table (or equal to this one).
            # Elsewhere (the weeks around Theophany) parishes and sources differ.
            after_theophany = d > c.sun_after_theophany
            documented = (after_theophany and not (dow == "saturday" and back == 17)
                          and ep in (back,) + tuple(range(34, 60))
                          and gos in (back,) + tuple(range(34, 60)))
            notes.append(
                f"{ordinal(week)} week after Pentecost: the readings of the {ordinal(back)} "
                f"week are read, counting back from the Sunday of the Publican (MCI's table "
                f"has 33 weeks)." + ("" if documented else
                " Which earlier week is repeated is not documented by MCI; this follows "
                "Slavic practice [NKS] as a Ruthenian parish kept it in 2025-2026. Confirm "
                "with the parish."))
            uncertain = uncertain or not documented
        ep = gos = back
    elif dow == "sunday":
        s = _otstupka_sunday(d, c)
        if s is not None:
            if s == 17:
                uncertain = True
                notes.append(
                    "Sunday before Zacchaeus in a year with extra weeks: the Gospel of the "
                    "Canaanite woman (17th Sunday) is read before Zacchaeus [NKS; Ruthenian "
                    "parish practice 2023 and 2025]. The Epistle shown is the 17th Sunday's "
                    "(the parish's 2025 choice; in 2023 it read the 31st Sunday's). Confirm "
                    "with the parish.")
            elif s != week:
                notes.append(
                    f"{ordinal(week)} Sunday after Pentecost: the readings of the "
                    f"{ordinal(s)} Sunday are read, counting back from the Publican"
                    + (" - the Sunday before the Publican is the Sunday of Zacchaeus "
                       "[MCI-C; NKS]." if s == 32 else
                       " [NKS: 'the 30th, 31st, 17th and 32nd Sundays'; Ruthenian parish "
                       "practice 2025]."))
            ep = gos = s
    limit = 32 if dow == "sunday" else 33
    if ep > limit or gos > limit:
        uncertain = True
        notes.append("This day is past the end of MCI's table and no rule covers it.")
    return {"week": week, "epistle": ep, "gospel": gos, "notes": notes, "uncertain": uncertain}


# ------------------------------------------------------------------ naming
PASCHAL_SUNDAYS = {
    1: "Pascha: The Resurrection of Our Lord, God and Savior Jesus Christ",
    2: "Thomas Sunday",
    3: "Sunday of the Myrrh-bearing Women",
    4: "Sunday of the Paralytic",
    5: "Sunday of the Samaritan Woman",
    6: "Sunday of the Man Born Blind",
    7: "Sunday of the Fathers of the First Nicean Council",
    8: "Pentecost Sunday",
}
LENT_SUNDAYS = {
    1: "First Sunday of the Great Fast (Sunday of Orthodoxy)",
    2: "Second Sunday of the Great Fast (St. Gregory Palamas)",
    3: "Third Sunday of the Great Fast (Veneration of the Holy Cross)",
    4: "Fourth Sunday of the Great Fast (St. John Climacus)",
    5: "Fifth Sunday of the Great Fast (St. Mary of Egypt)",
}
TRIODION_SUNDAYS = {
    "publican": "Sunday of the Publican and the Pharisee",
    "prodigal": "Sunday of the Prodigal Son",
    "meatfare": "Meatfare Sunday (Sunday of the Last Judgment)",
    "cheesefare": "Cheesefare Sunday (Sunday of Forgiveness)",
}
HOLY_WEEK = {-8: "lazarus_saturday", -7: "palm_sunday", -6: "great_monday",
             -5: "great_tuesday", -4: "great_wednesday", -3: "great_thursday",
             -2: "great_friday", -1: "great_saturday"}
# names as MCI's calendars give them [MCI-C]
RELATIVE_NAMES = {
    "sunday_before_the_exaltation_of_the_cross": "Sunday before the Exaltation of the Holy Cross",
    "sunday_after_the_exaltation_of_the_cross": "Sunday after the Exaltation of the Holy Cross",
    "saturday_before_the_exaltation_of_the_cross": "Saturday before the Exaltation of the Holy Cross",
    "saturday_after_the_exaltation_of_the_cross": "Saturday after the Exaltation of the Holy Cross",
    "sunday_of_the_fathers_of_the_7th_ecumenical_council":
        "Sunday of the Fathers of the Seventh Ecumenical Council",
    "sunday_of_the_fathers_of_the_6_ecumenical_councils":
        "Fathers of the First Six Ecumenical Councils",
    "sunday_of_the_holy_forefathers": "Second Sunday before the Nativity (Sunday of the Forefathers)",
    "saturday_before_the_nativity_of_the_lord": "Saturday before the Nativity",
    "sunday_before_the_nativity_the_holy_fathers": "Sunday before the Nativity (Sunday of the Ancestors)",
    "saturday_after_the_nativity_of_the_lord": "Saturday after the Nativity",
    "sunday_after_the_nativity_of_the_lord": "Sunday after the Nativity",
    "saturday_before_theophany": "Saturday before Theophany",
    "sunday_before_theophany": "Sunday before Theophany",
    "saturday_after_theophany": "Saturday after Theophany",
    "sunday_after_theophany": "Sunday after Theophany",
}
# Read together with the Sunday, the Sunday first [MCI-M 07-13-19.html, 10-11-17.html].
# All other relative days replace the day's readings: MCI lists them with their own
# readings [MCI-L], its calendars name those Sundays without a Pentecost count [MCI-C],
# and the Typikon omits the ordinary readings on them [NKS].
WITH_SUNDAY = {"sunday_of_the_fathers_of_the_7th_ecumenical_council",
               "sunday_of_the_fathers_of_the_6_ecumenical_councils"}


def _relative_keys(d):
    mmdd, dow = d.strftime("%m-%d"), WEEKDAYS[d.weekday()]
    return [k for k, e in _data()["festal"]["relative"].items()
            if e["rule"]["weekday"] == dow and e["rule"]["from"] <= mmdd <= e["rule"]["to"]]


def _display(name):
    return re.sub(r"\s*\((?:c\. ?)?\d[^)]*\)\s*$", "", name or "").strip()


def _norm(r):
    return (r["book"], re.sub(r"(?<=\d)[ab]\b", "", r.get("verses") or "").replace(";", ","))


def _short(s):
    return "; ".join(r["cite"] for r in s["readings"] if r["label"] in ("Epistle", "Gospel")) or "none"


# ------------------------------------------------------------------ one day
class _Day:
    def __init__(self, d):
        self.date = d
        self.dow = WEEKDAYS[d.weekday()]
        self.name = None
        self.feast = None
        self.sets = []
        self.notes = []
        self.uncertain = False
        self.lenten_weekday = False
        self.period = None
        self.special = False       # Holy Week, Bright Week, other great moveable days
        self.keys = []

    def add(self, who, readings, relation, source, uncertain=False, notes=None, at=None):
        s = {"for": who, "relation": relation, "readings": readings, "source": source}
        if notes:
            s["notes"] = list(notes)
        if uncertain:
            s["uncertain"] = True
        if at is None:
            self.sets.append(s)
        else:
            self.sets.insert(at, s)
        return s

    def flag(self, note):
        self.uncertain = True
        self.note(note)

    def note(self, note):
        if note not in self.notes:
            self.notes.append(note)

    def day_set(self):
        return next((s for s in self.sets if s["relation"] == "day"), None)

    def listed(self, readings):
        have = {_norm(r) for s in self.sets for r in s["readings"]}
        lit = [r for r in readings if r["label"] in ("Epistle", "Gospel")]
        return bool(lit) and all(_norm(r) in have for r in lit)


def _moveable(day):
    """The moveable cycle: Triodion, Pentecostarion, or the weeks after Pentecost."""
    d, dow = day.date, day.dow
    p = pascha(d.year)
    off = (d - p).days
    who = "Sunday" if dow == "sunday" else "the day"

    # ---- Pascha (0) to Pentecost (49) [MCI-L part I]
    if 0 <= off <= 49:
        week = off // 7 + 1
        e = _entry("moveable", "paschal", str(week), dow)
        key = f"paschal/{week}/{dow}"
        if dow == "sunday":
            day.name = PASCHAL_SUNDAYS[week]
        elif week == 1:
            day.name = f"Bright {dow.capitalize()}"
        elif off == 39:
            day.name = "Ascension of the Lord"
        else:
            day.name = f"{dow.capitalize()} of the {ordinal(week)} week of Pascha"
            if e.get("name"):
                day.name += f": {e['name']}"
        day.period = "paschal"
        day.special = off <= 7 or off in (24, 39, 49)
        for i, s in enumerate(e["sets"]):
            day.add(who if i == 0 else s["for"], _clean(s["readings"]),
                    "day" if i == 0 else "in addition (MCI lists both)", key)
        for n in e.get("notes", []):
            day.note(n)
        day.keys.append(key)
        return

    # ---- Holy Week: Lazarus Saturday (-8) to Great Saturday (-1) [MCI-L part III c]
    if -8 <= off < 0:
        k = HOLY_WEEK[off]
        e = _entry("moveable", "holy_week", k)
        day.name = "Palm (Flowery) Sunday" if k == "palm_sunday" else e.get("name")
        day.period, day.special = "holy_week", True
        if k in ("great_monday", "great_tuesday", "great_wednesday"):
            day.lenten_weekday = True
            day.note("Presanctified Liturgy (no Epistle); the Gospels of the Hours and of the "
                     "Presanctified Liturgy are listed [MCI-L].")
        day.add(who, _clean(e["sets"][0]["readings"]), "day", f"holy_week/{k}")
        for n in e.get("notes", []):
            day.note(n)
        day.keys.append(f"holy_week/{k}")
        return

    # ---- the Great Fast, weeks 1-6: Clean Monday (-48) to Friday before Lazarus (-9)
    if -48 <= off < -8:
        week = (off + 48) // 7 + 1
        e = _entry("moveable", "great_fast", str(week), dow)
        key = f"great_fast/{week}/{dow}"
        day.period = "great_fast"
        if dow == "sunday":
            day.name = LENT_SUNDAYS[week]
        elif dow == "saturday":
            day.name = e.get("name") or f"{ordinal(week)} Saturday of the Great Fast"
        else:
            day.name = (f"{dow.capitalize()} of the {ordinal(week)} week of the Great Fast"
                        + (" (Clean Monday)" if off == -48 else ""))
            day.lenten_weekday = True
            day.note("Weekday of the Great Fast: no Divine Liturgy. The Old Testament is read "
                     "at the Sixth Hour and at Vespers; on Wednesdays and Fridays the Liturgy "
                     "of the Presanctified Gifts is usually celebrated with the Vespers "
                     "readings [MCI-L; MCI-C].")
        for i, s in enumerate(e["sets"]):
            day.add(who if i == 0 else s["for"], _clean(s["readings"]),
                    "day" if i == 0 else "in addition (MCI lists both)", key)
        day.keys.append(key)
        return

    # ---- pre-Lenten weeks: Publican (-70) to Cheesefare Sunday (-49) [MCI-L part III a]
    if -70 <= off < -48:
        wk = ["publican", "prodigal", "meatfare", "cheesefare"][(off + 70) // 7]
        e = _entry("moveable", "triodion", wk, dow)
        key = f"triodion/{wk}/{dow}"
        day.period = "triodion"
        if dow == "sunday":
            day.name = TRIODION_SUNDAYS[wk]
        elif e.get("name"):
            day.name = e["name"]
        else:
            day.name = f"{dow.capitalize()} after the {TRIODION_SUNDAYS[wk].split(' (')[0]}"
        if wk == "meatfare" and dow in ("wednesday", "friday"):
            day.lenten_weekday = True
            day.note("Cheesefare Wednesday/Friday: no Divine Liturgy; Old Testament readings "
                     "at the Sixth Hour and Vespers [MCI-L].")
        for i, s in enumerate(e["sets"]):
            day.add(who if i == 0 else s["for"], _clean(s["readings"]),
                    "day" if i == 0 else "in addition (MCI lists both)", key)
        for n in e.get("notes", []):
            day.note(n)
        day.keys.append(key)
        return

    # ---- the weeks after Pentecost [MCI-L part II]
    c = _cycle_for(d)
    slot = _after_pentecost_slot(d, c)
    week, ew, gw = slot["week"], slot["epistle"], slot["gospel"]
    day.period = "after_pentecost"
    if dow == "sunday":
        day.name = "Sunday of All Saints" if week == 1 else f"{ordinal(week)} Sunday after Pentecost"
        if d == c.publican - 7 * DAY and gw == 32:
            day.name += " (Sunday of Zacchaeus)"
    else:
        day.name = f"{dow.capitalize()} of the {ordinal(week)} week after Pentecost"
    readings = []
    if dow == "sunday":
        readings += _resurrectional_matins_gospel(d)
        if week == 1:
            readings += _pick(_week(1, "sunday"), ("Vespers reading",))
    limit = 32 if dow == "sunday" else 33
    if 1 <= ew <= limit:
        readings += _pick(_week(ew, dow), ("Epistle",))
    if 1 <= gw <= limit:
        readings += _pick(_week(gw, dow), ("Gospel",))
    if ew != gw:
        slot["notes"].insert(0, f"Epistle of the {ordinal(ew)} week, Gospel of the "
                                f"{ordinal(gw)} week (the Lukan jump: Luke began on "
                                f"{c.luke_start.isoformat()}).")
    if dow == "sunday" and gw == 28 and 1 <= gw <= limit:
        forefathers = _weekday_between(d.year, 12, 11, 12, 17)
        if forefathers and d < forefathers:
            slot["notes"].append(
                f"Luke 14:16-24 is read again on the Sunday of the Forefathers "
                f"({forefathers.isoformat()}); MCI's table gives it here as well. (A Ruthenian "
                f"parish read another Sunday's Gospel here in 2022-2023 but repeated Luke "
                f"14:16-24 in 2024-2026.)")
    key = (f"after_pentecost/{ew}/{dow}" if ew == gw else
           f"after_pentecost/{ew}/{dow} (Epistle) + after_pentecost/{gw}/{dow} (Gospel)")
    day.add(who, readings, "day", key, slot["uncertain"], slot["notes"])
    day.keys.append(key)


def _menaion_rank(mmdd):
    men = _data()["menaion"].get(mmdd)
    ranks = [c["rank"] for c in (men or {}).get("commemorations", []) if c["rank"]]
    return min(ranks, key=RANK_ORDER.index) if ranks else None


def _apply_relative(day):
    """Saturdays and Sundays set relative to a feast [MCI-L part IV]."""
    for key in _relative_keys(day.date):
        e = _data()["festal"]["relative"][key]
        name = RELATIVE_NAMES.get(key, e.get("name"))
        src = f"festal/relative/{key}"
        day.keys.append(src)
        if day.period != "after_pentecost":
            day.flag(f"{name} falls in the {day.period.replace('_', ' ')} this year; MCI gives "
                     f"no rule for combining them.")
            continue
        readings = _clean(e["sets"][0]["readings"])
        if key in WITH_SUNDAY:
            day.add(name, readings, AFTER_SUNDAY, src)
            if key == "sunday_of_the_fathers_of_the_7th_ecumenical_council":
                # MCI's calendars name this Sunday by the Fathers alone [MCI-C]
                day.name = f"{name} ({day.name})"
            else:
                day.feast = day.feast or name
            continue
        old = day.day_set()
        mg = [r for r in old["readings"] if r["label"] == "Matins Gospel"] if old else []
        if old:
            day.sets.remove(old)
            if old.get("uncertain"):
                day.note(f"The ordinary readings are not read: {name} has its own [MCI-L].")
            elif _short(old) != "none":
                day.note(f"The ordinary readings ({_short(old)}) are not read: {name} has its "
                         f"own [MCI-L; Typikon per NKS].")
        c = _cycle_for(day.date)
        if key == "sunday_after_theophany" and c and day.date == c.publican - 7 * DAY:
            day.note("No Sunday of Zacchaeus this year: the Sunday before the Publican is the "
                     "Sunday after Theophany (MCI's calendars do the same, e.g. 2016, 2027).")
        day.add(name, mg + readings, REPLACES, src, at=0)
        day.name = name


def _apply_fixed(day):
    """Fixed feasts with readings in MCI's lectionary [MCI-L part IV]."""
    d, dow = day.date, day.dow
    mmdd = d.strftime("%m-%d")
    entries = _data()["festal"]["fixed"].get(mmdd, [])
    weekend_eve = mmdd in ("12-24", "01-05") and dow in ("saturday", "sunday")
    for e in entries:
        title = e.get("name") or e.get("title")
        src = f"festal/fixed/{mmdd}"
        sets = [(title if len(e["sets"]) == 1 else s["for"], _clean(s["readings"])) for s in e["sets"]]
        is_eve = (e.get("title") or "").startswith("Eve of")
        if is_eve and e.get("rule", {}).get("if_weekend") and weekend_eve:
            continue  # the Royal Hours move to the previous Friday [MCI-L "or the previous Friday"]
        if is_eve and weekend_eve:
            vespers = [r for r in sets[0][1] if r["label"] == "Vespers reading"]
            day.add(title, vespers, "Vespers readings of the eve", src, uncertain=True)
            day.flag("The eve falls on a Saturday or Sunday. MCI says only that the Royal Hours "
                     "move to the previous Friday; in Slavic practice the morning Liturgy (of St "
                     "John Chrysostom) then has the Saturday's/Sunday's readings, and the "
                     "Liturgy of St Basil moves to the feast. Confirm with the parish.")
            continue
        great = _menaion_rank(mmdd) == "great feast" or is_eve
        if not is_eve:
            day.feast = day.feast or title
        if day.special:
            for who, rs in sets:
                day.add(who, rs, "feast falls on a special day of the Triodion/Pentecostarion",
                        src, uncertain=True)
            day.flag(f"{title} falls on {day.name} this year; MCI's lectionary does not say how "
                     f"they are combined (the Typikon has special rules). Confirm with the parish.")
            continue
        if day.lenten_weekday:
            for who, rs in sets:
                day.add(who, rs, "feast on a weekday of the Great Fast", src, uncertain=True)
            day.flag(f"{title} falls on a weekday of the Great Fast: a (Vesperal) Divine Liturgy "
                     f"is celebrated with the feast's readings and the day's Old Testament "
                     f"readings; MCI gives no order for this. Confirm with the parish.")
            continue
        if great and dow == "sunday" and mmdd not in LORDS_FEASTS and mmdd not in TWELVE_OTHER:
            # The Circumcision, the Nativity of the Forerunner, Ss Peter and Paul, the
            # Beheading and the Protection on a Sunday: MCI's calendars keep the Sunday's
            # name first and its Resurrectional Matins Gospel (e.g. 2025-06-29 "Third Sunday
            # after Pentecost; The Holy Apostles Peter and Paul", Gospel 3; 2023-10-01;
            # 2027-08-29) [MCI-C], so the Sunday's readings are read and the feast's added.
            for who, rs in sets:
                day.add(who, rs, "in addition to the Sunday's readings (see notes)", src,
                        uncertain=True)
            day.flag(f"{title} falls on a Sunday. MCI's calendars keep the Sunday's service "
                     f"(its name and Matins Gospel), so the Sunday's Epistle and Gospel are shown "
                     f"first and the feast's after them; MCI's lectionary does not say this "
                     f"explicitly. Confirm with the parish.")
            continue
        if great and dow == "sunday" and mmdd in TWELVE_OTHER:
            # Great feasts of the Theotokos and the Meeting on a Sunday: MCI's calendars drop
            # the Resurrectional Matins Gospel [MCI-C 2027-08-15, 2027-11-21] but MCI does
            # not say whether the Sunday's Epistle and Gospel are also read.
            for s in day.sets:
                s["readings"] = [r for r in s["readings"]
                                 if not (r["label"] == "Matins Gospel" and r.get("eothinon"))]
                s["relation"] = "the Sunday's readings, probably read with the feast's (see notes)"
                s["uncertain"] = True
            for i, (who, rs) in enumerate(sets):
                day.add(who, rs, "feast on a Sunday (see notes)", src, at=i)
            day.flag(f"{title} falls on a Sunday. In Slavic practice the Sunday's Epistle and "
                     f"Gospel are read with the feast's; MCI does not say. Confirm with the parish.")
            continue
        if great and dow == "sunday":
            # a great feast of the Lord replaces the Sunday; MCI's calendars then name the
            # day by the feast alone (2023-08-06, 2022-12-25, 2019-01-06) [MCI-C]
            day.name = title
        relative = [x for x in day.sets if x["source"].startswith("festal/relative")]
        if great and relative and not is_eve:
            for x in relative:
                x["uncertain"] = True
            day.flag(f"{title} falls on the {relative[0]['for']} this year; MCI does not say "
                     f"which readings give way. Both are shown. Confirm with the parish.")
        if great:
            old = day.day_set()
            if old:
                day.sets.remove(old)
                why = ("the eve has its Royal Hours and Vesperal Liturgy [MCI-L]" if is_eve else
                       "MCI marks it a great feast [MCI-M], and on a great feast the Typikon "
                       "omits the ordinary readings")
                day.note(f"{title}: the feast's readings replace the day's ({_short(old)}); "
                         f"{why}.")
            at = sum(1 for x in day.sets if x["source"].startswith("festal/"))
            for i, (who, rs) in enumerate(sets):
                day.add(who, rs, REPLACES, src, at=at + i)
            continue
        for who, rs in sets:
            day.add(who, rs, IN_ADDITION, src)


def _apply_menaion(day):
    """Saints with their own readings on MCI's Menaion page [MCI-M]; read in addition to
    the day's [MCI-DL]."""
    d, dow = day.date, day.dow
    mmdd = d.strftime("%m-%d")
    men = _data()["menaion"].get(mmdd)
    if not men:
        return
    if men.get("no_page"):
        day.note("MCI has no Menaion page for this date; its index lists the commemorations "
                 "only, with no readings.")
    lect = {_norm(r) for e in _data()["festal"]["fixed"].get(mmdd, [])
            for s in e["sets"] for r in s["readings"]}
    for b in men["liturgy"]:
        if (b["when"] == "sunday") != (dow == "sunday") and b["when"] in ("sunday", "monday-saturday"):
            continue
        if b["when"] == "saturday" and dow != "saturday":
            continue
        if b["status"] == "unclear" and _data()["festal"]["fixed"].get(mmdd):
            continue  # the Lectionary gives this date's readings (e.g. Dec 24)
        if b["status"] == "of the day" and b.get("notes"):
            day.note(f"MCI's Menaion page for {d.strftime('%B')} {d.day}: "
                     + "; ".join(b["notes"]) + ".")
        if b["status"] == "unclear":
            day.flag(f"MCI's Menaion page for {d.strftime('%B')} {d.day} marks the readings for "
                     f"{b['for']} as unclear ({'; '.join(b['notes'])}); none are shown.")
            continue
        for s in b["sets"]:
            only = s.get("only_on")
            if (only == "saturday" and dow != "saturday") or \
               (only == "monday-friday" and dow in ("saturday", "sunday")):
                continue
            rs = _clean(s["readings"])
            lit = [r for r in rs if r["label"] in ("Epistle", "Gospel")]
            if day.listed(rs) or (lect and any(_norm(r) in lect for r in lit)):
                continue  # already given by the lectionary (which is followed)
            who = _display(s["for"] or b["for"])
            url = men["url"]
            ranked = _menaion_rank(mmdd) in ("great feast", "vigil", "polyeleos")
            if day.special and not ranked:
                # On Pascha, in Bright Week, on Palm Sunday, in Holy Week and on the
                # Ascension and Pentecost the Typikon does not celebrate a lesser saint.
                day.note(f"{who}: not celebrated at the Liturgy on {day.name} (the saint's "
                         f"readings in MCI's Menaion are not used).")
            elif day.special:
                day.add(who, rs, "saint on a special day of the Triodion/Pentecostarion", url, True)
                day.flag(f"{who} falls on {day.name}; such commemorations are often transferred "
                         f"(e.g. St George in Holy Week). Confirm with the parish.")
            elif b["optional"]:
                day.add(who, rs, OPTIONAL, url)
            elif day.lenten_weekday and not ranked:
                day.note(f"{who}: weekday of the Great Fast, no Divine Liturgy; the saint's readings "
                         f"in MCI's Menaion are not used.")
            elif day.lenten_weekday:
                day.add(who, rs, "only if a Presanctified Liturgy is celebrated for the saint",
                        url, True)
                day.flag(f"{who}: on weekdays of the Great Fast there is no Divine Liturgy; a "
                         f"saint's Epistle and Gospel are read only at a Presanctified Liturgy "
                         f"in the saint's honor (Slavic practice). Confirm with the parish.")
            elif any(x["relation"] == REPLACES and x["source"].startswith("festal/fixed")
                     for x in day.sets):
                day.add(who, rs, "saint on a great feast (usually not read)", url, True)
                day.flag(f"{who} falls on a great feast; MCI does not say whether the saint's "
                         f"readings are added.")
            else:
                day.add(who, rs, IN_ADDITION, url)


def _feast_name(day, men):
    if day.feast:
        return day.feast
    if men:
        for c in men["commemorations"]:
            if c["rank"] in ("great feast", "vigil", "polyeleos", "great doxology"):
                return _display(c["name"])
    return None


def readings_for(date):
    """The readings for one date ('YYYY-MM-DD' or a datetime.date)."""
    d = _as_date(date)
    day = _Day(d)
    _moveable(day)
    # Sunday Matins Gospel in the pre-Lenten weeks and the Great Fast: MCI's table
    # leaves "Resurrectional Matins Gospel:" blank there because it depends on the year
    if day.dow == "sunday" and day.period in ("triodion", "great_fast"):
        day.sets[0]["readings"] = _resurrectional_matins_gospel(d) + day.sets[0]["readings"]
    _apply_relative(day)
    _apply_fixed(day)
    # Royal Hours on the Friday before a Saturday/Sunday eve [MCI-L "or the previous Friday"]
    for eve in ("12-24", "01-05"):
        e_date = dt.date(d.year, int(eve[:2]), int(eve[3:]))
        if day.dow == "friday" and e_date.weekday() in (5, 6) and 0 < (e_date - d).days <= 2:
            for e in _data()["festal"]["fixed"][eve]:
                if e.get("rule", {}).get("if_weekend"):
                    day.add(e.get("name") or e["title"], _clean(e["sets"][0]["readings"]),
                            f"Royal Hours, held on Friday because {e_date.strftime('%B')} "
                            f"{e_date.day} is a {WEEKDAYS[e_date.weekday()].capitalize()} [MCI-L]",
                            f"festal/fixed/{eve}")
    _apply_menaion(day)
    men = _data()["menaion"].get(d.strftime("%m-%d"))

    lit = any(r["label"] in ("Epistle", "Gospel") for s in day.sets for r in s["readings"])
    if not lit and not day.lenten_weekday and day.period != "holy_week":
        day.flag("No Epistle and Gospel were found for this day.")
    notes = list(day.notes)
    for s in day.sets:
        notes += [n for n in s.get("notes", []) if n not in notes]
    uncertain = day.uncertain or any(s.get("uncertain") for s in day.sets)
    return {
        "date": d.isoformat(),
        "day": day.name,
        "feast": _feast_name(day, men),
        "sets": day.sets,
        "lenten_weekday": day.lenten_weekday,
        "notes": notes,
        "uncertain": uncertain,
        "saints": [{"name": c["name"], "rank": c["rank"]} for c in (men or {}).get("commemorations", [])],
        "menaion_url": (men or {}).get("url"),
        "tone": _tone(d),
        "lectionary_keys": day.keys,
        "source": _data()["source"],
    }


def days(start, n):
    """Readings for n consecutive days from start."""
    d0 = _as_date(start)
    return [readings_for(d0 + i * DAY) for i in range(n)]


def _format(r):
    head = f"{r['date']}  {r['day']}"
    if r["feast"] and r["feast"] not in (r["day"] or ""):
        head += f"  -  {r['feast']}"
    lines = [head]
    for s in r["sets"]:
        lines.append(f"  [{s['for']}] ({s['relation']})" + ("  UNCERTAIN" if s.get("uncertain") else ""))
        for x in s["readings"]:
            lines.append(f"     {x['label']}: {x['cite']}" + (f" ({x['section']})" if x.get("section") else ""))
    for n in r["notes"]:
        lines.append(f"  note: {n}")
    if r["uncertain"]:
        lines.append("  ** uncertain: confirm with the parish **")
    return "\n".join(lines)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Print the readings for one or more days.")
    ap.add_argument("start", nargs="?", default=dt.date.today().isoformat(), help="YYYY-MM-DD")
    ap.add_argument("-n", type=int, default=1, help="number of days")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    out = days(a.start, a.n)
    print(json.dumps(out, indent=1, ensure_ascii=False) if a.json else "\n\n".join(_format(r) for r in out))

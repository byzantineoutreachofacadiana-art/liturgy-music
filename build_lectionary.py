#!/usr/bin/env python3
"""Rebuild lectionary.json from the Metropolitan Cantor Institute (MCI) web pages.

Sources (MCI is the music and liturgy institute of the Byzantine Catholic Archeparchy
of Pittsburgh):
  - https://mci.archpitt.org/Lectionary.html   the lectionary: the moveable cycle
    (Pascha to Pentecost, the weeks after Pentecost, the pre-Lenten weeks, the Great
    Fast, Holy Week) and the festal cycle (fixed feasts, and the Saturdays/Sundays set
    relative to a feast)
  - https://mci.archpitt.org/menaion/index.html  each date's commemorations, with rank
  - https://mci.archpitt.org/menaion/MM-DD.html  each date's Divine Liturgy propers,
    including a saint's own Epistle and Gospel where the saint has them

Usage:
  python3 build_lectionary.py                         # fetch from MCI, write lectionary.json
  python3 build_lectionary.py --cache DIR             # keep/reuse downloaded pages in DIR
  python3 build_lectionary.py --offline --cache DIR   # rebuild from saved pages only

Standard library only. The parser checks the page's shape (weeks, days, readings) and
stops with an error, writing nothing, if MCI's page layout changes.
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.request
from html.parser import HTMLParser

MCI = "https://mci.archpitt.org/"
LECTIONARY_URL = MCI + "Lectionary.html"
MENAION_INDEX_URL = MCI + "menaion/index.html"
MENAION_URL = MCI + "menaion/"
USER_AGENT = "liturgy-readings-builder/1.0 (parish website; Python urllib)"

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]

# ------------------------------------------------------------------ book names
# MCI abbreviates or misspells a few books; every spelling maps to one name.
BOOKS = {
    "acts": "Acts", "rom": "Romans", "romans": "Romans",
    "1 corinthians": "1 Corinthians", "2 corinthians": "2 Corinthians",
    "galatians": "Galatians", "galations": "Galatians", "galatins": "Galatians",
    "ephesians": "Ephesians",
    "philippians": "Philippians", "colossians": "Colossians",
    "1 thessalonians": "1 Thessalonians", "2 thessalonians": "2 Thessalonians",
    "1 timothy": "1 Timothy", "2 timothy": "2 Timothy", "titus": "Titus",
    "philemon": "Philemon", "hebrews": "Hebrews", "james": "James",
    "1 peter": "1 Peter", "2 peter": "2 Peter", "1 john": "1 John", "2 john": "2 John",
    "3 john": "3 John", "jude": "Jude",
    "matthew": "Matthew", "mathew": "Matthew", "mt": "Matthew", "mark": "Mark",
    "luke": "Luke", "john": "John",
    # Old Testament (Vespers, the Hours, Lenten weekdays)
    "genesis": "Genesis", "gen": "Genesis", "exodus": "Exodus", "leviticus": "Leviticus",
    "numbers": "Numbers", "deuteronomy": "Deuteronomy", "joshua": "Joshua",
    "judges": "Judges", "i kings": "1 Kings", "1 kings": "1 Kings",
    "iii kings": "1 Kings", "iii [i] kings": "1 Kings", "1 [3] kings": "1 Kings",
    "iii kingdoms": "1 Kings", "2 [4] kings": "2 Kings", "iv [ii] kings": "2 Kings",
    "job": "Job", "proverbs": "Proverbs", "proverb": "Proverbs", "wisdom": "Wisdom",
    "isaiah": "Isaiah", "jeremiah": "Jeremiah", "baruch": "Baruch", "ezekiel": "Ezekiel",
    "daniel": "Daniel", "joel": "Joel", "jonah": "Jonah", "micah": "Micah",
    "zephaniah": "Zephaniah", "zachariah": "Zechariah", "zechariah": "Zechariah",
    "malachi": "Malachi", "1 peter (vespers)": "1 Peter",
}
GOSPELS = {"Matthew", "Mark", "Luke", "John"}
OLD_TESTAMENT = {"Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy", "Joshua",
                 "Judges", "1 Kings", "2 Kings", "Job", "Proverbs", "Wisdom", "Isaiah",
                 "Jeremiah", "Baruch", "Ezekiel", "Daniel", "Joel", "Jonah", "Micah",
                 "Zephaniah", "Zechariah", "Malachi"}
# a book name as written on MCI's pages, e.g. "1 Corinthians", "IV [II] Kings", "Rom"
BOOK_PAT = r"(?:(?:[1-3]|I{1,3}|IV)\s+(?:\[[1-4I]+\]\s+)?)?[A-Z][A-Za-z]+"

# Typing slips on MCI's Lectionary page, corrected before parsing. Each is reported in
# lectionary.json under "corrections", so nothing is changed silently.
LECTIONARY_FIXES = [
    ("1:10=2:3", "1:10-2:3", "Hebrews §304 verses typed '1:10=2:3' (Royal Hours of the Nativity)"),
    ("9yj Hour", "9th Hour", "'9yj Hour' read as '9th Hour' (Royal Hours)"),
    ("2 Timothy§292", "2 Timothy §292", "missing space before the section sign"),
    ("Luke § 1 (", "Luke §1 (", "space after the section sign"),
]


def fetch(url, cache_dir=None, name=None, offline=False):
    """Read a page, from the cache folder when one is given (and fill the cache)."""
    path = os.path.join(cache_dir, name) if cache_dir and name else None
    if path and os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    if offline:
        raise SystemExit(f"--offline and not in the cache: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as r:
        text = r.read().decode("utf-8", errors="replace")
    if path:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    return text


def clean(s):
    s = html.unescape(s).replace("\xa0", " ").replace("–", "-").replace("—", "—")
    return re.sub(r"\s+", " ", s).strip()


# ------------------------------------------------------------------ citations
def norm_book(name):
    key = re.sub(r"\s+", " ", name.strip()).lower()
    return BOOKS.get(key)


def norm_verses(v):
    v = clean(v).replace(" - ", "-").replace("–", "-")
    v = re.sub(r"\s*-\s*", "-", v)
    v = re.sub(r"\s*,\s*", ", ", v)
    v = re.sub(r"\s*;\s*", "; ", v)
    v = re.sub(r"(\d)\s*:\s*(\d)", r"\1:\2", v)
    return v.strip(" .")


def dash(v):
    return re.sub(r"(?<=[0-9ab])-(?=[0-9])", "\u2013", v)


def reading(label, book, section, verses, extra=None):
    """One reading: the shape used everywhere in lectionary.json and readings.py."""
    verses = norm_verses(verses) if verses else None
    # "cite" is for display: an en dash in ranges ("Galatians 5:22–6:2"); "verses" keeps "-"
    cite = f"{book} {dash(verses)}" if verses else book
    r = {"label": label, "cite": cite, "book": book, "section": section, "verses": verses}
    if extra:
        r.update(extra)
    return r


_SECTION_GROUP = re.compile(r"(§\s*\d+[a-z]?(?:\s*-\s*§\s*\d+[a-z]?)?)\s*[\(\[]([^\)\]]*)[\)\]]")


def parse_cite(text, label=None):
    """Parse one citation as MCI writes it:
         'Acts §1 (1:1-8)'   'Matthew §116 [28:16-20]'   'Jude §77 (1-10)'
         'John §60 (19:6-11a, 13-20); §61 (25-28a, 30b-35a)'   'Isaiah 1:1-20'
       Returns a reading dict, or None if the text is not a citation."""
    t = clean(text).strip(" •.")
    m = re.match(rf"^({BOOK_PAT})\s*(§.*)$", t)
    if m and norm_book(m.group(1)):
        book = norm_book(m.group(1))
        groups = _SECTION_GROUP.findall(m.group(2))
        if not groups:
            return None
        sections, verse_parts, chapter = [], [], None
        for sec, vv in groups:
            sections.append(re.sub(r"\s+", "", sec))
            vv = norm_verses(vv)
            # a later group may omit the chapter ("§61 (25-28a)" after "§60 (19:6-...)")
            same_chapter = chapter and ":" not in vv.split(",")[0]
            cm = re.match(r"(\d+):", vv)
            if cm:
                chapter = cm.group(1)
            verse_parts.append((", " if same_chapter else "; ") + vv)
        lab = label or ("Gospel" if book in GOSPELS else "Epistle")
        return reading(lab, book, ", ".join(sections), "".join(verse_parts)[2:])
    m = re.match(rf"^({BOOK_PAT})\s+(\d.*)$", t)
    if m and norm_book(m.group(1)):
        book = norm_book(m.group(1))
        lab = label or ("Gospel" if book in GOSPELS else
                        "Old Testament reading" if book in OLD_TESTAMENT else "Epistle")
        return reading(lab, book, None, m.group(2))
    return None


def split_pieces(text):
    """Split a cell like '(1) Genesis 28:10-17 • (2) Ezekiel 43:27-44:4a' or
    '1 Corinthians §133 (5:6b-8), Galatians §206 (3:13-14)' into single citations."""
    t = clean(text)
    pieces = []
    for part in re.split(r"\s*•\s*", t):
        part = re.sub(r"^\(\d+\)\s*", "", part.strip())
        # "Book §n (..), Book §m (..)": two citations joined by a comma
        sub = re.split(rf",\s+(?=(?:{BOOK_PAT})\s*§)", part)
        pieces.extend(p.strip() for p in sub if p.strip())
    return pieces


# ------------------------------------------------------------------ HTML -> items
class _Tokens(HTMLParser):
    """Flatten MCI's lectionary page into ('head', text) items (bold paragraphs between
    the tables) and ('row', cells) items (table rows; each cell has its text, its italic
    label and its bold text)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items = []
        self.in_main = False
        self.tables = 0
        self.row = self.cell = self.para = None
        self.em = self.strong = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "div" and a.get("id") == "mainContent":
            self.in_main = True
        if not self.in_main:
            return
        if tag == "table":
            self.tables += 1
        elif tag == "tr" and self.tables:
            self.row = []
        elif tag == "td" and self.row is not None:
            self.cell = {"text": "", "em": "", "strong": ""}
        elif tag == "em":
            self.em += 1
        elif tag == "strong":
            self.strong += 1
        elif tag == "br":
            self._text("\n")
        elif tag == "p" and not self.tables:
            self.para = {"text": "", "strong": ""}

    def handle_endtag(self, tag):
        if not self.in_main:
            return
        if tag == "table":
            self.tables -= 1
        elif tag == "td" and self.cell is not None:
            self.row.append({k: clean(v) for k, v in self.cell.items()})
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if any(c["text"] for c in self.row):
                self.items.append(("row", self.row))
            self.row = None
        elif tag == "em":
            self.em -= 1
        elif tag == "strong":
            self.strong -= 1
        elif tag == "p" and self.para is not None and not self.tables:
            if clean(self.para["strong"]):
                for part in self.para["text"].split("\n"):
                    if clean(part):
                        self.items.append(("head", clean(part)))
            self.para = None

    def _text(self, data):
        target = self.cell if self.cell is not None else self.para
        if target is None:
            return
        target["text"] += data
        if self.strong:
            target["strong"] += data
        if self.em and "em" in target:
            target["em"] += data

    def handle_data(self, data):
        if self.in_main:
            self._text(data)


def tokens(page):
    p = _Tokens()
    p.feed(page)
    return p.items


# ------------------------------------------------------------------ the lectionary
ORDINAL_WORDS = {"bright": 1, "first": 1, "second": 2, "third": 3, "fourth": 4,
                 "fifth": 5, "sixth": 6, "seventh": 7}
LABEL_MAP = [  # italic cell labels -> reading label
    (r"agape vespers gospel", "Agape Vespers Gospel"),
    (r"matins gospel", "Matins Gospel"),
    (r"vespers paramia", "Vespers reading"),
    (r"sixth hour|6th hour", "Sixth Hour"),
    (r"third hour|3rd hour", "Third Hour"),
    (r"first hour|1st hour", "First Hour"),
    (r"ninth hour|9th hour", "Ninth Hour"),
    (r"presanctified liturgy", "Presanctified Liturgy"),
    (r"divine liturgy of st basil|liturgy of st basil", "Divine Liturgy of St Basil"),
    (r"^matins", "Matins"),
    (r"^vespers", "Vespers"),
]


def _service_label(prefix):
    p = prefix.lower()
    for pat, lab in LABEL_MAP:
        if re.search(pat, p):
            return lab
    return None


def _readings_from_service(service, text):
    """Readings of one labelled line, e.g. 'Sixth Hour: Ezekiel 1:1-20 • Matthew §67-§116
    (16:13-28:20)' or 'Vespers: Exodus 33:11-23 • ... • Epistle: 1 Corinthians §125 (..) •
    Composite Gospel: Matthew §110 (27:1-38); Luke 23:39-43; ...'."""
    out = []
    for piece in split_pieces(text):
        sub_label = None
        m = re.match(r"^(Epistle|Composite Gospel|The Twelve Passion Gospels)\s*:\s*(.*)$", piece)
        if m:
            sub_label, piece = m.group(1), re.sub(r"^\(\d+\)\s*", "", m.group(2))
        if sub_label == "Composite Gospel" or (";" in piece and re.search(r";\s*[A-Z][a-z]+ \d", piece)):
            parts = [parse_cite(p) for p in re.split(r";\s*(?=[A-Z][a-z]+\s)", piece)]
            if not all(parts):
                raise ValueError(f"cannot parse composite reading: {piece!r}")
            cite = "; ".join(p["cite"] for p in parts)
            kind = ("Gospel" if parts[0]["book"] in GOSPELS else
                    "Old Testament reading" if parts[0]["book"] in OLD_TESTAMENT else "Epistle")
            label = ("Vespers reading" if service in ("Vespers", "Vespers reading") and kind == "Old Testament reading"
                     else _compose_label(service, kind))
            out.append({"label": label, "cite": cite, "book": parts[0]["book"],
                        "section": parts[0]["section"], "verses": None,
                        "composite": [{k: p[k] for k in ("book", "section", "verses")} for p in parts]})
            continue
        r = parse_cite(piece)
        if r is None:
            raise ValueError(f"cannot parse reading {piece!r} in {service!r}")
        kind = ("Gospel" if r["book"] in GOSPELS else
                "Old Testament reading" if r["book"] in OLD_TESTAMENT else "Epistle")
        if service == "Matins Gospel":
            r["label"] = "Matins Gospel"
        elif service == "Vespers reading" or (service == "Vespers" and kind == "Old Testament reading"):
            r["label"] = "Vespers reading"
        else:
            r["label"] = _compose_label(service, kind)
        out.append(r)
    return out


def _compose_label(service, kind):
    if service in (None, "Divine Liturgy of St Basil"):
        return kind
    if service.endswith("Gospel") and kind == "Gospel":
        return service
    if service == "Presanctified Liturgy":
        return "Presanctified Liturgy Gospel" if kind == "Gospel" else f"Presanctified Liturgy {kind}"
    if kind == "Old Testament reading":
        return f"{service} reading"
    return f"{service} {kind}"


def _is_reading_cell(cell):
    """True for a cell holding readings rather than a day label."""
    text = cell["text"]
    if not text:
        return False
    if cell["em"] and ":" in cell["em"]:
        return True
    pieces = split_pieces(text)
    return bool(pieces) and parse_cite(pieces[0]) is not None


def _new_entry(title=None):
    return {"title": title, "sets": [{"for": None, "readings": []}], "notes": []}


def _name_entries(moveable, festal):
    """Add a display name (MCI prints great feasts in capitals)."""
    def name(e):
        if e.get("title"):
            e["name"] = title_case(e["title"])
    for part in moveable.values():
        for wk in part.values():
            for e in (wk.values() if "sets" not in wk else [wk]):
                name(e)
    for lst in festal["fixed"].values():
        for e in lst:
            name(e)
    for e in festal["relative"].values():
        name(e)


def _add(entry, readings_):
    entry["sets"][-1]["readings"].extend(readings_)


def _cells_to_readings(cells):
    """Readings in the cells of one row (the day-label cell already removed)."""
    out = []
    for c in cells:
        text, em = c["text"], c["em"]
        if not text or text == "No Liturgy":
            continue
        if em and text.startswith(em.split(":")[0].strip()) and ":" in text[:len(em) + 2]:
            prefix, rest = text.split(":", 1)
            service = _service_label(prefix)
            if service is None:
                raise ValueError(f"unknown service label {prefix!r}")
            if service == "Matins Gospel" and re.search(r"resurrectional", prefix, re.I):
                if not rest.strip():
                    continue  # "Resurrectional Matins Gospel:" left blank: depends on the year
                out.extend(_readings_from_service(service, rest))
                for r in out[-1:]:
                    num = re.match(r"(\d+)", prefix.strip())
                    if num:
                        r["eothinon"] = int(num.group(1))
                continue
            out.extend(_readings_from_service(service, rest))
            continue
        if re.match(r"^\(?\d+\)?\s*[A-Z]", text) or parse_cite(split_pieces(text)[0] if split_pieces(text) else ""):
            # plain readings; Palm Sunday's row of Vespers readings has no label
            pieces = split_pieces(text)
            parsed = [parse_cite(p) for p in pieces]
            if not all(parsed):
                raise ValueError(f"cannot parse readings cell {text!r}")
            for r in parsed:
                if r["book"] in OLD_TESTAMENT:
                    r["label"] = "Vespers reading"
            out.extend(parsed)
            continue
        raise ValueError(f"unrecognized cell {text!r}")
    return out


DAY_LABEL = re.compile(r"^(?:(\d)(?:st|nd|rd|th)\s*)?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)?$", re.I)
SET_LABELS = {"st theodore": "St Theodore the Recruit", "departed": "the departed",
              "st gregory": "St Gregory Palamas", "st john": "St John Climacus",
              "akathist": "the Akathist (the Theotokos)", "st mary": "St Mary of Egypt"}
HOLY_WEEK_DAYS = {"lazarus saturday": "lazarus_saturday", "palm sunday": "palm_sunday",
                  "great monday": "great_monday", "great tuesday": "great_tuesday",
                  "great wednesday": "great_wednesday", "great thursday": "great_thursday",
                  "great friday": "great_friday", "great saturday": "great_saturday"}


def parse_lectionary(page):
    """Parse Lectionary.html into {'moveable': ..., 'festal': ..., 'corrections': ...}."""
    corrections = []
    for old, new, why in LECTIONARY_FIXES:
        if old in page:
            page = page.replace(old, new)
            corrections.append({"was": old, "now": new, "why": why})
    items = tokens(page)

    moveable = {"paschal": {}, "after_pentecost": {}, "triodion": {}, "great_fast": {},
                "holy_week": {}}
    festal = {"fixed": {}, "relative": {}}
    part = None           # 'paschal', 'after_pentecost', 'pre_lent', 'great_fast', 'holy_week', 'festal'
    week = None           # current week key
    entry = None          # the day being filled
    pending_title = None  # Lenten Saturday/Sunday titles come in their own row before the day
    festal_heading = None
    third_thursday_fix = False

    def start(where, key, title):
        nonlocal entry
        entry = _new_entry(title)
        where[key] = entry
        return entry

    for kind, val in items:
        if kind == "head":
            h = val
            if h.startswith("I. THE PASCHAL"):
                part = "paschal"
            elif h.startswith("II. THE WEEKS AFTER PENTECOST"):
                part = "after_pentecost"
            elif h.startswith("III a."):
                part, week = "pre_lent", "publican"
            elif h.startswith("III b."):
                part = "great_fast"
            elif h.startswith("III c."):
                part = "holy_week"
            elif h.startswith("IV. FESTAL"):
                part = "festal"
            elif part == "festal":
                festal_heading = h
                entry = None
            continue

        cells = val
        first = cells[0]
        # ---- one-cell rows: week headers, titles, notes
        if len(cells) == 1:
            text = first["text"]
            strong = first["strong"]
            if strong and strong == text:
                m = re.match(r"^(\w+) WEEK(?: OF PASCHA)?$", text)
                if part == "paschal" and m and m.group(1).lower() in ORDINAL_WORDS:
                    week = str(ORDINAL_WORDS[m.group(1).lower()])
                    moveable["paschal"][week] = {}
                    continue
                if part == "paschal" and text.startswith("Pentecost Sunday"):
                    week = "8"
                    moveable["paschal"][week] = {}
                    pending_title = "Pentecost Sunday — Trinity Sunday"
                    continue
                m = re.match(r"^(\d+)(?:ST|ND|RD|TH) WEEK after PENTECOST", text)
                if m and part in ("after_pentecost", "pre_lent"):
                    n = int(m.group(1))
                    if part == "after_pentecost":
                        week = str(n)
                        moveable["after_pentecost"][week] = {}
                    else:  # 34th-36th weeks: the weeks after the pre-Lenten Sundays
                        week = {34: "publican", 35: "prodigal", 36: "meatfare"}[n]
                    continue
                m = re.match(r"^(\w+) WEEK OF THE GREAT FAST$", text)
                if part == "great_fast" and m:
                    week = str(ORDINAL_WORDS[m.group(1).lower()])
                    moveable["great_fast"][week] = {}
                    continue
                if text == "GREAT AND HOLY WEEK":
                    continue
                if part == "great_fast":  # "1st Saturday of the Great Fast: St Theodore ..."
                    pending_title = text
                    continue
                raise ValueError(f"unexpected header row {text!r}")
            # an unlabelled reading row, or a note
            if entry is not None:
                if first["em"] and ":" in text:
                    _add(entry, _cells_to_readings(cells))
                elif parse_cite(split_pieces(text)[0]):
                    _add(entry, _cells_to_readings(cells))
                else:
                    entry["notes"].append(text)
                continue
            raise ValueError(f"row outside a day: {text!r}")

        # ---- a row that continues the current day (no day-label cell)
        if entry is not None and _is_reading_cell(first):
            _add(entry, _cells_to_readings(cells))
            continue

        # ---- rows that start with a day label (or a set label) cell
        label = first["em"] or first["text"]
        label_l = label.lower().strip()
        rest = cells[1:]
        title_cell = next((c for c in rest if c["strong"] and c["strong"] == c["text"]), None)
        title = title_cell["text"] if title_cell else None
        rest = [c for c in rest if c is not title_cell]

        if part == "festal":
            if not festal_heading:
                raise ValueError("festal entry without a date heading")
            entry = _new_entry(title)
            _store_festal(festal, festal_heading, entry)
            _add(entry, _cells_to_readings(rest))
            continue

        if part == "holy_week" and label_l in HOLY_WEEK_DAYS:
            entry = start(moveable["holy_week"], HOLY_WEEK_DAYS[label_l],
                          label.strip().replace("Great ", "Great and Holy ")
                          if label_l.startswith("great") else label.strip())
            _add(entry, _cells_to_readings(rest))
            continue

        if label_l in SET_LABELS and entry is not None:
            entry["sets"].append({"for": SET_LABELS[label_l], "readings": []})
            _add(entry, _cells_to_readings(rest))
            continue

        m = DAY_LABEL.match(label_l)
        if not m or not (m.group(1) or m.group(2)):
            if label_l == "" and entry is not None:
                _add(entry, _cells_to_readings(rest))
                continue
            raise ValueError(f"unexpected day label {label!r}")
        dow = m.group(2)
        if dow is None and part == "great_fast" and label_l == "3rd":
            dow = "thursday"  # MCI's row reads only "3rd"; it sits between 3rd Wednesday and 3rd Friday
            third_thursday_fix = True
        dow = dow.lower()

        if part == "paschal":
            entry = start(moveable["paschal"][week], dow, title or pending_title)
            pending_title = None
        elif part == "after_pentecost":
            entry = start(moveable["after_pentecost"][week], dow, title)
        elif part == "pre_lent":
            if dow == "sunday":
                key = {"The Sunday of the Publican and the Pharisee": "publican",
                       "The Sunday of the Prodigal Son": "prodigal",
                       "Meatfare Sunday: The Sunday of the Last Judgment": "meatfare",
                       "Cheesefare Sunday: The Sunday of Forgiveness": "cheesefare"}[title]
                week = key
                moveable["triodion"].setdefault(week, {})
            entry = start(moveable["triodion"][week], dow, title)
        elif part == "great_fast":
            entry = start(moveable["great_fast"][week], dow, title or pending_title)
            pending_title = None
        else:
            raise ValueError(f"day label {label!r} outside a known part")
        _add(entry, _cells_to_readings(rest))

    # MCI's page puts the Sunday of the Fathers of the 7th Council "between October 8 and
    # October 14", but MCI's Menaion (menaion/10-11-17.html) and every MCI calendar
    # 2015-2027 keep it on the Sunday of October 11-17 (e.g. 2023-10-15, 2027-10-17),
    # which is also the general Byzantine rule.
    rel = festal["relative"].get("sunday_of_the_fathers_of_the_7th_ecumenical_council")
    if rel and (rel["rule"]["from"], rel["rule"]["to"]) == ("10-08", "10-14"):
        rel["rule"].update({"from": "10-11", "to": "10-17"})
        corrections.append({"was": "Sunday between October 8 and October 14",
                            "now": "Sunday between October 11 and October 17",
                            "why": "MCI's Menaion index (10-11-17.html) and MCI's calendars 2015-2027 "
                                   "(e.g. 2023-10-15, 2027-10-17) use October 11-17"})
    if third_thursday_fix:
        corrections.append({"was": "3rd", "now": "3rd Thursday",
                            "why": "the Great Fast row between 3rd Wednesday and 3rd Friday is labelled only '3rd'"})
    _finish_sets(moveable, festal)
    _name_entries(moveable, festal)
    _check_shape(moveable, festal)
    return moveable, festal, corrections


def _store_festal(festal, heading, entry):
    h = heading.strip()
    m = re.match(r"^(Saturday|Sunday) between (\w+) (\d+) and (?:(\w+) )?(\d+)$", h)
    if m:
        wd, mon1, d1, mon2, d2 = m.groups()
        mon2 = mon2 or mon1
        frm = f"{MONTHS.index(mon1.lower()) + 1:02d}-{int(d1):02d}"
        to = f"{MONTHS.index(mon2.lower()) + 1:02d}-{int(d2):02d}"
        key = re.sub(r"[^a-z0-9]+", "_", (entry["title"] or "").lower()).strip("_")
        entry["rule"] = {"weekday": wd.lower(), "from": frm, "to": to, "as_written": h}
        festal["relative"][key] = entry
        return
    m = re.match(r"^(\w+) (\d+)(?: \(or the previous Friday\))?$", h)
    if m and m.group(1).lower() in MONTHS:
        key = f"{MONTHS.index(m.group(1).lower()) + 1:02d}-{int(m.group(2)):02d}"
        if "previous Friday" in h:
            entry["rule"] = {"date": key, "if_weekend": "the previous Friday", "as_written": h}
        festal["fixed"].setdefault(key, []).append(entry)
        return
    raise ValueError(f"unrecognized festal heading {heading!r}")


SECOND_PAIR_FOR = {  # the second, unlabelled pair of readings on these days
    "Trinity Saturday: Saturday of Souls": ("the departed",
        "label inferred: MCI labels the same pair 'Departed' on the Lenten Saturdays of Souls"),
    "Meatfare Saturday: Saturday of Souls": ("the departed",
        "label inferred: MCI labels the same pair 'Departed' on the Lenten Saturdays of Souls"),
    "Cheesefare Saturday: Commemoration of Holy Ascetics": ("the holy ascetics",
        "label inferred from the day's title"),
    "Circumcision of the Lord; St Basil the Great": ("St Basil the Great",
        "MCI lists two pairs in the order of the title: the Circumcision, then St Basil"),
}


def _finish_sets(moveable, festal):
    """Split a set holding two Epistle+Gospel pairs into two sets, and name sets."""
    def fix(entry):
        first = entry["sets"][0]
        rs = first["readings"]
        lit = [r for r in rs if r["label"] in ("Epistle", "Gospel")]
        if len(lit) == 4 and [r["label"] for r in lit] == ["Epistle", "Gospel", "Epistle", "Gospel"]:
            second = lit[2:]
            first["readings"] = [r for r in rs if r not in second]
            name, why = SECOND_PAIR_FOR.get(entry["title"], (None, None))
            if name is None:
                raise ValueError(f"two reading pairs without a known label: {entry['title']!r}")
            entry["sets"].append({"for": name, "readings": second})
            entry["notes"].append(why)
        first["for"] = "day"
    for part in moveable.values():
        for wk in part.values():
            for e in (wk.values() if "sets" not in wk else [wk]):
                fix(e)
    for lst in festal["fixed"].values():
        for e in lst:
            fix(e)
            e["sets"][0]["for"] = e["title"].split(";")[0].strip() if len(e["sets"]) > 1 else e["title"]
    for e in festal["relative"].values():
        fix(e)
        e["sets"][0]["for"] = e["title"]


def _check_shape(moveable, festal):
    """Stop if the page no longer has the shape this parser was written for."""
    def need(cond, what):
        if not cond:
            raise ValueError("MCI lectionary page changed shape: " + what)
    need(sorted(moveable["paschal"], key=int) == [str(i) for i in range(1, 9)], "paschal weeks 1-7 + Pentecost")
    for w in range(1, 8):
        need(len(moveable["paschal"][str(w)]) == 7, f"paschal week {w} has 7 days")
    need(sorted(moveable["after_pentecost"], key=int) == [str(i) for i in range(1, 34)], "weeks 1-33 after Pentecost")
    for w in range(1, 34):
        days = moveable["after_pentecost"][str(w)]
        need(len(days) == (6 if w == 33 else 7), f"week {w} after Pentecost has {len(days)} days")
        for d, e in days.items():
            lit = [r["label"] for r in e["sets"][0]["readings"] if r["label"] in ("Epistle", "Gospel")]
            need(lit == ["Epistle", "Gospel"], f"week {w} {d}: one Epistle and one Gospel")
    need(set(moveable["triodion"]) == {"publican", "prodigal", "meatfare", "cheesefare"}, "pre-Lenten Sundays")
    need(sorted(moveable["great_fast"], key=int) == [str(i) for i in range(1, 7)], "six weeks of the Great Fast")
    need(len(moveable["holy_week"]) == 8, "Lazarus Saturday to Great Saturday")
    need(len(festal["fixed"]) >= 18 and len(festal["relative"]) >= 15, "festal cycle size")


# ------------------------------------------------------------------ the Menaion
RANKS = {"Great feast": "great feast", "Vigil": "vigil", "Polyeleos": "polyeleos",
         "Great Doxology": "great doxology", "Six stichera": "six stichera"}


class _MenaionIndex(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.days = []      # [{'label', 'href', 'entries': [{'name','rank'}]}]
        self.cls = None
        self.href = None
        self.buf = ""
        self.rank = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "p" and a.get("class") in ("date", "entry"):
            self.cls, self.buf, self.href, self.rank = a["class"], "", None, None
        elif tag == "a" and self.cls == "date" and a.get("href"):
            self.href = a["href"]
        elif tag == "img" and self.cls == "entry" and a.get("alt") in RANKS:
            self.rank = RANKS[a["alt"]]

    def handle_endtag(self, tag):
        if tag == "p" and self.cls:
            text = clean(self.buf)
            if self.cls == "date":
                self.days.append({"label": text, "href": self.href, "entries": []})
            elif self.days and text:
                self.days[-1]["entries"].append({"name": text.rstrip("."), "rank": self.rank})
            self.cls = None

    def handle_data(self, data):
        if self.cls:
            self.buf += data


def _page_lines(page):
    t = re.sub(r"(?s)<(script|style).*?</\1>", "", page)
    t = re.sub(r"(?i)<br\s*/?>|</p>|</h\d>|</li>|</div>|</td>|</tr>", "\n", t)
    t = re.sub(r"<[^>]+>", " ", t)
    return [clean(l) for l in html.unescape(t).split("\n") if clean(l)]


def _menaion_readings(text, default_for):
    """Parse the text after 'Epistle :' or 'Gospel:' on a Menaion page.
    Returns (status, [(for, citation-or-None, note)])."""
    t = clean(text)
    low = t.lower()
    if re.match(r"^\((of|for) the day(\?|, or [^)]*\?)\)$", low):
        return "of the day", [(default_for, None, f"MCI's Menaion page reads {t!r} (the day's "
                                                   f"readings, with a question mark)")]
    if "??" in t or low.startswith("check") or "(proper)" in low or "?)" in t:
        return "unclear", [(default_for, None, f"MCI's Menaion page reads {t!r}")]
    if re.match(r"^l?\((of|for) the day\)$", low):
        return "of the day", []
    m = re.match(r"^l?\((?:of|for) the day; or if saturday[:,]\s*(.+)\)$", t, re.I)
    if m:
        return "of the day", [("Saturday before Theophany", m.group(1), "saturday")]
    m = re.match(r"^(.+?);\s*or if saturday[:,]\s*(.+)$", t, re.I)
    if m:
        return "proper", [(default_for, m.group(1), "monday-friday"),
                          ("Saturday before Theophany", m.group(2), "saturday")]
    m = re.match(r"^of sunday, and then for the fathers:\s*(.+)$", t, re.I)
    if m:
        return "proper", [("the Fathers", m.group(1), None)]
    if t.startswith("("):  # "(Indiction) 1 Timothy 2:1-7; (Simeon) Colossians 3:12-16"
        parts = re.findall(r"\(([^)]+)\)\s*([^;(]+)", t)
        if len(parts) == 1 and parts[0][0].lower().startswith("for "):
            return "proper", [(default_for, parts[0][1].strip(), None)]  # "(for the martyr) ..."
        return "proper", [(re.sub(r"^for (the )?", "", lab).strip(), cit.strip(), None) for lab, cit in parts]
    if " and " in t and re.search(r"\(for the [^)]+\)", t):
        out = []
        for chunk in re.split(r"\)\s+and\s+", t):
            m = re.match(r"^(.+?)\s*\(for the ([^)]+)\)?$", chunk.strip())
            out.append((m.group(2), m.group(1), None))
        return "proper", out
    m = re.match(r"^(.+?)\s*\(([A-Za-z ]+)\)$", t)
    if m and not re.search(r"\d", m.group(2)):
        return "proper", [(m.group(2), m.group(1), None)]
    return "proper", [(default_for, t, None)]


def _menaion_cite(label, text, sections):
    """A Menaion citation like 'Hebrews 7:26 - 8:2' or 'Colossians 1:12-18 or 2 Corinthians
    3:4-11'. Fills the § number from the Lectionary when the same verses appear there."""
    alts = [a.strip() for a in re.split(r"\s+or\s+", text)]
    parsed = []
    for a in alts:
        a = re.sub(r"\bTImothy\b", "Timothy", a)
        r = parse_cite(a, label)
        if r is None:
            return None
        r["section"] = sections.get((r["book"], r["verses"])) or sections.get(
            (r["book"], re.sub(r"(?<=\d)[ab]\b", "", r["verses"])))
        parsed.append(r)
    if len(parsed) == 1:
        return parsed[0]
    first = parsed[0]
    first["cite"] = " or ".join(p["cite"] for p in parsed)
    first["alternatives"] = [{k: p[k] for k in ("book", "section", "verses")} for p in parsed]
    return first


def _strong_after(page, pattern):
    m = re.search(pattern + r".*?<strong>(.*?)</strong>", page, re.S | re.I)
    return clean(re.sub(r"<[^>]+>", "", m.group(1))).strip(" .,") if m else None


def parse_menaion_day(page, sections, main_name=None):
    """The Divine Liturgy readings on one Menaion page, as a list of blocks:
    [{'when': 'any'|'sunday'|'monday-saturday'|'saturday', 'for': ..., 'optional': bool,
      'status': 'proper'|'of the day'|'unclear', 'sets': [...], 'notes': [...]}]"""
    first = _strong_after(page, r"</h1>")
    # a page that opens with "Pre-festive/Post-festive day ..." or "Leave-taking ..." is
    # about the saint listed after it; the caller passes that name in
    if first and not re.match(r"(?i)^(pre-?festive|post-?festive|leave-taking|forefeast)", first):
        main_name = first
    main_name = title_case(main_name or first or "")
    optional_names = [title_case(_strong_after(page[m.end():], "") or "")
                      for m in re.finditer(r"(On the same day|Also on this day)\s*:", page)]
    lines = _page_lines(page)
    try:
        start = lines.index("Menaion", 40)
    except ValueError:
        start = 0
    blocks, cur, optional, opt_name = [], None, False, None
    i = start
    while i < len(lines):
        line = lines[i]
        if line in ("On the same day:", "Also on this day:"):
            optional = True
            opt_name = optional_names.pop(0) if optional_names else None
        elif line.startswith("At the Divine Liturgy"):
            q = re.search(r"\(([^)]+)\)", line)
            when = "any"
            if q:
                ql = q.group(1).lower()
                when = ("sunday" if ql == "sunday" else "saturday" if ql == "saturday"
                        else "monday-saturday" if re.match(r"monday", ql) else ql)
            cur = {"when": when, "for": opt_name if optional else main_name,
                   "optional": optional, "epistle": None, "gospel": None}
            blocks.append(cur)
        elif cur is not None and re.match(r"^Epistle\s*:", line):
            cur["epistle"] = line.split(":", 1)[1].strip()
        elif cur is not None and re.match(r"^Gospel\s*:", line):
            cur["gospel"] = line.split(":", 1)[1].strip()
        elif line == "About this site":
            break
        i += 1

    out = []
    for b in blocks:
        res = {"when": b["when"], "for": b["for"], "optional": b["optional"], "sets": [],
               "notes": [], "as_written": {"Epistle": b["epistle"], "Gospel": b["gospel"]}}
        statuses = []
        by_for = {}
        for label, raw in (("Epistle", b["epistle"]), ("Gospel", b["gospel"])):
            if raw is None:
                statuses.append("missing")
                continue
            status, items = _menaion_readings(raw, b["for"])
            statuses.append(status)
            for who, cit, note in items:
                if cit is None:
                    if note not in res["notes"]:
                        res["notes"].append(note)
                    continue
                r = _menaion_cite(label, cit, sections)
                if r is None:
                    statuses.append("unclear")
                    res["notes"].append(f"could not read {label} citation {cit!r}")
                    continue
                key = who or b["for"]
                by_for.setdefault(key, {"for": key, "readings": [], "only_on": note})
                by_for[key]["readings"].append(r)
        res["status"] = ("unclear" if "unclear" in statuses else
                         "proper" if "proper" in statuses else "of the day")
        for s in by_for.values():
            entry = {"for": s["for"], "readings": s["readings"]}
            if s["only_on"]:
                entry["only_on"] = s["only_on"]
            res["sets"].append(entry)
        out.append(res)
    return out


def title_case(name):
    """MCI writes great feasts in capitals; show them in ordinary case."""
    if not name or name.upper() != name:
        return name
    small = {"of", "the", "and", "in", "into", "to", "a", "at", "on", "for", "with", "from"}
    words = name.lower().split()
    out = []
    for i, w in enumerate(words):
        prev = words[i - 1] if i else ""
        keep_small = i and w in small and not prev.endswith(":")
        out.append(w if keep_small else "-".join(p[:1].upper() + p[1:] for p in w.split("-")))
    return " ".join(out)


def build_menaion(index_html, cache_dir, offline, sections, delay=0.4, log=print):
    parser = _MenaionIndex()
    parser.feed(index_html)
    days, relative_pages = {}, {}
    for d in parser.days:
        m = re.match(r"^(\w+) (\d+)$", d["label"])
        if m and m.group(1).lower() in MONTHS:
            key = f"{MONTHS.index(m.group(1).lower()) + 1:02d}-{int(m.group(2)):02d}"
            days[key] = {"commemorations": d["entries"], "href": d["href"]}
        elif d["href"]:
            relative_pages[d["href"]] = {"label": d["label"], "commemorations": d["entries"]}
    if len(days) < 360:
        raise ValueError(f"Menaion index lists only {len(days)} dates")

    out = {}
    for key in sorted(days):
        d = days[key]
        festal_line = re.compile(r"(?i)^(pre-?festive|post-?festive|leave-taking|forefeast)")
        saints_only = [c for c in d["commemorations"] if not festal_line.match(c["name"])]
        main = (saints_only or d["commemorations"] or [{"name": None}])[0]["name"]
        main = title_case(re.sub(r"\s*\([^)]*\d[^)]*\)\s*$", "", main)) if main else None
        item = {"url": (MENAION_URL + d["href"]) if d["href"] else MENAION_INDEX_URL,
                "commemorations": [{"name": title_case(c["name"]), "rank": c["rank"]}
                                   for c in d["commemorations"]],
                "liturgy": []}
        if d["href"]:
            cached = cache_dir and os.path.exists(os.path.join(cache_dir, "menaion", d["href"]))
            page = fetch(MENAION_URL + d["href"], cache_dir, os.path.join("menaion", d["href"]), offline)
            if not cached and not offline:
                time.sleep(delay)
            item["liturgy"] = parse_menaion_day(page, sections, main)
        else:
            item["no_page"] = True
        out[key] = item
    rel = {}
    for href, info in relative_pages.items():
        page = fetch(MENAION_URL + href, cache_dir, os.path.join("menaion", href), offline)
        rel[href] = {"url": MENAION_URL + href, "label": info["label"],
                     "commemorations": info["commemorations"],
                     "liturgy": parse_menaion_day(page, sections, info["commemorations"][0]["name"]
                                                  if info["commemorations"] else info["label"])}
    return out, rel


def section_index(moveable, festal):
    """(book, verses) -> '§n' for every Lectionary reading, to label Menaion citations."""
    idx = {}

    def walk(o):
        if isinstance(o, dict):
            if "book" in o and o.get("verses") and o.get("section"):
                idx.setdefault((o["book"], o["verses"]), o["section"])
                idx.setdefault((o["book"], re.sub(r"(?<=\d)[ab]\b", "", o["verses"])), o["section"])
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(moveable)
    walk(festal)
    return idx


# Menaion pages for the Saturdays/Sundays set relative to a feast -> Lectionary keys
RELATIVE_PAGES = {
    "10-11-17.html": "sunday_of_the_fathers_of_the_7th_ecumenical_council",
    "12-11-17.html": "sunday_of_the_holy_forefathers",
    "12-18-24.html": "sunday_before_the_nativity_the_holy_fathers",
    "12-26-31-Saturday.html": "saturday_after_the_nativity_of_the_lord",
    "12-26-31-Sunday.html": "sunday_after_the_nativity_of_the_lord",
    "01-07-13.html": "sunday_after_theophany",
    "07-13-19.html": "sunday_of_the_fathers_of_the_6_ecumenical_councils",
}


def _lit(sets):
    """Epistle/Gospel citations, normalized for comparison (',' = ';', no a/b letters)."""
    out = set()
    for st in sets:
        for r in st["readings"]:
            if r["label"] in ("Epistle", "Gospel") and r.get("verses"):
                v = re.sub(r"(?<=\d)[ab]\b", "", r["verses"]).replace(";", ",")
                out.add((r["label"], r["book"], v))
    return out


def discrepancies(festal, menaion, menaion_relative):
    """Where MCI's Menaion pages and MCI's Lectionary page disagree. readings.py follows
    the Lectionary (the official lectionary) and reports these."""
    found = []
    for key, entries in sorted(festal["fixed"].items()):
        lect = _lit([st for e in entries for st in e["sets"]])
        blocks = [b for b in menaion.get(key, {}).get("liturgy", []) if not b["optional"] and b["when"] == "any"]
        men = _lit([st for b in blocks for st in b["sets"]])
        if blocks and men and lect != men:
            found.append({"date": key, "lectionary": sorted(" ".join(x[1:]) for x in lect - men),
                          "menaion": sorted(" ".join(x[1:]) for x in men - lect),
                          "menaion_url": menaion[key]["url"], "followed": "lectionary"})
    for href, key in RELATIVE_PAGES.items():
        if href not in menaion_relative or key not in festal["relative"]:
            continue
        lect = _lit(festal["relative"][key]["sets"])
        men = _lit([st for b in menaion_relative[href]["liturgy"] for st in b["sets"]])
        if men and lect != men:
            found.append({"day": key, "lectionary": sorted(" ".join(x[1:]) for x in lect - men),
                          "menaion": sorted(" ".join(x[1:]) for x in men - lect),
                          "menaion_url": menaion_relative[href]["url"], "followed": "lectionary"})
    return found


def build(cache_dir=None, offline=False, log=print):
    page = fetch(LECTIONARY_URL, cache_dir, "Lectionary.html", offline)
    moveable, festal, corrections = parse_lectionary(page)
    sections = section_index(moveable, festal)
    index_html = fetch(MENAION_INDEX_URL, cache_dir, os.path.join("menaion", "index.html"), offline)
    menaion, menaion_relative = build_menaion(index_html, cache_dir, offline, sections, log=log)
    return {
        "source": LECTIONARY_URL,
        "menaion_source": MENAION_INDEX_URL,
        "publisher": "Metropolitan Cantor Institute, Byzantine Catholic Archeparchy of Pittsburgh",
        "built": dt.date.today().isoformat(),
        "notes": [
            "Weeks after Pentecost: week N is Monday-Saturday followed by the Nth Sunday after "
            "Pentecost, as on MCI's page.",
            "triodion: each key is the pre-Lenten Sunday and the weekdays that follow it "
            "(MCI's 34th, 35th and 36th weeks after Pentecost).",
            "great_fast: week N is Monday-Saturday followed by the Nth Sunday of the Great Fast.",
            "Readings labelled 'Vespers reading' are read at Vespers on the eve.",
            "festal.relative: a Saturday or Sunday that falls between the two dates of 'rule'.",
            "menaion: commemorations from MCI's Menaion index; 'liturgy' holds the Divine Liturgy "
            "Epistle/Gospel printed on that date's Menaion page ('of the day' = no proper readings).",
        ],
        "corrections": corrections,
        "discrepancies": discrepancies(festal, menaion, menaion_relative),
        "relative_pages": RELATIVE_PAGES,
        "moveable": moveable,
        "festal": festal,
        "menaion": menaion,
        "menaion_relative": menaion_relative,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "lectionary.json"))
    ap.add_argument("--cache", help="folder to keep downloaded pages in (and reuse)")
    ap.add_argument("--offline", action="store_true", help="use only pages already in --cache")
    args = ap.parse_args(argv)
    data = build(args.cache, args.offline)
    tmp = args.out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, args.out)
    n_saints = sum(1 for d in data["menaion"].values() for b in d["liturgy"] if b["status"] == "proper")
    print(f"wrote {args.out}: {len(data['moveable']['after_pentecost'])} weeks after Pentecost, "
          f"{len(data['festal']['fixed'])} fixed feasts, {len(data['festal']['relative'])} relative days, "
          f"{len(data['menaion'])} Menaion dates ({n_saints} with proper readings), "
          f"{len(data['corrections'])} corrections")


if __name__ == "__main__":
    sys.exit(main())

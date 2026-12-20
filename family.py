#!/usr/bin/env python3
"""This month's feast-day activities for the website's Family Corner, from Byzimom's ByziKids activities page.

https://www.byzimom.com/byzikids-magazine-extras lists, month by month, the feasts of the Church year with
Byzimom's crafts, recipes, coloring pages and printables for each. This reads it and writes docs/family.json
(served by GitHub Pages); the Family Corner page shows the current month from it, so it changes by itself on
the first of each month. Only titles and links are kept: everything links back to Byzimom.

The page is hand-made rich text, so the reading is careful: a feast starts at a dated line ("4th; Feast of
St. Barbara", "January 6: Theophany"), takes its first few links, and stops at anything that isn't plainly
part of it (an undated Sunday, a broken line, a new section after a separator). If the page can't be read
well, the last good docs/family.json is kept.

Run by .github/workflows/feeds.yml every morning. Uses only the Python standard library.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from html.parser import HTMLParser

PAGE = "https://www.byzimom.com/byzikids-magazine-extras"
USER_AGENT = "liturgy-music-bot/1.0 (Byzantine Catholic Louisiana; github.com/byzantineoutreachofacadiana-art)"
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]
M = "|".join(MONTHS)
MONTH_HEAD = re.compile(rf"^({M})(?: (\d{{4}}))?$")
DAY_HEAD = re.compile(rf"^(?:(?:{M}) )?(\d{{1,2}})(?:st|nd|rd|th)?(?:/\d{{1,2}}(?:st|nd|rd|th)?)?\s*[:;]\s*(.+?)[\s:;]*$")
BROKEN = re.compile(r"^\d{1,2}[a-z]{0,2}$")         # a date cut in two by the page's markup ("10t" + "h: St. Menas")
UNDATED = re.compile(r"^(Sunday|Saturday) of\b")     # moveable days: their date changes, so they're left out
SEPARATOR = re.compile(r"^\*{2,}$")
ALLOWED = re.compile(r"^https://(www\.byzimom\.com/(?!gift-shop)|[\w-]+\.usrfiles\.com/ugd/|docs\.google\.com/|drive\.google\.com/|mci\.archpitt\.org/)")
LINKS_PER_DAY = 4
# A link that reads like the start of another feast ("St. Xenia of Rome" under St. Athanasius) ends the current one,
# unless it names someone the current feast's lines already mention ("St. Basil Coloring Page" on January 1).
HEADING_LIKE = re.compile(r"^(?:Sts?\.\s|(?:Saint|Commemoration|Feast|Holy|Prophet|Apostle|\d+(?:st|nd|rd|th))\b)")
# Days dated by Pascha move from year to year: the website shows them only when the month is this year's.
MOVABLE = re.compile(r"Sunday|Saturday|Pascha|Great Fast|Great and Holy|Holy Week|Ascension|Pentecost|Lazarus|"
                     r"Bright|Thomas|Myrrh|Samaritan|Paralytic|Blind Man|Cheesefare|Meatfare|Publican|Prodigal", re.I)
COMMON = {"Feast", "Saint", "Holy", "Once", "Upon", "Coloring", "Page", "Recipe", "Story", "Icon", "Little", "Printable",
          "Crossword", "Sunday", "Great", "Lord", "Mother", "Father", "Commemoration", "Prophet", "Apostle", "Martyr",
          "With", "From", "Make", "Song", "Lyrics", "Activity", "Craft", "Maze"}


def names(text):
    return {w for w in re.findall(r"[A-Z][a-z]{3,}", text) if w not in COMMON}


class Tokens(HTMLParser):
    """The page as a list of ("text", words) and ("link", url, label), in reading order."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.href, self.label, self.block, self.skip = [], None, "", "", 0

    def flush(self):
        t = re.sub(r"[\s​\xa0]+", " ", self.block).strip()
        if t:
            self.out.append(("text", t))
        self.block = ""

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        if tag == "a":
            self.flush()
            self.href, self.label = dict(attrs).get("href"), ""
        if tag in ("p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "div", "br"):
            self.flush()

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip -= 1
        if tag == "a" and self.href is not None:
            self.out.append(("link", self.href, re.sub(r"[\s​\xa0]+", " ", self.label).strip()))
            self.href = None
        if tag in ("p", "h1", "h2", "h3", "h4", "h5", "h6", "li"):
            self.flush()

    def handle_data(self, data):
        if self.skip:
            return
        if self.href is not None:
            self.label += data
        else:
            self.block += data


def read_months(page):
    p = Tokens()
    p.feed(page)
    p.flush()
    toks = p.out
    months, cur, day = {}, None, None
    for i, t in enumerate(toks):
        if t[0] == "text":
            text = t[1]
            m = MONTH_HEAD.match(text)
            if m:
                cur = {"label": text, "days": []}
                months[MONTHS.index(m.group(1)) + 1] = cur
                day = None
                continue
            if cur is None:
                continue
            m = DAY_HEAD.match(text)
            if m and 1 <= int(m.group(1)) <= 31:
                title = re.sub(r"\s*\(Western\)", "", m.group(2)).strip()  # our calendar keeps the Western Pascha
                if len(title) < 4 or re.search(r"(\b(of|the|and|St\.?)|&)$", title) or "(Eastern)" in title:
                    day = None  # a heading cut in two by the markup, or a day dated by the Eastern Pascha
                    continue
                day = {"day": int(m.group(1)), "title": title, "links": [], "names": names(title)}
                if MOVABLE.search(title):
                    day["movable"] = True
                cur["days"].append(day)
            elif BROKEN.match(text) or UNDATED.match(text) or (SEPARATOR.match(text) and day and day["links"]):
                day = None
            elif day is not None:
                day["names"] |= names(text)
        elif MONTH_HEAD.match(t[2] or ""):
            m = MONTH_HEAD.match(t[2])
            cur = {"label": t[2], "days": []}
            months[MONTHS.index(m.group(1)) + 1] = cur
            day = None
        elif day is not None and len(day["links"]) < LINKS_PER_DAY:
            url = urllib.parse.urljoin(PAGE, (t[1] or "").strip())
            label = t[2].strip(" :;,")
            # a word cut in two by the markup: "Once Upon a Saint Stor" + "y"
            nxt = toks[i + 1] if i + 1 < len(toks) else None
            if nxt and nxt[0] == "text" and re.fullmatch(r"[a-z]{1,2}", nxt[1]):
                label += nxt[1]
            if HEADING_LIKE.match(label) and not (names(label) & day["names"]):
                day = None
                continue
            seen = [(x["url"], x["label"]) for x in day["links"]]
            if re.search(r"[A-Za-z]{3}", label) and ALLOWED.match(url) and all(url != u and label != lab for u, lab in seen):
                day["links"].append({"label": label, "url": url})
    for mo in months.values():  # keep the feasts that have something to offer, in date order
        mo["days"] = sorted([{k: d[k] for k in ("day", "title", "movable", "links") if k in d} for d in mo["days"] if d["links"]],
                            key=lambda d: d["day"])
    return months


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="docs/family.json")
    ap.add_argument("--page-file", help="read a saved copy of the page instead (for testing)")
    args = ap.parse_args()
    if args.page_file:
        page = open(args.page_file, encoding="utf-8", errors="replace").read()
    else:
        req = urllib.request.Request(PAGE, headers={"User-Agent": USER_AGENT})
        page = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", errors="replace")
    months = read_months(page)
    this_month = dt.date.today().month
    have = len(months.get(this_month, {}).get("days", []))
    if len([m for m in months.values() if m["days"]]) < 6 or have < 2:
        print(f"family.json: not updated: the page read badly ({len(months)} months, {have} feasts this month)", file=sys.stderr)
        return 0  # keep the last good file; the Family Corner page still links Byzimom
    data = {"source": PAGE, "months": {str(k): months[k] for k in sorted(months)}}
    text = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    old = open(args.out, encoding="utf-8").read() if os.path.exists(args.out) else None
    if old != text:
        os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
    print(f"{args.out}: {'written' if old != text else 'unchanged'}, {len(months)} months, "
          f"{sum(len(m['days']) for m in months.values())} feasts")
    return 0


if __name__ == "__main__":
    sys.exit(main())

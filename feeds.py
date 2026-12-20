#!/usr/bin/env python3
"""Calendar feeds (iCalendar) that people can subscribe to in Google Calendar, Apple Calendar or Outlook.

GitHub Pages serves them from docs/calendar/ (the Wix website can't serve .ics files):

  acadiana.ics      the Byzantine Outreach of Acadiana's Divine Liturgies and events, live from the Wix site
  st-nicholas.ics   St. Nicholas of Myra, New Orleans: Divine Liturgy every Sunday at 10:00 AM, and the
                    Presanctified Liturgy on the Wednesdays of the Great Fast at 6:00 PM (as the website says)
  church-year.ics   every day: the feast or saint, the readings (readings.py) and the fasting, by the rules
                    on the website's Pray page (fasting() below follows fastFor() in the website's site.js)

The website's Calendar page links to them. .github/workflows/feeds.yml runs this every day, so a Liturgy
added, moved or cancelled in Wix reaches subscribers within a day or so (calendar apps re-read a feed on
their own schedule, from a few hours to a day).

Uses only the Python standard library. Run `python3 feeds.py --help`.
"""
import argparse
import datetime as dt
import os
import re
import sys

import readings
from liturgy_music import LOCAL, wix_events_with_visitor_access

SITE = "https://www.byzantinecatholiclouisiana.com"
UID_DOMAIN = "byzantinecatholiclouisiana.com"
# DTSTAMP is required on every event. A fixed value keeps the files unchanged until their content changes.
STAMP = "20261220T000000Z"

VTIMEZONE = [
    "BEGIN:VTIMEZONE", "TZID:America/Chicago",
    "BEGIN:DAYLIGHT", "TZOFFSETFROM:-0600", "TZOFFSETTO:-0500", "TZNAME:CDT",
    "DTSTART:19700308T020000", "RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=2SU", "END:DAYLIGHT",
    "BEGIN:STANDARD", "TZOFFSETFROM:-0500", "TZOFFSETTO:-0600", "TZNAME:CST",
    "DTSTART:19701101T020000", "RRULE:FREQ=YEARLY;BYMONTH=11;BYDAY=1SU", "END:STANDARD",
    "END:VTIMEZONE",
]


# ---------------------------------------------------------------- iCalendar writing
def esc(text):
    """TEXT value escaping (RFC 5545, 3.3.11)."""
    return (str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def fold(line):
    """Lines longer than 75 octets continue on the next line after one space, never inside a UTF-8 character."""
    out, cur, size = [], "", 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > (75 if not out else 74):
            out.append(cur)
            cur, size = "", 0
        cur += ch
        size += n
    out.append(cur)
    return "\r\n ".join(out)


def calendar(name, description, events):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Byzantine Catholic Louisiana//Calendar feeds//EN",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "X-WR-CALNAME:" + esc(name), "X-WR-CALDESC:" + esc(description),
             "X-WR-TIMEZONE:America/Chicago", "REFRESH-INTERVAL;VALUE=DURATION:PT12H", "X-PUBLISHED-TTL:PT12H"]
    lines += VTIMEZONE
    for e in events:
        lines += ["BEGIN:VEVENT"] + e + ["END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "".join(fold(x) + "\r\n" for x in lines)


def local_time(d):
    return d.strftime("%Y%m%dT%H%M%S")


def timed_event(uid, start, end, summary, location, description, url="", extra=()):
    e = ["UID:" + uid, "DTSTAMP:" + STAMP, "DTSTART;TZID=America/Chicago:" + local_time(start),
         "DTEND;TZID=America/Chicago:" + local_time(end), "SUMMARY:" + esc(summary)]
    if location:
        e.append("LOCATION:" + esc(location))
    e.append("DESCRIPTION:" + esc(description))
    if url:
        e.append("URL:" + url)
    return e + list(extra)


# ---------------------------------------------------------------- Acadiana: the Wix events
def acadiana_events(events):
    out = []
    for e in events:
        when = e.get("dateAndTimeSettings") or {}
        if e.get("status") not in ("UPCOMING", "STARTED") or when.get("dateAndTimeTbd") or not when.get("startDate"):
            continue
        start = dt.datetime.fromisoformat(when["startDate"].replace("Z", "+00:00")).astimezone(LOCAL)
        end = (dt.datetime.fromisoformat(when["endDate"].replace("Z", "+00:00")).astimezone(LOCAL)
               if when.get("endDate") else start + dt.timedelta(hours=2))
        loc = e.get("location") or {}
        address = (loc.get("address") or {}).get("formattedAddress") or ""
        place = ", ".join(x for x in (loc.get("name"), address) if x)
        url = f"{SITE}/event.html?e={e['slug']}" if e.get("slug") else f"{SITE}/calendar.html"
        text = (e.get("shortDescription") or "").strip()
        text = (text + "\n\n" if text else "") + "Details and RSVP: " + url
        out.append((start, timed_event(f"wix-event-{e['id']}@{UID_DOMAIN}", start, end, e.get("title") or "Divine Liturgy",
                                       place, text, url)))
    return [x[1] for x in sorted(out, key=lambda x: x[0])]


# ---------------------------------------------------------------- St. Nicholas of Myra
NICHOLAS_PLACE = "St. Nicholas of Myra Byzantine Catholic Church, 2435 South Carrollton Avenue, New Orleans, LA 70118"


def st_nicholas_events(today):
    first = dt.datetime(2026, 1, 4, 10, 0)  # a Sunday; the weekly rule carries it on
    events = [timed_event(
        f"st-nicholas-sunday-liturgy@{UID_DOMAIN}", first, first + dt.timedelta(minutes=75),
        "Divine Liturgy at St. Nicholas of Myra", NICHOLAS_PLACE,
        "Every Sunday at 10:00 AM; visitors are welcome. On holy days the times vary: please contact the parish "
        "(stnicholasnola@yahoo.com).\n\nPlan a visit: " + SITE + "/visit.html",
        SITE + "/visit.html", ["RRULE:FREQ=WEEKLY;BYDAY=SU"])]
    # The Liturgy of the Presanctified Gifts on the Wednesdays of the Great Fast (Pure Monday = Pascha - 48 days).
    for year in (today.year, today.year + 1):
        p = readings.pascha(year)
        for back in (46, 39, 32, 25, 18, 11):
            day = p - dt.timedelta(days=back)
            start = dt.datetime(day.year, day.month, day.day, 18, 0)
            events.append(timed_event(
                f"st-nicholas-presanctified-{day:%Y%m%d}@{UID_DOMAIN}", start, start + dt.timedelta(minutes=75),
                "Presanctified Liturgy at St. Nicholas of Myra", NICHOLAS_PLACE,
                "The Liturgy of the Presanctified Gifts, on the Wednesdays of the Great Fast at 6:00 PM.\n\n"
                "Plan a visit: " + SITE + "/visit.html", SITE + "/visit.html"))
    return events


# ---------------------------------------------------------------- the Church year
def fasting(d):
    """One day's fasting, as the website's Pray page gives it: fastFor() in site.js, line for line.
    Returns the same four fields: free, special, required, tradition."""
    y, md = d.year, d.strftime("%m-%d")
    o = (d - readings.pascha(y)).days
    wd = (d.weekday() + 1) % 7  # as JavaScript counts: Sunday 0 ... Saturday 6
    r = {"free": "", "special": "", "required": "", "tradition": ""}

    def weekend(x):  # a Saturday or Sunday eve is kept on the Friday before
        w = (x.weekday() + 1) % 7
        return x - dt.timedelta(days=1) if w == 6 else x - dt.timedelta(days=2) if w == 0 else x

    if md == "09-14":
        r["special"] = "the Exaltation of the Holy Cross"
    if weekend(dt.date(y, 12, 24)) == d:
        r["special"] = "the eve of the Nativity" + ("" if md == "12-24" else ", kept today because it falls on a weekend")
    if weekend(dt.date(y, 1, 5)) == d:
        r["special"] = "the eve of the Theophany" + ("" if md == "01-05" else ", kept today because it falls on a weekend")
    if not r["special"]:
        if -69 <= o <= -64:
            r["free"] = "the week after the Sunday of the Publican and the Pharisee"
        elif 1 <= o <= 6:
            r["free"] = "Bright Week"
        elif 50 <= o <= 55:
            r["free"] = "the week after Pentecost"
        elif md >= "12-25" or md <= "01-04":
            r["free"] = "the Christmas season"
        if r["free"]:
            return r
    day = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"][wd]
    if o == -48:
        r["required"] = "Strict abstinence: no meat, eggs or dairy (Pure Monday, the first day of the Great Fast)."
    elif o == -2:
        r["required"] = "Strict abstinence: no meat, eggs or dairy (Great and Holy Friday)."
    elif -48 <= o <= -1 and wd in (3, 5):
        r["required"] = "No meat (a " + day + " of the Great Fast)."
    elif wd == 5:
        r["required"] = "No meat, or another act of penance (Friday)."
    strict_day = wd in (1, 3, 5)
    if -48 <= o <= -1:
        if o == -7:
            r["tradition"] = "Palm Sunday: fish, wine and oil are allowed."
        elif md == "03-25":
            r["tradition"] = "The Annunciation: fish, wine and oil are allowed."
        elif o == -1:
            r["tradition"] = "Holy Saturday: strict abstinence, without oil."
        elif wd in (0, 6):
            r["tradition"] = "Great Fast: strict abstinence, but two meals, with wine and oil."
        elif md in ("02-24", "03-09", "03-24", "03-26") or o in (-18, -17):
            r["tradition"] = "Great Fast: strict abstinence; wine and oil are allowed today."
        else:
            r["tradition"] = "Great Fast: strict abstinence, eating only in the evening."
    elif -55 <= o <= -49:
        r["tradition"] = "Cheese-fare week: meat is set aside; eggs and dairy are still eaten."
    elif "11-15" <= md <= "12-24":
        r["tradition"] = "Nativity Fast: strict abstinence today." if strict_day else "Nativity Fast: a lighter day; wine and oil are allowed."
    elif o >= 57 and md <= "06-28":
        r["tradition"] = "Apostles\u2019 Fast: strict abstinence today." if strict_day else "Apostles\u2019 Fast: a lighter day; wine and oil are allowed."
    elif "08-01" <= md <= "08-14":
        r["tradition"] = ("Dormition Fast: wine and oil are allowed today." if wd in (0, 6) or md == "08-06"
                          else "Dormition Fast: strict abstinence today.")
    elif wd == 3:
        r["tradition"] = "Wednesday: many also abstain from meat."
    return r


def fasting_lines(f):
    """The fasting as the Pray page words it."""
    if f["free"]:
        return ["No fasting today: it\u2019s " + f["free"] + "."]
    out = []
    if f["special"]:
        out.append("A day of fast and abstinence: " + f["special"] + ".")
    if f["required"]:
        out.append("Asked of all: " + f["required"])
    if f["tradition"]:
        out.append("By tradition: " + f["tradition"])
    return out or ["No fast today."]


def fasting_tag(f):
    """A few words for the event title on the days that matter most."""
    if f["required"].startswith("Strict"):
        return "strict fast"
    if f["special"]:
        return "fast and abstinence"
    if f["required"].startswith("No meat (a"):
        return "no meat"
    return ""


def display(name):
    """A saint's name without the year in brackets: "Athanasius (373) and Cyril" -> "Athanasius and Cyril"."""
    return re.sub(r"\s*\((?:c\. ?)?\d[^)]*\)", "", name or "").strip()


# Weekdays with only a number for a name ("Tuesday of the 3rd week of Pascha") take the first saint as their
# title; days with a name of their own (Clean Monday, Lazarus Saturday, Great and Holy Friday) keep it.
ORDINARY_DAY = re.compile(r"^(Mon|Tues|Wednes|Thurs|Fri|Satur)day (of the \d+(st|nd|rd|th) week "
                          r"(after Pentecost|of the Great Fast|of Pascha)|after the [A-Za-z ]*Sunday[A-Za-z ]*)$")

RELATIONS = [("replaces", "in place of the day\u2019s readings"), ("in addition", "also read; a parish may read one set or both"),
             ("optional", "only where this saint is celebrated")]


def church_year_events(start, end):
    events = []
    for day in readings.days(start, (end - start).days + 1):
        d = dt.date.fromisoformat(day["date"])
        sets = [s for s in day.get("sets") or [] if any(r.get("cite") for r in s.get("readings") or [])]
        saints = [display(s["name"] if isinstance(s, dict) else s) for s in day.get("saints") or []]
        feast, first = (day.get("feast") or "").lower(), ((sets[0].get("for") or "") if sets else "").lower()
        # the feast names the day when its readings take the day's place, as on the Pray page
        if day.get("feast") and first and (feast in first or first in feast):
            title = day["feast"]
        elif d.weekday() == 6 or not saints or not ORDINARY_DAY.match(day["day"]):
            title = day["day"]
        else:
            title = saints[0]
        f = fasting(d)
        tag = fasting_tag(f)
        text = []
        if title != day["day"]:
            text.append(day["day"])
        if day.get("tone"):
            text.append("Tone " + str(day["tone"]))
        if saints:
            text.append("We remember: " + "; ".join(saints))
        if sets:
            text.append("")
            text.append("Readings:")
            for i, s in enumerate(sets):
                if len(sets) > 1:
                    label = s.get("for") or ""
                    label = "Of the day" if label == "the day" else label[:1].upper() + label[1:]
                    rel = next((t for k, t in RELATIONS if i and (s.get("relation") or "").startswith(k)), "")
                    text.append(label + (" (" + rel + ")" if rel else "") + ":")
                text += [f"{r.get('label', '')}: {r['cite']}" for r in s.get("readings") or [] if r.get("cite")]
        if day.get("uncertain"):
            text.append("Please confirm the readings with your parish bulletin.")
        text.append("")
        text += fasting_lines(f)
        text.append("")
        text.append("Readings, saints, feasts and prayers: " + SITE + "/pray.html")
        nxt = d + dt.timedelta(days=1)
        events.append([f"UID:church-year-{d:%Y%m%d}@{UID_DOMAIN}", "DTSTAMP:" + STAMP,
                       f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{nxt:%Y%m%d}",
                       "SUMMARY:" + esc(title + (" \u00b7 " + tag if tag else "")),
                       "DESCRIPTION:" + esc("\n".join(text)), "URL:" + SITE + "/pray.html", "TRANSP:TRANSPARENT"])
    return events


def church_year_window(today):
    """From the first of last month to the end of the month a year ahead, so the file changes once a month."""
    start = (today.replace(day=1) - dt.timedelta(days=1)).replace(day=1)
    y, m = today.year + 1, today.month + 1
    if m > 12:
        y, m = y + 1, 1
    return start, dt.date(y, m, 1) - dt.timedelta(days=1)


# ---------------------------------------------------------------- main
def write(path, text):
    old = open(path, encoding="utf-8", newline="").read() if os.path.exists(path) else None
    if old != text:
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
    print(f"{path}: {'written' if old != text else 'unchanged'}, {text.count('BEGIN:VEVENT')} events")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="docs/calendar", help="folder for the .ics files")
    ap.add_argument("--events-file", help="read the Wix events from this JSON file instead of the site (for testing)")
    ap.add_argument("--today", help="pretend today is this date (YYYY-MM-DD), for testing")
    args = ap.parse_args()
    today = dt.date.fromisoformat(args.today) if args.today else dt.datetime.now(LOCAL).date()
    os.makedirs(args.out, exist_ok=True)

    start, end = church_year_window(today)
    write(os.path.join(args.out, "church-year.ics"), calendar(
        "Byzantine Catholic Church year",
        "Each day's feast or saint with its Scripture readings and fasting. Byzantine Catholic Metropolitan Church "
        "of Pittsburgh (Gregorian calendar). From byzantinecatholiclouisiana.com",
        church_year_events(start, end)))
    write(os.path.join(args.out, "st-nicholas.ics"), calendar(
        "St. Nicholas of Myra (New Orleans)",
        "Divine Liturgy at St. Nicholas of Myra Byzantine Catholic Church in New Orleans. From byzantinecatholiclouisiana.com",
        st_nicholas_events(today)))

    failed = False
    try:
        if args.events_file:
            import json
            events = json.load(open(args.events_file, encoding="utf-8"))
        elif os.environ.get("WIX_CLIENT_ID"):
            events = wix_events_with_visitor_access(os.environ["WIX_CLIENT_ID"])
        else:
            raise RuntimeError("set WIX_CLIENT_ID (the Wix site's public client) or pass --events-file")
        write(os.path.join(args.out, "acadiana.ics"), calendar(
            "Byzantine Outreach of Acadiana",
            "Divine Liturgies and events of the Byzantine Outreach of Acadiana in Grand Coteau (Louisiana). "
            "From byzantinecatholiclouisiana.com",
            acadiana_events(events)))
    except Exception as exc:  # keep the last good feed rather than an empty one
        print(f"acadiana.ics: not updated ({exc.__class__.__name__}: {exc})", file=sys.stderr)
        failed = True
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

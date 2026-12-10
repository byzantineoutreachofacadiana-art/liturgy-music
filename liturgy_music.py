#!/usr/bin/env python3
"""Find the music for the next Divine Liturgies of St. Nicholas of Myra and the
Byzantine Outreach of Acadiana, and write it for the website and as Facebook drafts.

Sources (both from the Metropolitan Cantor Institute of the Byzantine Catholic
Archeparchy of Pittsburgh, linked, never copied):
  - the liturgical calendar: each day's name, tone and Divine Liturgy sheet music
  - the recorded music page: recordings of each Sunday tone, feast and Sunday

Liturgy dates: St. Nicholas celebrates every Sunday; the Outreach's Liturgies are
the upcoming events on the Wix site (or a saved events file when testing).

Uses only the Python standard library, plus `pdftotext` (poppler-utils) to read
the sheet music. Run `python3 liturgy_music.py --help`.
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

MCI = "https://mci.archpitt.org/"
CALENDAR = MCI + "LiturgicalCalendar{year}.html"
RECORDINGS = MCI + "RecordedMusic.html"
USER_AGENT = "liturgy-music-bot/1.0 (Byzantine Catholic Louisiana; github.com/byzantineoutreachofacadiana-art)"
LOCAL = ZoneInfo("America/Chicago")
# the page visitors see the music on; set MUSIC_PAGE_URL once the new website is live
# (e.g. https://www.byzantinecatholiclouisiana.com/calendar.html#music)
SITE = os.environ.get("MUSIC_PAGE_URL", "").strip()

COMMUNITIES = {
    "st-nicholas": {
        "name": "St. Nicholas of Myra",
        "place": "St. Nicholas of Myra, 2435 South Carrollton Avenue, New Orleans",
        "time": "10:00 AM",
    },
    "acadiana": {
        "name": "Byzantine Outreach of Acadiana",
        "place": "Grand Coteau Retreat Center, Regis Room (1st floor), Grand Coteau",
        "time": "5:00 PM",
    },
}

PARTS = ("Troparion", "Kontakion", "Prokeimenon", "Alleluia")
# the music sung at every Divine Liturgy, in the order of the service (recording group names)
EVERY_LITURGY = [
    ("First Antiphon or typical psalm", "First Antiphon"),
    ("Second Antiphon or typical psalm", "Second Antiphon"),
    ("Third Antiphon or the Beatitudes", "Third Antiphon"),
    ("Entrance Hymn", "Entrance Hymn"),
    ('Thrice-Holy Hymn, or Trisagion ("Holy God, holy and mighty")', "Holy God (Trisagion)"),
    ("The Cherubikon (Cherubic Hymn)", "Cherubic Hymn"),
    ('Anamnesis Acclamation ("We praise you, we bless you")', "We praise you, we bless you"),
    ('The Lord\'s Prayer ("Our Father")', "Our Father"),
    ("Communion Hymn", "Communion Hymn"),
    ('"Blessed be the name of the Lord"', "Blessed be the name of the Lord"),
    ('Intonation for the Living ("Many Years")', "Many Years"),
]
# words that don't tell one day from another when matching day names to recording groups
STOP = {"the", "of", "and", "a", "an", "our", "in", "on", "to", "for", "sunday", "sundays"}


# ---------------------------------------------------------------- fetching
_CACHE = {}


def fetch(url, binary=False):
    if url not in _CACHE:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=60) as r:
            _CACHE[url] = r.read()
    data = _CACHE[url]
    return data if binary else data.decode("utf-8", errors="replace")


def text_of(fragment):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def words(name):
    return {w for w in re.findall(r"[a-z0-9]+", name.lower().replace("-", " ")) if w not in STOP}


# ---------------------------------------------------------------- the liturgical calendar
def read_calendar(year):
    """{date: {"day", "tone", "sheet_music"}} for every day the year's calendar lists."""
    page = fetch(CALENDAR.format(year=year))
    days = {}
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S | re.I):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S | re.I)
        if len(cells) < 5:
            continue
        try:
            date = dt.datetime.strptime(f"{text_of(cells[0])} {year}", "%B %d %Y").date()
        except ValueError:
            continue
        names = [text_of(s) for s in re.findall(r"<strong>(.*?)</strong>", cells[4], re.S | re.I)]
        tone = text_of(cells[2])
        sheet = None
        for href, label in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', cells[4], re.S | re.I):
            if "divine liturgy" in text_of(label).lower():
                sheet = urllib.request.urljoin(CALENDAR.format(year=year), href)
        days[date] = {"day": "; ".join(n for n in names if n) or text_of(cells[4]).split(" Vespers")[0],
                      "tone": int(tone) if tone.isdigit() else None, "sheet_music": sheet}
    return days


# ---------------------------------------------------------------- the recordings
def read_recordings():
    """[{"name", "items": [(label, url)]}] for the Divine Liturgy recordings, in page order."""
    page = fetch(RECORDINGS)
    start, end = page.find("The Divine Liturgies"), page.find("The Liturgy of the Presanctified Gifts")
    section = page[start:end] if start >= 0 and end > start else page
    groups, current = [], None
    # a list item without links names a day or feast; the list items after it hold its recordings
    for m in re.finditer(r"<li>((?:(?!</?li>).)*?)</li>", section, re.S | re.I):
        inner = m.group(1)
        links = re.findall(r"<a[^>]+href=\"([^\"]+\.mp3)\"[^>]*>(.*?)</a>", inner, re.S | re.I)
        if links:
            if current is not None:
                current["items"] += [(text_of(label), urllib.request.urljoin(RECORDINGS, href)) for href, label in links]
        elif "href=" not in inner:
            current = {"name": text_of(inner), "items": []}
            groups.append(current)
    return [g for g in groups if g["items"]]


def find_group(groups, name):
    return next((g for g in groups if g["name"] == name), None)


MONTHS = ("January February March April May June July August September October November December").split()
DATE_IN_NAME = re.compile(r"\(\s*(%s)\s+(\d+)\s*\)" % "|".join(MONTHS))


def group_words(name):
    """A group's name without its date or page references, as matching words."""
    name = DATE_IN_NAME.sub(" ", name)
    name = re.sub(r"\s+-\s+music in.*$", "", name)
    return words(name)


def feast_date(name, year):
    m = DATE_IN_NAME.search(name)
    return dt.date(year, MONTHS.index(m.group(1)) + 1, int(m.group(2))) if m else None


def recording(group, part, subject=""):
    """The group's recording of a part (Troparion, Kontakion, ...), or None.
    A label like "Kontakion- Prokeimenon" counts for both parts; with several
    recordings of a part ("Troparion of Basil"), the one naming the subject wins."""
    if not group:
        return None
    found = []
    for label, url in group["items"]:
        segments = [s.strip().lower() for s in re.split(r"\s*-\s*", label)]
        if any(s.startswith(part.lower()) for s in segments):
            found.append((label, url))
    if len(found) > 1 and subject:
        for label, url in found:
            if words(subject) & words(label):
                return url
    return found[0][1] if found else None


def special_groups(groups):
    skip = set(dict(EVERY_LITURGY)) | {"Setting A (Mukačevo melodies)", "Setting B (Prešov melodies)", "Evening Prokeimenon"}
    return [g for g in groups if not g["name"].startswith("Sunday Tone") and g["name"] not in skip]


def match_subject(groups, subject, day_name, date, aliases):
    """The recording group for a proper's subject ("Forefathers", "Nativity", ...), or None when unsure."""
    for key, target in aliases.items():
        if key.lower() in subject.lower():
            return find_group(groups, target)
    want = words(subject)
    if not want:
        return None
    candidates = [g for g in special_groups(groups) if want <= group_words(g["name"])]
    if len(candidates) > 1:
        # prefer a feast whose date is near this Liturgy (its after-feast runs up to about a week)
        near = [g for g in candidates if (d := feast_date(g["name"], date.year)) and -2 <= (date - d).days <= 9]
        if near:
            candidates = near
    if len(candidates) > 1:
        in_day = [g for g in candidates if group_words(g["name"]) <= words(day_name)]
        if in_day:
            candidates = in_day
    if len(candidates) > 1:
        fewest = min(len(group_words(g["name"])) for g in candidates)
        candidates = [g for g in candidates if len(group_words(g["name"])) == fewest]
    return candidates[0] if len(candidates) == 1 else None


def day_group(groups, day_name, date, aliases):
    """The recording group for the day itself (used when the sheet music isn't posted yet)."""
    for key, target in aliases.items():
        if key.lower() in day_name.lower():
            return find_group(groups, target)
    day_words = words(day_name)
    best, best_size = None, 0
    for g in special_groups(groups):
        gw = group_words(g["name"])
        if feast_date(g["name"], date.year) == date:
            return g
        if gw and gw <= day_words and (len(gw) >= 2 or gw == day_words) and len(gw) > best_size:
            best, best_size = g, len(gw)
    return best


# ---------------------------------------------------------------- the day's sheet music
HEADING = re.compile(r"^\s*(Troparion|Kontakion|Prokeimenon|Alleluia)s?\b\s*(?:of\s+(?:the\s+)?(.*?))?\s*(?:[-–]\s*Tone\s+(\d))?\s*(?:\(.*)?:?\s*$", re.I)


COMMUNION = re.compile(r"Communion Hymns?\b", re.I)


def sheet_music_parts(url):
    """([(part, subject, tone)], [(subject, psalm)]): the propers and the Communion Hymns
    the day's Divine Liturgy sheet music lists, in order."""
    with tempfile.TemporaryDirectory() as tmp:
        pdf, txt = os.path.join(tmp, "dl.pdf"), os.path.join(tmp, "dl.txt")
        with open(pdf, "wb") as fh:
            fh.write(fetch(url, binary=True))
        subprocess.run(["pdftotext", "-layout", pdf, txt], check=True, capture_output=True)
        lines = open(txt, encoding="utf-8", errors="replace").read().splitlines()
    parts, communions, seen = [], [], set()
    for raw in lines:
        line = re.split(r"\s{3,}", raw.strip(" \f\t"))[0]  # drop the page references at the right margin
        m = HEADING.match(line)
        if m and len(line) <= 90:
            part, subject, tone = m.group(1).title(), (m.group(2) or "").strip(" -–:"), m.group(3)
            key = (part, subject.lower(), tone)
            if key not in seen:
                seen.add(key)
                parts.append((part, subject, int(tone) if tone else None))
            continue
        if COMMUNION.search(line) and len(line) <= 140 and not line.rstrip().endswith("Hymns:"):
            who = re.search(r"\bfor (?:the )?(.+?)(?:,|\s+is\b|\s*\(|:|$)", line, re.I)
            psalm = re.search(r"\((Psalm[^)]*)\)", line)
            if who and who.group(1).lower() != "sunday":
                key = ("communion", who.group(1).lower())
                if key not in seen:
                    seen.add(key)
                    communions.append((who.group(1), psalm.group(1) if psalm else ""))
    return parts, communions


# ---------------------------------------------------------------- putting a Liturgy's music together
def music_for(date, calendar, groups, aliases):
    info = calendar.get(date)
    if not info:
        return {"day": None, "tone": None, "sheet_music": None, "provisional": True, "music": [],
                "note": "This date is not in the Cantor Institute's calendar yet."}
    tone, day = info["tone"], info["day"]
    tone_group = find_group(groups, f"Sunday Tone {tone}") if tone else None
    special = day_group(groups, day, date, aliases)
    music = []

    def add(title, url):
        music.append({"title": title, "recording": url})

    parts, communions = [], []
    if info["sheet_music"]:
        try:
            parts, communions = sheet_music_parts(info["sheet_music"])
        except (urllib.error.URLError, subprocess.CalledProcessError, OSError) as e:
            print(f"  could not read the sheet music for {date}: {e}", file=sys.stderr)
    if parts:
        for part, subject, part_tone in parts:
            title = f"{part} of the {subject}" if subject else part
            if part_tone:
                title += f" (Tone {part_tone})"
            if subject.lower().startswith("resurrection") or (not subject and date.weekday() == 6 and part_tone in (None, tone)):
                url = recording(find_group(groups, f"Sunday Tone {part_tone or tone}"), part)
            elif subject:
                url = recording(match_subject(groups, subject, day, date, aliases), part, subject)
            else:
                url = None  # a proper with no name, in another tone: listed, but not guessed
            add(title, url)
        provisional = False
    else:
        # no sheet music yet: the tone's music, with the day's own recordings in place of the tone's
        provisional = True
        if tone_group:
            add(f"Troparion of the Resurrection (Tone {tone})", recording(tone_group, "Troparion"))
        if special and recording(special, "Troparion"):
            add(f"Troparion ({special['name']})", recording(special, "Troparion"))
        for part in PARTS[1:]:
            if special and recording(special, part):
                add(f"{part} ({special['name']})", recording(special, part))
            elif tone_group:
                add(f"{part} of the Resurrection (Tone {tone})", recording(tone_group, part))
    if date.weekday() == 6:
        communion = find_group(groups, "Communion Hymn") or {"items": []}
        add("Communion Hymn for Sunday (“Praise the Lord from the heavens”)",
            next((u for label, u in communion["items"] if "sunday" in label.lower()), None))
    if not provisional:
        for subject, psalm in communions:
            title = f"Communion Hymn for the {subject}" + (f" ({psalm})" if psalm else "")
            add(title, recording(match_subject(groups, subject, day, date, aliases), "Communion", subject))
    elif special and recording(special, "Communion"):
        add(f"Communion Hymn ({special['name']})", recording(special, "Communion"))
    return {"day": day, "tone": tone, "sheet_music": info["sheet_music"], "provisional": provisional, "music": music,
            "note": "The sheet music for this day isn't posted yet, so this is the usual music for the day's tone; it may change." if provisional else ""}


def liturgical_day(liturgy, calendar):
    """Which day's music an Outreach Liturgy uses, from the day its event title names.
    Returns (date, note): its own date when the title matches the calendar (or names no day);
    the day before or after when the title names that one (a Saturday-evening Liturgy for
    Sunday, say); otherwise its own date, with a note asking someone to check."""
    date, title = liturgy["date"], liturgy.get("title") or ""
    named = words(title) - {m.lower() for m in MONTHS} - {"divine", "liturgy", "vigil", "liturgies"}
    named = {w for w in named if not w.isdigit()}
    if len(named) < 2:
        return date, ""

    def score(d):
        info = calendar.get(d)
        return len(named & words(info["day"])) / len(named) if info else 0

    if score(date) >= 0.6:
        return date, ""
    other = max((date + dt.timedelta(days=k) for k in (-1, 1)), key=score)
    if score(other) >= 0.6:
        return other, f"The event is titled \u201c{title}\u201d, so this is the music for {calendar[other]['day']} ({other:%B %-d})."
    listed = calendar.get(date, {}).get("day") or "nothing"
    return date, f"Check: the event is titled \u201c{title}\u201d, but the Cantor Institute's calendar lists {listed} for {date:%B %-d}."


# ---------------------------------------------------------------- which Liturgies are coming up
def sundays(start, count):
    first = start + dt.timedelta(days=(6 - start.weekday()) % 7)
    return [first + dt.timedelta(weeks=i) for i in range(count)]


def outreach_liturgies(events, start, end):
    """The Outreach's upcoming Liturgies from Wix event records (Events V3 shape)."""
    found = []
    for e in events:
        if e.get("status") not in ("UPCOMING", "STARTED"):
            continue
        when = (e.get("dateAndTimeSettings") or {}).get("startDate")
        if not when:
            continue
        local = dt.datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone(LOCAL)
        title = e.get("title", "")
        text = " ".join([title, e.get("shortDescription") or ""]).lower()
        if not ("liturg" in text or local.weekday() == 6) or re.search(r"meeting|zoom|party|potluck", text):
            continue
        if start <= local.date() <= end:
            loc = e.get("location") or {}
            found.append({"date": local.date(), "time": local.strftime("%-I:%M %p"), "title": title,
                          "place": loc.get("name") or COMMUNITIES["acadiana"]["place"]})
    return sorted(found, key=lambda x: x["date"])


def wix_events_with_visitor_access(client_id):
    """Upcoming events from the Wix site, read with a public (anonymous) visitor token."""
    req = urllib.request.Request("https://www.wixapis.com/oauth2/token", method="POST",
                                 data=json.dumps({"clientId": client_id, "grantType": "anonymous"}).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
    token = json.load(urllib.request.urlopen(req, timeout=60))["access_token"]
    body = {"query": {"filter": {"status": {"$in": ["UPCOMING", "STARTED"]}},
                      "sort": [{"fieldName": "dateAndTimeSettings.startDate", "order": "ASC"}],
                      "paging": {"limit": 100}}, "fields": ["DETAILS", "URLS"]}
    req = urllib.request.Request("https://www.wixapis.com/events/v3/events/query", method="POST",
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": token, "User-Agent": USER_AGENT})
    return json.load(urllib.request.urlopen(req, timeout=60)).get("events", [])


# ---------------------------------------------------------------- Facebook drafts
def facebook_draft(item, site):
    when = dt.date.fromisoformat(item["date"]).strftime("%A, %B %-d")
    lines = [f"Getting ready for Divine Liturgy on {when}, at {item['time']} at {item['place']}."]
    if item["day"]:
        lines[0] += f" It's the {item['day']}" + (f", Tone {item['tone']}." if item["tone"] else ".")
    lines += ["", "Listen ahead to the music we'll sing, so you can join in:"]
    for m in item["music"]:
        if m["recording"]:
            lines.append(f"\u2022 {m['title']}: {m['recording']}")
    if item["sheet_music"]:
        lines.append(f"\u2022 Sheet music: {item['sheet_music']}")
    lines.append("")
    if site:
        lines.append(f"All the music for our next Liturgies: {site}")
    lines.append("Recordings: Metropolitan Cantor Institute, Byzantine Catholic Archeparchy of Pittsburgh.")
    if item["provisional"]:
        lines.insert(0, "[Check before posting: the Cantor Institute hasn't posted this day's sheet music yet, so this is the usual music for the tone.]\n")
    if item.get("check"):
        lines.insert(0, f"[{item['check']}]\n")
    return "\n".join(lines)


def open_draft_issues(drafts, repo, token):
    """One GitHub issue per draft (label facebook-draft); skips titles that already exist."""
    api = f"https://api.github.com/repos/{repo}/issues"
    hdr = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": USER_AGENT}
    existing = json.load(urllib.request.urlopen(urllib.request.Request(api + "?state=all&labels=facebook-draft&per_page=100", headers=hdr), timeout=60))
    titles = {i["title"] for i in existing}
    for title, body in drafts:
        if title in titles:
            continue
        req = urllib.request.Request(api, method="POST", headers={**hdr, "Content-Type": "application/json"},
                                     data=json.dumps({"title": title, "body": body, "labels": ["facebook-draft"]}).encode())
        urllib.request.urlopen(req, timeout=60)
        print(f"  opened: {title}")


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="docs/music.json", help="where to write the website's data")
    ap.add_argument("--events-file", help="read the Outreach's events from this saved Wix events JSON instead of Wix")
    ap.add_argument("--today", help="pretend today is YYYY-MM-DD (for testing)")
    ap.add_argument("--weeks", type=int, default=9, help="how far ahead to look")
    ap.add_argument("--drafts-days", type=int, default=7, help="open Facebook drafts for Liturgies this many days ahead")
    ap.add_argument("--open-issues", action="store_true", help="open the Facebook drafts as GitHub issues (needs GITHUB_TOKEN, GITHUB_REPOSITORY)")
    args = ap.parse_args()

    today = dt.date.fromisoformat(args.today) if args.today else dt.datetime.now(LOCAL).date()
    end = today + dt.timedelta(weeks=args.weeks)
    aliases = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "aliases.json"), encoding="utf-8"))

    if args.events_file:
        raw = json.load(open(args.events_file, encoding="utf-8"))
        events = raw if isinstance(raw, list) else raw.get("events", [])
    elif os.environ.get("WIX_CLIENT_ID"):
        events = wix_events_with_visitor_access(os.environ["WIX_CLIENT_ID"])
    else:
        print("WARNING: no source for the Outreach's Liturgies (set WIX_CLIENT_ID); listing St. Nicholas only.", file=sys.stderr)
        events = []

    liturgies = [{"community": "st-nicholas", "date": d, "time": COMMUNITIES["st-nicholas"]["time"],
                  "place": COMMUNITIES["st-nicholas"]["place"], "title": ""} for d in sundays(today, args.weeks)]
    liturgies += [{"community": "acadiana", **x} for x in outreach_liturgies(events, today, end)]
    liturgies.sort(key=lambda x: (x["date"], x["community"]))

    calendar = {}
    for year in sorted({(l["date"] + dt.timedelta(days=k)).year for l in liturgies for k in (-1, 0, 1)}):
        try:
            calendar.update(read_calendar(year))
        except urllib.error.URLError as e:
            print(f"  calendar for {year} unavailable: {e}", file=sys.stderr)
    groups = read_recordings()

    items = []
    for l in liturgies:
        music_date, check = liturgical_day(l, calendar) if l["community"] == "acadiana" else (l["date"], "")
        item = {"community": l["community"], "communityName": COMMUNITIES[l["community"]]["name"],
                "date": l["date"].isoformat(), "time": l["time"], "place": l["place"], "event": l["title"],
                "musicFor": music_date.isoformat(), "check": check}
        item.update(music_for(music_date, calendar, groups, aliases))
        items.append(item)
        missing = [m["title"] for m in item["music"] if not m["recording"]]
        print(f"{item['date']} {l['community']:11s} {item['day'] or '?'} | tone {item['tone']} | "
              f"{'from the tone (no sheet music yet)' if item['provisional'] else 'from the sheet music'} | "
              f"{len(item['music']) - len(missing)} recordings" + (f" | no recording: {missing}" if missing else "")
              + (f"\n    NOTE: {check}" if check else ""))

    every = []
    for name, title in EVERY_LITURGY:
        g = find_group(groups, name)
        if g and g["items"]:
            every.append({"title": title, "recording": g["items"][0][1]})
    data = {"generated": dt.datetime.now(LOCAL).isoformat(timespec="minutes"),
            "source": {"name": "Metropolitan Cantor Institute, Byzantine Catholic Archeparchy of Pittsburgh",
                       "calendar": CALENDAR.format(year=today.year), "recordings": RECORDINGS},
            "everyLiturgy": every, "liturgies": items}
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    print(f"wrote {args.out}: {len(items)} Liturgies")

    drafts = []
    for item in items:
        if dt.date.fromisoformat(item["date"]) <= today + dt.timedelta(days=args.drafts_days):
            when = dt.date.fromisoformat(item["date"]).strftime("%A, %B %-d, %Y")
            drafts.append((f"Facebook draft: {when}, {item['communityName']}", facebook_draft(item, SITE)))
    if args.open_issues:
        open_draft_issues(drafts, os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"])
    else:
        for title, body in drafts:
            print(f"\n=== {title}\n{body}")


if __name__ == "__main__":
    main()

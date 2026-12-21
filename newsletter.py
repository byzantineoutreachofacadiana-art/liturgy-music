#!/usr/bin/env python3
"""A draft of next month's email update, for the website's subscribers, as a GitHub issue.

People sign up for email updates on byzantinecatholiclouisiana.com (Wix Forms puts them on the Wix mailing
list). From the 24th of each month this opens an issue labelled "email-draft" with next month's email:
the Divine Liturgies (Acadiana from the Wix events, St. Nicholas's weekly Liturgy), the month's great feasts
(the same list as the website's Pray page and Family Corner), fasting, and the Family Corner activities. A
person checks it, pastes it into Wix's email tool and sends it; this never sends anything itself. Until the
issue is closed, each run refreshes its text, so a Liturgy added in Wix later still makes it in.

Run by .github/workflows/feeds.yml every morning (after family.py). Uses only the Python standard library.

  python3 newsletter.py --month 2027-01          # print the January 2027 draft
  python3 newsletter.py --open-issue             # what the workflow runs (needs GITHUB_TOKEN, GITHUB_REPOSITORY)
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.request

import feeds
import readings
from liturgy_music import LOCAL, USER_AGENT, wix_events_with_visitor_access

SITE = feeds.SITE
LABEL = "email-draft"
OPEN_FROM_DAY = 24   # the draft for next month appears on this day of the month
FEASTS_PAGE = SITE + "/family.html"   # carries the website's feast list (src/data/feasts.json) as JSON


def month_days(year, month):
    d = dt.date(year, month, 1)
    while d.month == month:
        yield d
        d += dt.timedelta(days=1)


def day_name(d):
    return f"{d:%A}, {d:%B} {d.day}"


def next_month(today):
    return (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)


# ---------------------------------------------------------------- Liturgies
def acadiana_lines(events, year, month):
    out = []
    for e in events:
        when = e.get("dateAndTimeSettings") or {}
        if e.get("status") not in ("UPCOMING", "STARTED") or when.get("dateAndTimeTbd") or not when.get("startDate"):
            continue
        start = dt.datetime.fromisoformat(when["startDate"].replace("Z", "+00:00")).astimezone(LOCAL)
        if (start.year, start.month) != (year, month):
            continue
        url = f"{SITE}/event.html?e={e['slug']}" if e.get("slug") else f"{SITE}/calendar.html"
        time = start.strftime("%-I:%M %p")
        title = re.sub(rf"^{start:%B} {start.day}\s*[:,–-]\s*", "", e.get("title") or "") or "Divine Liturgy"  # "January 17: ..." -> "..."
        out.append((start, f"• {day_name(start.date())}, {time}: {title}\n  Details and RSVP: {url}"))
    return [line for _, line in sorted(out)]


def presanctified_days(year, month):
    p = readings.pascha(year)
    return [p - dt.timedelta(days=b) for b in (46, 39, 32, 25, 18, 11) if (p - dt.timedelta(days=b)).month == month]


# ---------------------------------------------------------------- feasts
def website_feasts(timeout=60):
    """The website's feast list: [{id, title, about, date "MM-DD" or movable (days from Pascha)}]."""
    req = urllib.request.Request(FEASTS_PAGE, headers={"User-Agent": USER_AGENT})
    page = urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8")
    m = re.search(r'<script type="application/json" id="family-feasts">(.*?)</script>', page, re.S)
    if not m:
        raise ValueError("no feast list on the Family Corner page")
    feasts = json.loads(m.group(1))
    if len(feasts) < 10:
        raise ValueError(f"only {len(feasts)} feasts on the Family Corner page")
    return feasts


def feast_date(f, year):
    if f.get("date"):
        mm, dd = map(int, f["date"].split("-"))
        return dt.date(year, mm, dd)
    if f.get("movable") is not None:
        return readings.pascha(year) + dt.timedelta(days=int(f["movable"]))
    return None


def feasts_in_month(feasts, year, month):
    out = []
    for f in feasts:
        d = feast_date(f, year)
        if d and d.month == month:
            out.append((d, f))
    return sorted(out, key=lambda x: x[0])


def lectionary_feasts(year, month):
    """If the website can't be read: the days whose own feast readings replace the day's (fixed feasts only)."""
    out = []
    for day in readings.days(f"{year}-{month:02d}-01", 31):
        d = dt.date.fromisoformat(day["date"])
        if d.month != month:
            break
        sets = [s for s in day.get("sets") or [] if any(r.get("cite") for r in s.get("readings") or [])]
        first, feast = ((sets[0].get("for") or "") if sets else "").lower(), (day.get("feast") or "").lower()
        if day.get("feast") and first and (feast in first or first in feast):
            out.append((d, {"title": day["feast"], "about": ""}))
    return out


# ---------------------------------------------------------------- fasting
def season(d):
    """The fasting season a day falls in, by the same rules as feeds.fasting() (so a feast inside the Great
    Fast, like the Annunciation, doesn't break it in two)."""
    o, md = (d - readings.pascha(d.year)).days, d.strftime("%m-%d")
    if -48 <= o <= -1:
        return "the Great Fast"
    if -55 <= o <= -49:
        return "Cheese-fare week (meat is set aside)"
    if "11-15" <= md <= "12-24":
        return "the Nativity Fast"
    if o >= 57 and md <= "06-28":
        return "the Apostles’ Fast"
    if "08-01" <= md <= "08-14":
        return "the Dormition Fast"
    return ""


def spans(days):
    """Runs of consecutive dates: [(first, last), ...]."""
    out = []
    for d in days:
        if out and (d - out[-1][1]).days == 1:
            out[-1][1] = d
        else:
            out.append([d, d])
    return out


def span_text(a, b):
    if a == b:
        return day_name(a)
    if a.month == b.month:
        return f"{a:%B} {a.day} to {b.day}"
    return f"{a:%B} {a.day} to {b:%B} {b.day}"


def fasting_lines(year, month):
    days = list(month_days(year, month))
    info = {d: feeds.fasting(d) for d in days}
    lines = []
    for name in sorted({season(d) for d in days} - {""}):
        for a, b in spans([d for d in days if season(d) == name]):
            lines.append((a, f"• {span_text(a, b)}: {name}."))
    for a, b in spans([d for d in days if info[d]["free"]]):
        lines.append((a, f"• {span_text(a, b)}: no fasting ({info[a]['free']})."))
    for d in days:
        f = info[d]
        if f["required"].startswith("Strict"):
            lines.append((d, f"• {day_name(d)}: strict abstinence, no meat, eggs or dairy "
                             f"({re.search(r'[(](.*)[)]', f['required']).group(1)})."))
        elif f["special"]:
            lines.append((d, f"• {day_name(d)}: a day of fast and abstinence ({f['special']})."))
    lines.sort(key=lambda x: x[0])
    out = [line for _, line in lines]
    if any(info[d]["required"].startswith("No meat (a") for d in days):
        out.append("• Wednesdays and Fridays of the Great Fast: no meat.")
    if any(info[d]["required"].startswith("No meat, or") for d in days):
        great_fast = any(info[d]["required"].startswith("No meat (a") for d in days)
        out.append(f"• {'Other Fridays' if great_fast else 'Fridays'}: no meat, or another act of penance.")
    return out


# ---------------------------------------------------------------- Family Corner
def family_titles(family, year, month):
    m = (family.get("months") or {}).get(str(month))
    if not m:
        return []
    same_year = m.get("label", "").endswith(str(year))
    titles = [d["title"].rstrip(".") for d in m.get("days") or [] if same_year or not d.get("movable")]
    return titles


# ---------------------------------------------------------------- the email
def draft(year, month, events, feasts, family):
    """Returns (subject, text, notes): notes are things to check before sending."""
    name = dt.date(year, month, 1).strftime("%B")
    notes = []
    first = dt.date(year, month, 1)
    paschal = 0 <= (first - readings.pascha(year)).days <= 38   # the Paschal greeting, until the Ascension
    out = ["Christ is risen! Indeed he is risen!" if paschal else "Glory to Jesus Christ!", "",
           f"Here is what is coming up in {name} in our two Byzantine Catholic communities.", "",
           "DIVINE LITURGY", "", "Byzantine Outreach of Acadiana (Grand Coteau)"]
    ac = acadiana_lines(events, year, month) if events is not None else []
    if ac:
        out += ac
    else:
        out.append(f"• Our {name} date isn’t on the calendar yet. See {SITE}/calendar.html")
        notes.append(f"No Acadiana Liturgy for {name} is in Wix Events yet"
                     + (" (Wix couldn't be reached)" if events is None else "") + ": add it, or keep the line that says so.")
    out += ["", "St. Nicholas of Myra (New Orleans)",
            "• Every Sunday at 10:00 AM. On holy days the times vary: please contact the parish (stnicholasnola@yahoo.com)."]
    pre = presanctified_days(year, month)
    if pre:
        out.append("• The Liturgy of the Presanctified Gifts, Wednesdays at 6:00 PM: " + ", ".join(f"{d:%B} {d.day}" for d in pre) + ".")
    out.append("")

    month_feasts = feasts_in_month(feasts, year, month) if feasts else lectionary_feasts(year, month)
    if not feasts:
        notes.append("The website's feast list couldn't be read, so the feasts come from the lectionary (fixed feasts only): check them.")
    if month_feasts:
        out += ["FEASTS THIS MONTH", ""]
        for d, f in month_feasts:
            out.append(f"• {day_name(d)}: {f['title']}")
            if f.get("about"):
                out.append("  " + html.unescape(f["about"]))
        out += [f"Readings, hymns and recordings for each feast: {SITE}/pray.html#feasts", ""]

    fasting = fasting_lines(year, month)
    if fasting:
        out += ["FASTING", ""] + fasting + [f"The full guide: {SITE}/pray.html#fasting", ""]

    out += ["FOR FAMILIES", ""]
    if family_titles(family or {}, year, month):
        out.append(f"Crafts, recipes and coloring pages from Byzimom’s ByziKids for {name}’s feast days, with ideas for "
                   f"keeping each feast at home, in our Family Corner: {SITE}/family.html")
    else:
        out.append(f"Ideas for keeping {name}’s feasts at home, in our Family Corner: {SITE}/family.html")
    out += ["", "EVERY DAY", "",
            f"Each day’s readings, saints and prayers: {SITE}/pray.html",
            f"Add our Liturgies and the Church year to your phone’s calendar: {SITE}/calendar.html#subscribe", "",
            f"Thank you for your prayers and support. To give: {SITE}/donate.html"]
    return f"Byzantine Catholic Louisiana: {name} {year}", "\n".join(out), notes


def issue_title(year, month):
    return f"Email draft: {dt.date(year, month, 1):%B} {year}"


def issue_body(subject, text, notes, year, month):
    name = f"{dt.date(year, month, 1):%B} {year}"
    parts = [f"**Next month's email update ({name})**, written by the bot from the website's calendar. "
             "Check it, then send it from Wix:", "",
             "1. In the Wix dashboard for Byzantine Catholic Louisiana, open **Marketing → Email Marketing** and create a new campaign "
             "(or duplicate last month's).",
             f"2. Subject: `{subject}`",
             "3. Copy the text in the box below (the copy button is at its top right) and paste it into the email.",
             "4. Send it to your subscribers. Wix adds the unsubscribe link itself.", "",
             "Wix's free email plan sends up to 200 emails a month.", ""]
    if notes:
        parts += ["**Check before sending:**"] + [f"- {n}" for n in notes] + [""]
    parts += ["```text", text, "```", "",
              "This draft is refreshed every morning until the issue is closed. Close it once the email has gone out."]
    return "\n".join(parts)


# ---------------------------------------------------------------- GitHub
def github(method, url, token, body=None):
    hdr = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": USER_AGENT}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        hdr["Content-Type"] = "application/json"
    return json.load(urllib.request.urlopen(urllib.request.Request(url, method=method, headers=hdr, data=data), timeout=60))


def publish(title, body, repo, token):
    api = f"https://api.github.com/repos/{repo}/issues"
    existing = [i for i in github("GET", api + f"?state=all&labels={LABEL}&per_page=100", token) if i["title"] == title]
    if not existing:
        github("POST", api, token, {"title": title, "body": body, "labels": [LABEL]})
        print(f"opened: {title}")
    elif existing[0]["state"] == "open" and existing[0]["body"] != body:
        github("PATCH", f"{api}/{existing[0]['number']}", token, {"body": body})
        print(f"refreshed: {title}")
    else:
        print(f"unchanged: {title} ({existing[0]['state']})")


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--month", help="write the draft for this month (YYYY-MM) instead of next month")
    ap.add_argument("--today", help="pretend today is this date (YYYY-MM-DD), for testing")
    ap.add_argument("--events-file", help="read the Wix events from this JSON file instead of Wix (for testing)")
    ap.add_argument("--family", default="docs/family.json", help="the Family Corner activities that family.py writes")
    ap.add_argument("--open-issue", action="store_true", help="open or refresh the GitHub issue (needs GITHUB_TOKEN, GITHUB_REPOSITORY)")
    args = ap.parse_args()
    today = dt.date.fromisoformat(args.today) if args.today else dt.datetime.now(LOCAL).date()
    if args.month:
        year, month = map(int, args.month.split("-"))
    elif today.day >= OPEN_FROM_DAY:
        year, month = next_month(today)
    else:
        print(f"Nothing to do: next month's draft appears from the {OPEN_FROM_DAY}th.")
        return

    try:
        if args.events_file:
            events = json.load(open(args.events_file, encoding="utf-8"))
        else:
            events = wix_events_with_visitor_access(os.environ["WIX_CLIENT_ID"])
    except Exception as exc:
        print(f"Wix events not read ({exc.__class__.__name__}: {exc})", file=sys.stderr)
        events = None
    try:
        feasts = website_feasts()
    except Exception as exc:
        print(f"website feast list not read ({exc.__class__.__name__}: {exc})", file=sys.stderr)
        feasts = None
    try:
        family = json.load(open(args.family, encoding="utf-8"))
    except Exception:
        family = None

    subject, text, notes = draft(year, month, events, feasts, family)
    if args.open_issue:
        publish(issue_title(year, month), issue_body(subject, text, notes, year, month),
                os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"])
    else:
        print("Subject:", subject)
        for n in notes:
            print("CHECK:", n)
        print()
        print(text)


if __name__ == "__main__":
    main()

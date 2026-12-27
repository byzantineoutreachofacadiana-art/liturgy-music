#!/usr/bin/env python3
"""Email the website's subscribers the readings and sheet music, five days before each Outreach of Acadiana Liturgy.

It reads what is already published (docs/music.json from this repository and the website's daily readings),
builds one email for the date, and sends it as a Wix Email Marketing campaign to the contacts who are
subscribed. Wix adds the unsubscribe link and keeps the list.

LITURGY_EMAIL_MODE says what a run may do:
  off   (default) print the email that is due; nothing is sent to Wix
  test  also send it to TEST_TO only, with "[TEST]" in the subject
  send  send it to the subscribers

Run by .github/workflows/liturgy-email.yml every morning. This repository's logs are public, so nothing here
prints an address, a contact or a reply from Wix. Uses only the Python standard library.

  python3 liturgy_email.py                          # what is due today
  python3 liturgy_email.py --date 2027-01-17 --html email.html   # look at one date's email
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = "https://www.byzantinecatholiclouisiana.com"
SITE_ID = "62c843e7-860d-4e6d-923c-95d07ef702d8"
API = "https://www.wixapis.com"
AGENT = "liturgy-email"
CENTRAL = ZoneInfo("America/Chicago")

DAYS_AHEAD = 5       # send this many days before the Liturgy ...
LATEST = 3           # ... and, if that morning's run failed, no later than this many days before
SKIP_READINGS = ("vespers", "matins")
DIRECTIONS = ("https://www.google.com/maps/search/?api=1&query="   # the same link as Plan a Visit
              "Grand+Coteau+Retreat+Center+313+E+MLK+Jr+Dr+Grand+Coteau+LA+70541")

BOOKS = ("genesis exodus leviticus numbers deuteronomy joshua judges ruth 1samuel 2samuel 1kings 2kings "
         "1chronicles 2chronicles ezra nehemiah tobit judith esther 1maccabees 2maccabees job psalms proverbs "
         "ecclesiastes songofsongs wisdom sirach isaiah jeremiah lamentations baruch ezekiel daniel - hosea joel "
         "amos obadiah jonah micah nahum habakkuk zephaniah haggai zechariah malachi matthew mark luke john acts "
         "romans 1corinthians 2corinthians galatians ephesians philippians colossians 1thessalonians "
         "2thessalonians 1timothy 2timothy titus philemon hebrews james 1peter 2peter 1john 2john 3john jude "
         "revelation").split()


def bible_url(cite):
    """The reading on bible.usccb.org (the same links as the website), or None if the citation isn't understood."""
    m = re.match(r"((?:[1-3] )?[A-Za-z][A-Za-z ]*?)\s+(\d+):(\d+)", cite)
    if m:
        book, chapter, verse = m.group(1), int(m.group(2)), int(m.group(3))
    else:  # one-chapter books are cited by verse only: "Jude 1–10"
        m = re.match(r"(Jude|Philemon|2 John|3 John|Obadiah)\s+(\d+)", cite, re.I)
        if not m:
            return None
        book, chapter, verse = m.group(1), 1, int(m.group(2))
    slug = re.sub(r"\s+", "", re.sub(r" of the apostles$", "", book.lower()))
    if slug not in BOOKS:
        return None
    number = BOOKS.index(slug) + 1   # the "-" holds place 35, which the USCCB numbering skips
    return f"https://bible.usccb.org/bible/{slug}/{chapter}#{number:02d}{chapter:03d}{verse:03d}"


def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


# ---------------------------------------------------------------- what is due
COMMUNITY = "acadiana"   # only the Outreach's Liturgies get an email (Michael, Dec 2026)


def due_dates(liturgies, today):
    """The Liturgy dates whose email should go out today."""
    dates = sorted({x["date"] for x in liturgies})
    return [d for d in dates if LATEST <= (dt.date.fromisoformat(d) - today).days <= DAYS_AHEAD]


def apply_notes(liturgies, notes):
    """email_notes.json: corrections for one date, e.g. a Typica in place of the Divine Liturgy, or a cancellation."""
    out = []
    for x in liturgies:
        fix = notes.get(x["date"], {}).get(x["community"], {})
        if x["community"] == COMMUNITY and not fix.get("cancelled"):
            out.append(dict(x, service=fix.get("service", "Divine Liturgy"), note=fix.get("note", "")))
    return out


# ---------------------------------------------------------------- the email
def link(url, text):
    return f'<a href="{html.escape(url)}" style="color:#7b1f24">{html.escape(text)}</a>'


def heading(text):
    """A section heading with a dividing line above it."""
    return ("<h3 style='color:#5c161a;border-top:1px solid #d9c9a3;padding-top:14px;margin:22px 0 8px'>"
            f"{html.escape(text)}</h3>")


def readings_html(day):
    out = []
    for group in (day or {}).get("sets", []):
        items = []
        for r in group.get("readings", []):
            if r["label"].lower().startswith(SKIP_READINGS):
                continue
            url = bible_url(r["cite"])
            items.append(f'<li>{html.escape(r["label"])}: {link(url, r["cite"]) if url else html.escape(r["cite"])}</li>')
        if items:
            name = group.get("for", "")
            if name == "Sunday":
                name = "Sunday readings"
            out.append(f'<p style="margin-bottom:4px"><strong>{html.escape(name)}</strong></p><ul style="margin-top:4px">{"".join(items)}</ul>')
    return "".join(out) or f"<p>See {link(SITE + '/pray.html', 'the Pray page')} for the readings.</p>"


def song_item(song):
    item = link(song["recording"], song["title"])
    main = song["title"].startswith(("Troparion", "Kontakion"))  # the two people most often want to practise
    return f"<li><strong>{item}</strong></li>" if main else f"<li>{item}</li>"


def compose(date, liturgies, days):
    """(subject, preheader, html) for the Liturgies on one date. None if nothing is held that day."""
    here = [x for x in liturgies if x["date"] == date]
    if not here:
        return None
    when = dt.date.fromisoformat(date)
    nice = f"{when:%A}, {when:%B} {when.day}"
    day = days.get(date, {})
    title = here[0].get("day") or day.get("day") or "Divine Liturgy"
    name, _, also = title.partition("; ")
    subject = f"{name} · {when:%b} {when.day}: readings and music"

    tone = f"Tone {here[0]['tone']}" if here[0].get("tone") else ""
    second = " &middot; ".join(html.escape(t) for t in (also, tone) if t)
    parts = [f"<p style='margin:0'>{html.escape(nice)}</p>"
             f"<h2 style='color:#5c161a;margin:4px 0'>{html.escape(name)}</h2>"
             + (f"<p style='margin:0;color:#666'>{second}</p>" if second else "")]
    for x in here:
        parts.append("<div style='background:#f1e8d2;border-radius:8px;padding:14px 16px;margin-top:18px'>"
                     f"<p style='margin:0;font-size:18px;color:#5c161a'><strong>{html.escape(x['communityName'])}</strong></p>"
                     f"<p style='margin:6px 0'><strong>{html.escape(x['service'])}, {html.escape(x['time'])}</strong><br>"
                     f"{html.escape(x['place'])}</p>"
                     + (f"<p style='margin:6px 0'><strong>{html.escape(x['note'])}</strong></p>" if x["note"] else "")
                     + f"<p style='margin:0'>{link(DIRECTIONS, 'Directions')} &nbsp;&middot;&nbsp; "
                     f"{link(SITE + '/calendar.html', 'Details and RSVP')} &nbsp;&middot;&nbsp; "
                     f"{link(SITE + '/calendar.html#subscribe', 'Add our Liturgies to your calendar')}</p></div>")
    parts.append(heading("Readings") + readings_html(day))

    parts.append(heading("Music"))
    pdf = next((x["sheet_music"] for x in here if x.get("sheet_music")), None)
    if pdf:
        parts.append(f"<p>{link(pdf, 'Full sheet music (PDF)')}</p>")
    else:
        parts.append(f"<p>The sheet music isn't posted yet. Check {link(SITE + '/calendar.html#music', 'the music page')} later in the week.</p>")
    songs = [s for s in here[0].get("music", []) if s.get("recording")]
    if songs:
        parts.append("<p style='margin-bottom:4px'>Practise the parts that change each week:</p>"
                     f"<ul style='margin-top:4px'>{''.join(song_item(s) for s in songs)}</ul>")
    parts.append(f"<p>{link(SITE + '/calendar.html#music', 'The parts we sing every week')}</p>"
                 + heading("New here?")
                 + f"<p>You are welcome. Read {link(SITE + '/questions.html', 'what to expect at a Divine Liturgy')}.</p>"
                 "<p style='font-size:13px;color:#666'>Music: Metropolitan Cantor Institute. "
                 f"Byzantine Catholic Louisiana &middot; {link(SITE, 'byzantinecatholiclouisiana.com')}</p>")
    page = ("<!doctype html><html><head><meta charset='utf-8'></head><body style='margin:0;background:#fbf7ee'>"
            "<table align='center' width='100%' "
            "style='max-width:620px;font-family:Arial,sans-serif;font-size:16px;line-height:1.5;color:#222'>"
            f"<tr><td style='padding:24px'>{''.join(parts)}</td></tr></table></body></html>")
    return subject, f"Divine Liturgy on {nice}: times, readings and music", page


# ---------------------------------------------------------------- Wix
class Wix:
    def __init__(self, key):
        self.key = key

    def call(self, method, path, body=None):
        req = urllib.request.Request(API + path, method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Authorization": self.key, "wix-site-id": SITE_ID,
                                              "Content-Type": "application/json", "User-Agent": AGENT})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as exc:  # the reply can name people, so only the status is shown
            raise SystemExit(f"Wix said {exc.code} to {method} {path.split('?')[0]}")

    def subscribers(self):
        ids, offset = [], 0
        while True:
            page = self.call("POST", "/contacts/v4/contacts/query", {"query": {
                "filter": {"info.extendedFields.items.emailSubscriptions.subscriptionStatus": "SUBSCRIBED"},
                "paging": {"limit": 100, "offset": offset}}}).get("contacts", [])
            ids += [c["id"] for c in page]
            if len(page) < 100:
                return ids
            offset += 100

    def emails_left(self):
        a = self.call("GET", "/email-marketing/v1/account-details")["accountDetails"]
        return (a["package"]["monthlyQuotaAllocation"]["emails"]
                - a.get("quotaPeriod", {}).get("quotaUsage", {}).get("emails", 0))

    def find_campaign(self, subject):
        for c in self.call("GET", "/email-marketing/v1/campaigns?paging.limit=100").get("campaigns", []):
            if c.get("emailSubject") == subject:
                return c
        return None

    def create(self, subject, preheader, page):
        return self.call("POST", "/email-marketing/v1/campaigns", {
            "composer": {"composerDataJson": json.dumps({"html": page})},
            "campaignEditorType": {"value": "HTML"},
            "emailSubject": subject, "emailPreheader": preheader})["campaign"]["campaignId"]

    def send_test(self, campaign_id, address):
        self.call("POST", f"/email-marketing/v1/campaigns/{campaign_id}/test", {"toEmailAddress": address})

    def publish(self, campaign_id, subject, contact_ids):
        self.call("POST", f"/email-marketing/v1/campaigns/{campaign_id}/publish", {"emailDistributionOptions": {
            "emailSubject": subject, "contactIds": contact_ids, "activeContactsOnly": True}})


def deliver(wix, mode, email, test_to=""):
    """Send one composed email. Returns a line for the log."""
    subject, preheader, page = email
    if mode == "test":
        if not test_to:
            raise SystemExit("test mode needs TEST_TO")
        wix.send_test(wix.create("[TEST] " + subject, preheader, page), test_to)
        return "test email sent"
    existing = wix.find_campaign(subject)
    if existing and existing.get("distributionStatus") != "NOT_STARTED":
        return "already sent"
    ids = wix.subscribers()
    if not ids:
        return "no subscribers"
    left = wix.emails_left()
    if len(ids) > left:  # fail loudly rather than reach only part of the list
        raise SystemExit(f"{len(ids)} subscribers but only {left} emails left this month: raise the Wix email plan")
    campaign_id = existing["campaignId"] if existing else wix.create(subject, preheader, page)
    wix.publish(campaign_id, subject, ids)
    return f"sent to {len(ids)} subscribers"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", help="compose this Liturgy date, whether or not it is due (never sends)")
    ap.add_argument("--html", help="also write the email to this file")
    args = ap.parse_args()
    mode = "off" if args.date else (os.environ.get("LITURGY_EMAIL_MODE") or "off")
    if mode not in ("off", "test", "send"):
        raise SystemExit("LITURGY_EMAIL_MODE must be off, test or send")

    music = json.load(open(os.path.join(HERE, "docs", "music.json"), encoding="utf-8"))
    with open(os.path.join(HERE, "email_notes.json"), encoding="utf-8") as fh:
        notes = json.load(fh)
    liturgies = apply_notes(music["liturgies"], notes)
    today = dt.datetime.now(CENTRAL).date()
    dates = [args.date] if args.date else due_dates(liturgies, today)
    if mode == "test" and not dates:  # a test should not have to wait for the right weekday
        dates = sorted({x["date"] for x in liturgies if x["date"] > today.isoformat()})[:1]
    if not dates:
        print("Nothing due today.")
        return

    wix = None
    if mode != "off":
        if not os.environ.get("WIX_API_KEY"):
            raise SystemExit("WIX_API_KEY is not set")
        wix = Wix(os.environ["WIX_API_KEY"])
    for date in dates:
        days = fetch_json(f"{SITE}/data/days/{date[:7]}.txt")["days"]
        email = compose(date, liturgies, days)
        if not email:
            print(f"{date}: nothing is held that day")
            continue
        if args.html:
            with open(args.html, "w", encoding="utf-8") as fh:
                fh.write(email[2])
        result = deliver(wix, mode, email, os.environ.get("TEST_TO", "")) if wix else "not sent (mode off)"
        print(f"{date}: {email[0]}: {result}")


if __name__ == "__main__":
    sys.exit(main())

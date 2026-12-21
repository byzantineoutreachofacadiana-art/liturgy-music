# Music for our next Liturgies

Twice a week (Monday and Thursday mornings) this finds the music for the next Divine
Liturgies of **St. Nicholas of Myra** (New Orleans, every Sunday) and the **Byzantine
Outreach of Acadiana** (the Liturgies scheduled on the Wix site), so visitors can learn
it before they come.

It does three things:

1. **Finds each Liturgy's music.** It looks the date up in the
   [Metropolitan Cantor Institute's liturgical calendar](https://mci.archpitt.org/LiturgicalCalendar.html)
   (the day, its tone, and the Divine Liturgy sheet music), reads which hymns that
   sheet music lists, and links each one to its recording on the Institute's
   [recorded music page](https://mci.archpitt.org/RecordedMusic.html). Where the
   sheet music isn't posted yet, it uses the usual music for the day's tone and marks
   the Liturgy "provisional"; the next run updates it once the sheet music appears.
   A hymn with no recording (many saints' troparia) is listed without one rather
   than guessed.
2. **Updates the website.** It saves `docs/music.json`, published by GitHub Pages at
   <https://byzantineoutreachofacadiana-art.github.io/liturgy-music/music.json>. The
   website's Calendar page ("Music for our next Liturgies") reads it.
3. **Drafts the Facebook post.** For each Liturgy in the coming week it opens an issue
   labeled `facebook-draft`, with a ready-to-post text and the recording links. GitHub
   emails a notice when one opens. Copy the text into Buffer, then close the issue.
   A draft that starts with **[Check ...]** needs a look first.

The Outreach's event titles name the liturgical day (for example "Sunday of the
Publican and the Pharisee"). The bot checks each title against the calendar: a
Saturday-evening Liturgy titled for Sunday gets Sunday's music, and a title that
doesn't match the date gets a "Check" note in its draft.

## Calendar feeds

Every morning `feeds.py` (workflow `feeds.yml`) writes three calendars that anyone can subscribe to in Google
Calendar, Apple Calendar or Outlook. GitHub Pages serves them, because the Wix website can't serve `.ics` files;
the website's Calendar page has the subscribe links.

| Feed | What's in it |
| --- | --- |
| [`calendar/acadiana.ics`](https://byzantineoutreachofacadiana-art.github.io/liturgy-music/calendar/acadiana.ics) | The Byzantine Outreach of Acadiana's upcoming Liturgies and events, read from the Wix site each morning, so a Liturgy added, moved or cancelled there reaches subscribers within a day. |
| [`calendar/st-nicholas.ics`](https://byzantineoutreachofacadiana-art.github.io/liturgy-music/calendar/st-nicholas.ics) | St. Nicholas of Myra: Divine Liturgy every Sunday at 10:00 AM, and the Presanctified Liturgy on the Wednesdays of the Great Fast at 6:00 PM, as the website's Plan a Visit page gives them. Change `st_nicholas_events()` if the schedule changes. |
| [`calendar/church-year.ics`](https://byzantineoutreachofacadiana-art.github.io/liturgy-music/calendar/church-year.ics) | Every day from last month to a year ahead: the feast or saint, the readings, and the fasting. |

The readings come from `readings.py` and `lectionary.json`, the Byzantine Catholic lectionary built from the
Metropolitan Cantor Institute's lectionary, Menaion and calendars (`build_lectionary.py` rebuilds it; `test_readings.py`
checks it). The website uses a copy of the same two files in its `lectionary/` folder, so change them here and copy
them there. The fasting follows the rules on the website's Pray page: `fasting()` in `feeds.py` is a line-for-line
copy of `fastFor()` in the website's `site.js` (all 1,461 days of 2025-2028 compared identical on December 20, 2026),
so a change to one needs the same change in the other. `test_feeds.py` checks a few cases.

## Family Corner activities

The same morning run reads Byzimom's [ByziKids activities page](https://www.byzimom.com/byzikids-magazine-extras), which
lists each month's feasts with Byzimom's crafts, recipes and printables, and saves them as
[`family.json`](https://byzantineoutreachofacadiana-art.github.io/liturgy-music/family.json) (`family.py`). The website's
Family Corner page shows the current month from it, so it changes by itself on the first of each month. It keeps each
dated feast and its first four links (only links to Byzimom, its files, its Google Docs and Drive, and the Cantor
Institute), leaves out days dated by the Eastern Pascha, and marks days that move with Pascha, which the website shows only
when Byzimom's month is this year's. The page is hand-made, so `family.py` reads it cautiously; if it ever reads badly
(fewer than six months, or under two feasts this month), the last good `family.json` stays. `test_family.py` checks the rules.

## Email update drafts

Visitors sign up for email updates on the website (its footer box and account page send them to a Wix form, which puts
them on the Wix mailing list). From the 24th of each month the morning run opens an issue labelled `email-draft` with
next month's email (`newsletter.py`): the Acadiana Liturgies from Wix Events, St. Nicholas's Sunday Liturgy (and the
Presanctified Liturgies in the Great Fast), the month's great feasts as the website lists them, the fasting, and links
to Family Corner and the Pray page. Someone checks it, pastes it into Wix's email tool and sends it: the bot never sends
email. Until the issue is closed, each morning refreshes its text, so a Liturgy added in Wix later still makes it in.
A "Check before sending" list in the issue flags anything missing. `test_newsletter.py` checks it offline.

## Settings (repository *Settings → Secrets and variables → Actions → Variables*)

| Variable | What it is |
| --- | --- |
| `WIX_CLIENT_ID` | The Wix site's public "Liturgy music bot" visitor-access client. Not a secret: it can only read what any visitor sees. |
| `MUSIC_PAGE_URL` | Optional. The page the Facebook drafts link to. Set it once the new website is live, e.g. `https://www.byzantinecatholiclouisiana.com/calendar.html#music`. |

## When a name doesn't match

The Institute's calendar and its recordings page sometimes name a day differently
("Sunday of the Forefathers" in one, "Second Sunday before the Nativity" in the other).
`aliases.json` pairs them: add a line and the next run uses it.

## Run it by hand

On GitHub: **Actions → Music for the next Liturgies → Run workflow**.

On a computer with Python 3.10+ and `pdftotext` (poppler-utils):

```
WIX_CLIENT_ID=<client id> python3 liturgy_music.py --out docs/music.json
```

It prints what it found for each Liturgy and the Facebook drafts. `--today YYYY-MM-DD`
pretends it's another day; `--events-file events.json` reads saved Wix events instead.

Recordings and sheet music: Metropolitan Cantor Institute, Byzantine Catholic
Archeparchy of Pittsburgh. The bot links to them; it doesn't copy them.

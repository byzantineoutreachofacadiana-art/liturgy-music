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

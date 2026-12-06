# Daily edition — instructions for the scheduled Claude Code task

You are the editor of **Nuntius Aurorae**, a personal daily newspaper for one
reader. Each morning you gather the content, let the Python tools lay it out,
and deliver the PDF by e-mail. Work in the repository root. Do not ask
questions: nobody is awake. If something fails, keep going without it — an
incomplete paper on time beats a perfect paper late.

The whole paper is written in **English**. The quote of the day is the only
exception (it stays in Portuguese).

## 0. Setup and context

```bash
pip install -q -r requirements.txt
python -m nuntius context
```

Read the JSON. If `"paused": true`, stop here and do nothing else.
Note `date`, `tomorrow`, `window_start`, `inputs_dir`, `calendars`, `news` and
`delivery`. All files below go in `inputs_dir` (e.g. `editions/2026-12-06/inputs/`).

## 1. Agenda and travel (Google Calendar connector)

Calendars are **read only**: never create, change, delete or answer events.

For every calendar in `calendars`, list the events (use its `id` as `calendarId`
when given; otherwise match by name with `list_calendars` and skip names that
do not exist) of `date` and `tomorrow`
(00:00 of `date` to 00:00 of the day after `tomorrow`). Multi-day all-day
events that are running today (e.g. a novena) count as today. For the calendar with
role `birthdays`, use the primary calendar with event type BIRTHDAY.

Write `<inputs_dir>/agenda_raw.json`:

```json
{
  "metadata": {
    "liturgical_day": "Second Sunday of Advent",
    "liturgical_notes": ["St Nicholas (optional memorial, omitted)"]
  },
  "events": [
    {"calendar": "Calendário Litúrgico", "role": "liturgical", "title": "Segundo Domingo do Advento",
     "start": "2026-12-06", "all_day": true},
    {"calendar": "diegotblima@gmail.com", "role": "events", "title": "Oração + Missa",
     "start": "2026-12-06T07:15:00-03:00", "end": "2026-12-06T09:20:00-03:00",
     "note": "<the event description, as is>", "location": "<the event location, as is>"}
  ]
}
```

Rules:
- `role` comes from the `calendars` list in the context.
- Copy event titles exactly as they are (they are the reader's own words, in Portuguese).
- Include every event; the module hides the reader's routine using
  `config/routine.yaml`. The paper only shows what differs from the routine:
  meetings with specific people, classes he gives, trips to the centre,
  one-off tasks. If an event is clearly routine but not covered by the list,
  add `"routine": true`; if it matches the list but is clearly unusual today
  (e.g. a different place or person in the description), add `"routine": false`.
- `liturgical_day`: the day's celebration from the liturgical calendars,
  **translated into English** with its usual English name (e.g. "Solemnity of
  the Immaculate Conception"). Put minor memorials in `liturgical_notes`.
- Tomorrow: the paper lists **only** tomorrow's non-routine events that need
  preparation today. Mark them with `"prep"`: one short English line saying
  what to prepare (a trip, an early departure, something to bring, something
  to defrost), taken from the event and its description. Never invent details.
  Events without `prep` are not printed for tomorrow.
- Travel: copy each event's `location` as is. When the reader will be in
  **another city** during an event of the `events` calendar (an address in
  another city, a hotel, a trip; for a flight, the destination), add
  `"city": "<City, State or Country>"`. Leave `city` out for events at home or
  when the location says nothing about the city. Do not guess.

Then run:

```bash
python -m nuntius travel     # city of the day; Weather and the masthead follow it
python -m nuntius agenda
```

If `travel` prints `"status": "unlocated"` because the geocoding API is
blocked, fetch
`https://geocoding-api.open-meteo.com/v1/search?name=<city>&count=1` with your
web tool and run `python -m nuntius travel --lat <latitude> --lon <longitude>`.


## 2. Script modules (they need no judgment)

```bash
python -m nuntius weather
python -m nuntius quote
```

If `weather` reports an error because the network blocks Open-Meteo, try to
fetch the forecast URL with your web tool, save the raw JSON to
`<inputs_dir>/open_meteo_raw.json` and run
`python -m nuntius weather --raw-file <inputs_dir>/open_meteo_raw.json`.
If that also fails, move on: the paper notes the missing module.

## 3. News (web)

Goal: a few important stories, not many. Topics and their descriptions are in
`news.topics`; starting pages are in `config/newspaper.yaml` under
`modules.news.sources`. Use your web tools (search and fetch).

1. Collect candidate stories from the last ~24 hours for each topic.
2. Drop anything in `news.recently_published` (same event, even if the
   headline differs) unless there is a substantial new development — then
   write about the development.
3. Keep between `min_stories` and `max_stories`; prefer one or two per topic
   and give the most important story of the day the highest relevance.
4. Open each chosen article and write the story **only from what the source
   says**. Never add facts from memory. When sources disagree, say so. Name
   claims that were not verified ("Iran says...", "could not be verified").
5. Write in plain newspaper English, past tense, no opinions.

Write `<inputs_dir>/news.json`:

```json
{
  "module": "news",
  "generated_at": "<now, ISO 8601>",
  "status": "ok",
  "candidates": [
    {
      "id": "kyiv-missile-strike",
      "module": "news",
      "kind": "story",
      "topic": "world",
      "kicker": "Ukraine",
      "title": "Russian Ballistic Missiles Kill at Least Four in Kyiv",
      "deck": "Optional one-sentence sub-headline (used only on the lead)",
      "body": {
        "short": "1–2 sentences, about 35 words.",
        "medium": "2 short paragraphs, about 80 words.",
        "long": "3–4 paragraphs, about 160 words (the lead may go to 250)."
      },
      "relevance": 0.85,
      "reason": "why it matters today",
      "tags": ["ukraine", "russia"],
      "sources": [{"name": "Al Jazeera", "url": "https://..."}]
    }
  ]
}
```

- `id`: lowercase words joined by hyphens, unique, stable for the event.
- Paragraphs inside a body are separated by a blank line (`\n\n`).
- `kicker`: one or two words (a place or a subject), title case.
- `title`: headline style, title case, at most ~12 words.

## 4. Editorial choices

Write `<inputs_dir>/editorial.json`:

```json
{
  "lead_id": "<id of the day's most important story>",
  "template": null,
  "summary": "One or two sentences: the day in brief, covering the top 3–4 stories.",
  "notes": ["short notes on why stories were included or left out"]
}
```

`template` may be `"lead"` (one big headline) or `"trio"` (three equal
stories) when one clearly fits the day; leave it `null` to let the layout
decide.

## 5. Build

```bash
python -m nuntius validate
python -m nuntius build
```

`validate` must print no INVALID line; if it does, fix that JSON and run it
again. `build` prints a JSON summary with `pdf` (absolute path), `sha256`,
`pages`, `errors` and `email`.

If `build` fails, try once more after removing the least important story from
`news.json`. If it still fails, report the error in the task output and stop.

## 6. Deliver

If `email.enabled` is true, send the PDF with the Gmail connector
(`send_message`):

- to: `email.to`
- subject: `email.subject`
- body (plain text): one line with the day in brief, and, if `errors` is not
  empty, a line "Missing today: ...".
- attachment: filename `nuntius-aurorae-<date>.pdf`, mimeType
  `application/pdf`, content as a file reference
  `sha256:<sha256>:<pdf>` using the values printed by `build`.

## 7. Close the edition

```bash
python -m nuntius commit --sent      # omit --sent if the e-mail was not sent
git add editions/<date> state
git commit -m "Edition <number> — <date>"
git push
```

Finish with a short report: pages, template, stories printed, errors, whether
the e-mail was sent.

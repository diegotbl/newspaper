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
Note `date`, `tomorrow`, `window_start`, `inputs_dir`, `calendars`, `news`,
`email_module`, `weight`, `fx`, `votes` and `delivery`. All files below go in `inputs_dir` (e.g. `editions/2026-12-06/inputs/`).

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
  "today_summary": {"headline": "Presentation at the school tonight",
                    "steps": [{"time": "17:00", "text": "Pack the cooler and leave"}]},
  "events": [
    {"calendar": "Calendário Litúrgico", "role": "liturgical", "title": "Segundo Domingo do Advento",
     "title_en": "Second Sunday of Advent", "start": "2026-12-06", "all_day": true},
    {"calendar": "Calendário Litúrgico", "role": "liturgical", "title": "[m] S. Nicolau (omitida)",
     "title_en": "Saint Nicholas", "start": "2026-12-06", "all_day": true},
    {"calendar": "diegotblima@gmail.com", "role": "events", "title": "Oração + Missa",
     "start": "2026-12-06T07:15:00-03:00", "end": "2026-12-06T09:20:00-03:00",
     "note": "<the event description, as is>", "location": "<the event location, as is>"}
  ]
}
```

Rules:
- Read `glossary` in the context first (from `config/glossary.yaml`): it says
  who the reader is and what his abbreviations and events mean (ctr, sr, sg,
  sm, cfi, reco-sr, reco-sm, visita, Hiro, preceptoria). Use it to understand
  the day, the summary and the `prep` lines; explain terms in plain English,
  respectfully, and never print private details the events do not show.
  Opus Dei abbreviations always stay lowercase (ctr, sr, sg, sm, cfi, reco),
  as in `glossary.style`.
- `role` comes from the `calendars` list in the context.
- Copy event titles exactly as they are (they are the reader's own words, in Portuguese).
- Include every event; the module hides the reader's routine using
  `config/routine.yaml`. The paper only shows what differs from the routine:
  meetings with specific people, classes he gives, trips to the centre,
  one-off tasks. If an event is clearly routine but not covered by the list,
  add `"routine": true`; if it matches the list but is clearly unusual to- Liturgical events: copy `title` exactly, rank tags (`[S]`, `[F]`, `[M]`, `[m]`,
  `[prec.]`) and "(omitida)" included, and add `title_en`: the celebration's
  usual English name, short, **without** the tags or the rank (e.g. "Our Lady
  of Loreto", "The Immaculate Conception of the Blessed Virgin Mary",
  "Novena to the Immaculate Conception"). Do not write `metadata`: the module
  picks the masthead line by liturgical precedence (`nuntius/liturgy.py`,
  solemnity > Sunday > feast > memorial > optional memorial > weekday of the
  season, which it computes itself) and puts today's other observances in the
  Agenda.
ey print in today's column of the Agenda. Never put
  tomorrow's celebrations there.
- `today_summary` (top level, next to `events`): how **today** will go, in
  place of an event-by-event list, so the reader understands the day at a
  glance:
  - `headline`: what the day is about, in at most ~8 English words (e.g.
    "Presentation at the school tonight"). Leave it out on an ordinary day.
  - `steps`: 3 to 6 short lines in time order, each `{"time": "HH:MM", "text":
    "..."}` with at most ~10 words of text: what to do or where to be, read from
    the titles and descriptions. Merge related events into one step (e.g.
    "Pack the cooler and leave" instead of listing every item); details stay in
    the calendar. `time` may be left out for a step with no fixed time.
  After a preceptoria today, add a step to review it and record the notes
  (see the glossary).
  Cover **every** event of today that is not routine (the list in
  `config/routine.yaml` decides; e.g. the Daily stays visible on purpose). Leave
  the routine out. Use only what the events say; never invent details. Leave
  `today_summary` out when nothing differs from the routine.
- Tomorrow: the paper lists **only** tomorrow's non-routine events that need
  preparation today. Mark them with `"prep"`: one short English line saying
  what to prepare (a trip, an early departure, something to bring, something
  to defrost), taken from the event and its description. Never invent details.
  Events without `prep` are not printed for tomorrow. Events that match `agenda.prep_rules` in the
  config (e.g. a preceptoria: "Prepare the preceptoria agenda") always get that
  `prep`; you may write a more specific one.
- Travel: copy each event's `location` as is. When an event of the `events`
  calendar shows the reader will be in **another city** during it, add
  `"city": "<City, State or Country>"`. Signals: a city named in the title,
  description or location ("Viagem para Campinas", "Hotel em BH"), the words
  viagem / voo / ônibus / rodoviária / aeroporto / hotel, an address in
  another city. For a flight or a bus trip, the city is the destination. Leave
  `city` out for events at home or when nothing says which city. Do not guess.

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

### Proofread the quote before printing

The Caminho text came from an OCR'd eBook and still has typos. Before the
quote goes to print, read the point in `<inputs_dir>/quote.json`
(`body.short`) word by word, as a Portuguese proofreader. Look for:

- wrong letters (`trangiúilo` → `tranquilo`, `defimtiva` → `definitiva`);
- missing accents (`dificil` → `difícil`, `Es tão jovem` → `És tão jovem`);
- words glued or split (`sema oração` → `sem a oração`, `ou-tros` → `outros`);
- stray marks (`*`, a loose `di —`) and broken Latin (`mmhi` → `mihi`).

Fix every error in `data/quotes/caminho.json` (the point with the same
`number`), then run `python -m nuntius quote` again so the corrected text is
printed. Fix spelling only: never reword, and keep the edition's pre-2009
spelling (`idéia`, `heróico`, `pára`, `jóias`), which is correct. If a passage
seems to be missing words and you cannot tell what they were, leave it as is
and say so in the report.

`weather` uses MET Norway by itself when Open-Meteo fails; mention it in the
report. If it still reports an error (both services failed), try to
fetch the Open-Meteo forecast URL with your web tool, save the raw JSON to
`<inputs_dir>/open_meteo_raw.json` and run
`python -m nuntius weather --raw-file <inputs_dir>/open_meteo_raw.json`.
If that also fails, move on: the paper notes the missing module.

### Weight (only when `weight.due` is true; Wednesdays and Sundays)

Run `python -m nuntius weight`. With `weight.source: google_health` it reads
the Google Health API by itself (it prints "skipped" when not connected yet;
move on). Only if `weight.sheet` is set instead:
read the weighings of the last 9 weeks from the Google Sheet in `weight.sheet`
with the Google Sheets connector (`get_values` on its `range`; columns: date,
kg; read only, never write to the sheet). Write
`<inputs_dir>/weight_raw.json`:

```json
{"measurements": [{"date": "2026-12-01", "kg": 70.4}]}
```

Copy the numbers exactly; skip empty or unreadable rows, then run
`python -m nuntius weight` again.

### Exchange rates (only when `fx.due` is true; Mondays)

Run `python -m nuntius fx`. It reads the PTAX closings of the US dollar from the Central Bank of Brazil (`olinda.bcb.gov.br`, no key) and saves
them in `<inputs_dir>/fx_raw.json`. If it reports an error (network blocked),
move on: the footer notes the missing module. Never type rates by hand.

## 2b. E-mail (Gmail connector; only when `email_module.enabled` is true)

The inbox is **read only**: never send, reply, label, archive or delete
anything here (the only e-mail you send is the paper, in step 6).

Search the messages received in the last `email_module.window_hours` hours
(`search_threads` with `newer_than:1d in:inbox`). Use good sense to decide
which ones **ask the reader to do something**: a question addressed to him,
a request, a document to review or sign, a bill or a deadline, a meeting to
confirm. Leave out newsletters, promotions, notifications, receipts and
automated messages that need nothing, and the paper itself and the vote
photos (subjects starting with "Nuntius"). Also leave out investment notices
from banks and brokers, such as formal consultations or unitholder votes of
real-estate funds (e.g. BTG "Consulta Formal do BTLG11"): the reader does not
act on them. Leave out condominium bills and payment reminders too (e.g.
"CONDOMINIO ... vencerá daqui a 2 dias", boletos, taxa condominial), and rent
bills: the reader's real-estate broker pays the condominium and the rent for
him.

Write `<inputs_dir>/email_raw.json`:

```json
{"window": "last 24 hours", "checked": 23,
 "items": [{"from": "Ana Souza", "subject": "Contrato para revisão",
            "action": "Review the contract and reply with comments",
            "due": "Mon 8", "priority": "high",
            "received": "2026-12-05T18:20:00-03:00"}]}
```

- `checked`: how many messages you looked at in the window.
- `from`: the sender's display name only (no address). `subject`: as written.
- `action`: one short English line saying what to do, taken from the message.
  Never invent details. `due` only when the message states a date.
- `priority`: `"high"` only for a stated deadline today or tomorrow, or a
  clearly urgent matter; otherwise leave it out.
- Nothing else from the message goes into the file.

Then run `python -m nuntius email`. If the connector fails, move on.

## 2c. Vote sheet (photos sent in the project chat; only when the context says `votes.enabled` is true, which needs `printing.enabled`)

The paper ends with a vote sheet: each printed story has a number and three
boxes (MORE, LESS, WEAK), plus two handwritten lines (MORE ABOUT, LESS ABOUT).
The reader sends a photo of it in the Claude project chat; uploaded files land
in `/mnt/project-files/uploads/hearth/` (named by id, no extension).

Run `python -m nuntius uploads`. It lists, oldest first, the image files of the
last 7 days that no run has looked at yet. Look at each one:
- not a vote sheet: `python -m nuntius uploads --seen <id> --note "not a vote sheet"`;
- a vote sheet: write `<inputs_dir>/votes_raw.json` (below, with
  `"source": "upload:<id>"`), run `python -m nuntius feedback`, then
  `python -m nuntius uploads --seen <id> --note "votes, edition N"`.
  `feedback` answers "already applied" for an edition that was already counted.
If the folder does not exist in this session, say so in the run log and move on.

```json
{"edition": 4,
 "votes": [{"code": "3", "vote": "more"}, {"code": "5", "vote": "less"}, {"code": "6", "vote": "weak"}],
 "more_about": ["lithium prices"], "less_about": [],
 "unclear": ["No. 7: two boxes ticked"],
 "source": "upload:<id>"}
```

- `edition`: the number printed in the sheet's header ("Edition No. 4").
- Only boxes that are clearly marked count. Put anything doubtful in
  `unclear` instead of guessing. Copy the handwritten lines as written
  (translate them into short English topic phrases if written in Portuguese).

With several sheets, repeat the file and the commands for each, oldest first.
No new photo: skip this step.

## 3. News (web)

Goal: a few important stories, not many, from **several outlets**. Topics and
their descriptions are in `news.topics`; the outlets are the RSS feeds in
`config/newspaper.yaml` under `modules.news.feeds`.

```bash
python -m nuntius feeds
```

It saves the headlines of the last ~30 hours, grouped by outlet, in
`<inputs_dir>/feeds_raw.json`. A feed that prints `ERROR` could not be read from
the shell: if it is marked `web: ok` in the config, fetch the feed URL with your
web tool instead; otherwise skip it. Use web search only to fill a topic that
no feed covers.

1. Collect candidate stories from the feeds for each topic. When the same event
   is in several feeds, note every outlet that has it.
2. Drop anything in `news.recently_published` (same event, even if the
   headline differs) unless there is a substantial new development — then
   write about the development.
3. Keep between `min_stories` and `max_stories`; prefer one or two per topic
   and give the most important story of the day the highest relevance.
   **Spread the stories across outlets:** no outlet may be the first source of
   more than half of the stories (`validate` warns when one is). For world and
   geopolitics, prefer wire copy (AP on CBS or PBS) or BBC, Guardian and DW,
   and read a second outlet for any story built on one side's claims.
   For the church topic, include one story from the **Opus Dei** feed (the
   Prelature's official news) when it has one not yet published; write it
   from the article on opusdei.org.
4. Open each chosen article and write the story **only from what the source
   says**. Never add facts from memory. When sources disagree, say so. Name
   claims that were not verified ("Iran says...", "could not be verified").
   Open articles with your web tool; if it refuses the site (BBC, Guardian and
   DW usually), run `python -m nuntius article <url>`, which prints the
   article's paragraphs. List every outlet you used in `sources`, first the one
   the story mainly comes from; credit the wire when the page names one
   (`"CBS News (AP)"`).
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
      "sources": [{"name": "BBC News", "url": "https://..."}, {"name": "PBS NewsHour (AP)", "url": "https://..."}]
    }
  ]
}
```

- `id`: lowercase words joined by hyphens, unique, stable for the event.
- Paragraphs inside a body are separated by a blank line (`\n\n`).
- `kicker`: one or two words (a place or a subject), title case.
- `title`: headline style, title case, at most ~12 words.
- `topic`: one of the ids in `news.topics` (or `extra` for a `more_about` request).
- `tags`: 2 to 4 lowercase words (places, people, subjects); reuse tags from
  `news.interests` when they fit, so the reader's votes keep meaning something.

## 4. Editorial choices

Write `<inputs_dir>/editorial.json`:

```json
{
  "lead_id": "<id of the day's most important story>",
  "template": null,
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
- body: none. The e-mail carries only the subject and the PDF (leave the body
  empty; if the connector refuses an empty body, send a single space).
- attachment: filename `nuntius-aurorae-<date>.pdf`, mimeType
  `application/pdf`, content as a file reference
  `sha256:<sha256>:<pdf>` using the values printed by `build`.

## 7. Close the edition

```bash
python -m nuntius commit --sent      # omit --sent if the e-mail was not sent
git add editions/<date> state data/quotes
git commit -m "Edition <number> — <date>"
git push
```

Finish with a short report: pages, template, stories printed, errors, whether
the e-mail was sent, and any typos fixed in the quote.

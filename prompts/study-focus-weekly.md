# Study Desk — weekly focus (runs on the reader's own computer, Monday evenings)

The Study Desk prints one lesson on Tuesdays (commodities) and Thursdays (data),
taken from `config/study_syllabus.yaml`. This step nudges those two lessons
towards what the reader's work has been about this week, **without letting
anything from that work leave the computer**.

## Privacy rules (absolute)

- The reader's work notes are private client material. Read them only on this
  computer, read-only: never change, create or delete anything in the notes folder.
- The **only** thing that leaves is the file below: a date and syllabus ids.
  No names, systems, numbers, quotes, comments or summaries, anywhere: not in
  the file, not in the commit message, not in a new syllabus entry.

## Steps

1. Read the meeting notes of the last 7 days in the notes folder (summaries
   first; transcripts only if a summary is unclear).
2. Open `config/study_syllabus.yaml` in the newspaper repository (pull first).
   For each track (`commodities`, `data`), pick up to 3 lesson ids, most useful
   first, whose subject came up or would help with what was discussed. Skip ids
   already in `state/published_study.json`. Pick nothing for a track if nothing fits.
3. Write `state/study_focus.yaml` exactly like this (Monday of the current week):

   ```
   week_of: 2026-12-07
   commodities: [the-fixture, laycan-and-demurrage]
   data: [extraction-evaluation]
   ```

4. Run `python -m nuntius study-focus`. It must print `"ok": true`; it refuses
   anything that is not a syllabus id (comments included).
5. Commit only that file, with the message `Study focus — week of <date>`, and push to `main`.
6. If the week raised a subject the syllabus lacks, do not add it. Tell the reader
   instead, in this session, with a generic textbook title they can approve
   (e.g. "Freight derivatives (FFAs)").

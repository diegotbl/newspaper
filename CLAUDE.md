# Nuntius Aurorae — notes for Claude

- Daily run: follow `prompts/daily-edition.md` exactly.
- Python 3.11+, deps in `requirements.txt`. Tests: `python -m pytest` (needs pytest, pypdfium2).
- Layout lives in Typst (`templates/`). Python measures through Typst (`nuntius/layout.py`) and plans pages
  (`nuntius/editor.py`); never estimate text height in Python.
- Module outputs must follow `nuntius/contract.py`. Run `python -m nuntius validate` after writing any JSON.
- The paper is in English; event titles stay as the reader wrote them; quotes from Caminho stay in Portuguese.
- Never print facts that are not in a fetched source.
- A module with `omit_when_empty: true` (today only the e-mail) is left out when its candidate is `empty`
  (nothing that needs the reader); this is the one exception to the rule below.
- Hard limit: 3 pages. Shrink or drop content, never add pages. Only the news may be shrunk or lose stories.
  Every other module is never cut: it prints whole or, if it is optional, not at all. Optional modules (today only
  the quote) appear only when there is room; required ones (weather, agenda, e-mail, exchange rates, weight, Study Desk, votes) always print.
  The vote sheet (and the story numbers) exist only when `printing.enabled` is true; the digital-only paper has none.
- The Study Desk (Tue/Thu) never takes more than half a page; `state/study_focus.yaml` may hold only syllabus ids
  (never anything from the reader's work notes): `python -m nuntius study-focus` checks it.

# Nuntius Aurorae — notes for Claude

- Daily run: follow `prompts/daily-edition.md` exactly.
- Python 3.11+, deps in `requirements.txt`. Tests: `python -m pytest` (needs pytest, pypdfium2).
- Layout lives in Typst (`templates/`). Python measures through Typst (`nuntius/layout.py`) and plans pages
  (`nuntius/editor.py`); never estimate text height in Python.
- Module outputs must follow `nuntius/contract.py`. Run `python -m nuntius validate` after writing any JSON.
- The paper is in English; event titles stay as the reader wrote them; quotes from Caminho stay in Portuguese.
- Never print facts that are not in a fetched source.
- Hard limit: 3 pages. Shrink or drop content, never add pages.

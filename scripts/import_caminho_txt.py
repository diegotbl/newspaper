#!/usr/bin/env python3
"""Parse an OCR'd plain-text eBook of Caminho into data/quotes/caminho.json.

Usage: python scripts/import_caminho_txt.py caminho.txt data/quotes/caminho.json

Page numbers, chapter headers and translator footnotes are dropped; point
numbers garbled by OCR are recovered from the strict 1..999 sequence.
"""
import re, json, sys
src = open(sys.argv[1], encoding="utf-8").read().splitlines()
start = next(i for i, l in enumerate(src) if l.strip() == "CAPÍTULO")
end = next(i for i, l in enumerate(src) if i > start and re.search(r"Barbastro", l)) - 3
TITLES = {}
for l in src[:start]:
    m = re.match(r"Capítulo (\d+) — (.+?)\s*$", l.strip())
    if m: TITLES[int(m.group(1))] = m.group(2)
TITLES[41] = "Infância espiritual"
TOK = re.compile(r"^\s*([0-9OIlTZS()]{1,4})\)?[,.]?\s+(\S.*)$")
MAP = str.maketrans({"O": "0", "I": "1", "l": "1", "T": "7", "Z": "2", "S": "5"})

def val(tok):
    t = tok[:-1] if tok.endswith(")") and not tok.endswith("()") else tok
    t = t.replace("()", "0").translate(MAP)
    return int(t) if t.isdigit() else None

items = []
i = start; chap = 0
while i < end:
    s = src[i].strip()
    if s == "CAPÍTULO":
        chap += 1; j = i + 1; seen = 0
        while seen < 2:
            if src[j].strip(): seen += 1
            j += 1
        items.append(("chap", i, chap, "")); i = j; continue
    if not s:
        items.append(("blank", i, None, "")); i += 1; continue
    if re.fullmatch(r"\d{1,3}", s):
        i += 1; continue
    m = TOK.match(src[i])
    tok = m.group(1) if m else ""
    if m and val(tok) is not None and (any(c.isdigit() for c in tok) or len(tok) >= 2):
        items.append(("cand", i, val(tok), s, m.group(2)))
    else:
        items.append(("text", i, None, s))
    i += 1

cands = [k for k, it in enumerate(items) if it[0] == "cand"]
points, cur, expected, chap, foot = {}, None, 1, 0, False
fixes, missing = [], []
for k, it in enumerate(items):
    if it[0] == "chap":
        chap = it[2]; foot = False; continue
    if it[0] == "blank":
        if cur is not None and not foot: cur["lines"].append("")
        continue
    if it[0] == "cand":
        v = it[2]
        nxt = [items[c][2] for c in cands if c > k][:2]
        after = next((items[q][0] for q in range(k + 1, len(items)) if items[q][0] in ("cand", "chap")), "chap")
        if v <= 30 and v < expected - 3 and (after == "chap" or not (nxt and nxt[0] == expected + 1)):
            foot = True; continue
        accept = None
        if v == expected: accept = expected
        elif nxt and nxt[0] == expected + 1: accept = expected; fixes.append((it[1] + 1, it[3][:40], expected))
        elif expected < v <= expected + 2 and nxt and nxt[0] == v + 1:
            accept = v; missing.extend(range(expected, v))
        if accept is not None:
            first = re.sub(r"^\d{1,3}\s+", "", it[4]) if accept != v else it[4]
            cur = {"number": accept, "chapter": TITLES.get(chap, str(chap)), "lines": [first]}
            points[accept] = cur; expected = accept + 1; foot = False; continue
    if not foot and cur is not None:
        cur["lines"].append(it[3])

def subseq(a, b):
    it = iter(b); return all(c in it for c in a)

# recover points whose number was garbled inside a line (e.g. "4477", "6104", "47]", "272,")
for n in sorted(missing):
    prev = points.get(n - 1)
    if not prev: continue
    for j, line in enumerate(prev["lines"][1:], 1):
        m = re.match(r"^(\S{2,5})\s+(\S.*)$", line)
        if not m: continue
        digits = re.sub(r"\D", "", m.group(1))
        if len(digits) >= 2 and (subseq(str(n), digits) or subseq(digits, str(n))) and digits[0] == str(n)[0]:
            points[n] = {"number": n, "chapter": prev["chapter"], "lines": [m.group(2)] + prev["lines"][j + 1:]}
            prev["lines"] = prev["lines"][:j]
            fixes.append(("split", line[:40], n))
            break

FN = re.compile(r"(?<=[!?.”\"»…:;,])\d{1,2}(?=[\s!?.,;:)]|$)")
END = re.compile(r"[.!?…:”\")»]$")
out = []
# OCR misreads found by scanning all 999 points (digits inside words, stray
# letters, leftover footnote markers, "ü" read as "ii", lost hyphens).
WORD_FIXES = {  # whole words, anywhere
    "1sso": "isso", "1r": "ir", "1solar": "isolar", "1n": "in", "1ps1": "ipsi", "i1pse": "ipse",
    "s1": "si", "S6": "Só", "Tu2": "Tu?", "PaiDeus": "Pai-Deus", "jJulgares": "julgares",
    "dáme": "dá-me", "consegiiência": "consequência", "consegiiências": "consequências",
    "auxilitum": "auxilium",
}
POINT_FIXES = {  # (point, wrong, right): stray marks and footnote numbers
    52: [("\n\nr", "")],
    56: [("\n\nx É", "\n\nÉ")],
    166: [("\n\np??", "")],
    326: [("\n\nr — Diz", "\n\n— Diz")],
    333: [("multum?”1º.", "multum”.")],
    390: [("— 6 paradoxo", "— ó paradoxo")],
    493: [("“Serviam!”!S", "“Serviam!”")],
    515: [("apostolorum”217", "apostolorum”?")],
    704: [("te lo ten”!º.", "te lo ten”.")],
    912: [("“fiat 29...", "“fiat”?...")],
    973: [("Tudo r isso", "Tudo isso")],
}


def fix_ocr(n: int, text: str) -> str:
    text = re.sub(r"(?<![\w-])(" + "|".join(map(re.escape, WORD_FIXES)) + r")(?![\w-])",
                  lambda m: WORD_FIXES[m.group(1)], text)
    text = re.sub(r"(\w)- (me|te|se|lhe|lhes|lo|la|los|las|nos|vos)\b", r"\1-\2", text)  # "tê- lo"
    for wrong, right in POINT_FIXES.get(n, []):
        assert wrong in text, (n, wrong)
        text = text.replace(wrong, right)
    return text


for n in range(1, 1000):
    p = points.get(n)
    if not p: continue
    paras, buf = [], []
    for line in p["lines"]:
        if line == "":
            if buf and END.search(buf[-1]): paras.append(" ".join(buf)); buf = []
            continue
        if buf and buf[-1].endswith("-") and not buf[-1].endswith(" -"):
            buf[-1] = buf[-1][:-1] + line  # hyphenated word across lines
        else:
            buf.append(line)
    if buf: paras.append(" ".join(buf))
    text = "\n\n".join(FN.sub("", re.sub(r"\s+", " ", para)).strip() for para in paras)
    # the OCR turned the book's dialogue em-dashes into hyphens
    text = re.sub(r"(^|(?<=\s))-(?=\s)", "\u2014", text, flags=re.M)
    text = fix_ocr(n, text)
    out.append({"number": n, "chapter": p["chapter"], "text": text})

still = [n for n in range(1, 1000) if n not in points]
print("points", len(out), "still missing", still)
for f in fixes: print("fix", f)
json.dump({"book": "Caminho", "author": "São Josemaria Escrivá", "language": "pt",
           "source": "eBook Caritas in Veritate / Homem Católico (2012), personal use",
           "points": out}, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)

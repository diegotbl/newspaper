#!/usr/bin/env python3
"""Render a PDF's pages to PNG for a quick look: preview.py file.pdf [outdir] [scale]"""
import sys
from pathlib import Path

import pypdfium2 as pdfium

pdf = Path(sys.argv[1])
out = Path(sys.argv[2]) if len(sys.argv) > 2 else pdf.parent
scale = float(sys.argv[3]) if len(sys.argv) > 3 else 1.6
out.mkdir(parents=True, exist_ok=True)
doc = pdfium.PdfDocument(str(pdf))
for i in range(len(doc)):
    path = out / f"{pdf.stem}-p{i + 1}.png"
    doc[i].render(scale=scale).to_pil().save(path)
    print(path)

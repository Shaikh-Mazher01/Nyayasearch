import sys

import pdfplumber

from scripts.extract_mapping import _lines, find_headings, words_from_ocr, words_from_text_layer

pdf = pdfplumber.open("data/raw/ipc_bns_comparison.pdf")
scanned = [i + 1 for i, p in enumerate(pdf.pages) if len(words_from_text_layer(p)) < 20]
print("scanned pages:", scanned)
n = int(sys.argv[1]) if len(sys.argv) > 1 else scanned[0]
page = pdf.pages[n - 1]
w = words_from_ocr(page)
print(n, "->", len(w), "OCR words, page width", page.width)
for line in _lines(w)[:30]:
    print(round(line[0]["x0"]), " ".join(x["text"] for x in line)[:110])
print(find_headings(w, float(page.width)))
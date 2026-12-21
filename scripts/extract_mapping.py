"""Builds data/mappings/section_map.json  (old law -> new law section map).  One file, nothing else needed.

    python -m scripts.extract_mapping                 # extract from the PDF, build the map, WRITE the json file
    python -m scripts.extract_mapping --dry-run       # same, but only print the report (writes the CSV, not the json)
    python -m scripts.extract_mapping --pages 40-140  # quick test on a page range (the json will then be partial!)
    python -m scripts.extract_mapping --ocr           # also read the scanned pages (needs pytesseract + Tesseract)
    python -m scripts.extract_mapping --include-carried   # also add 'carried' pairs with title match >= 0.6 (review them)

Where the final map comes from
  1. BASE_JSON below: IPC->BNS, CrPC->BNSS and Evidence Act->BSA pairs written by hand and checked against section titles.
  2. data/raw/ipc_bns_comparison.pdf: every IPC heading in the right column is paired with the BNS heading on the SAME ROW
     in the left column. A pair is added only if the IPC section is not already in BASE_JSON and its two titles look alike
     (similarity >= 0.5). BASE_JSON entries are never changed; pairs that contradict them are only listed for review.
Run it twice and you get the same file. The first existing json is saved as <name>.bak.
"""
import argparse
import csv
import difflib
import json
import re
import shutil
from pathlib import Path

import pdfplumber

from app.config import get_settings

HEAD = re.compile(r"^(\d{1,3}[A-Z]{0,2})\.$")
DASHES = "\u2014\u2013"
MIN_SAME_ROW_SIM = 0.5          # same-row pair needs at least this title similarity to be added
MIN_CARRIED_SIM = 0.6           # only used with --include-carried

NOTE = (
    "Old-law to new-law section map. IPC/CrPC base entries were written by hand and checked against parsed "
    "section titles; entries listed in extracted_additions were read from the official side-by-side comparison PDF "
    "(scripts/extract_mapping.py, same_row pairs). IEA->BSA is NOT verified. Confirm against the official table "
    "before relying on it."
)

# ---- the hand-written base (edit here if you want to correct or add an entry yourself) ------------------------------
BASE_JSON = r"""
{
 "IPC": {
  "old_name": "Indian Penal Code, 1860",
  "new_act": "BNS",
  "verified": true,
  "map": {
   "34": [
    "3"
   ],
   "107": [
    "45"
   ],
   "120A": [
    "61"
   ],
   "120B": [
    "61"
   ],
   "141": [
    "189"
   ],
   "146": [
    "191"
   ],
   "149": [
    "190"
   ],
   "153": [
    "192"
   ],
   "153A": [
    "196"
   ],
   "124A": [
    "152"
   ],
   "160": [
    "194"
   ],
   "171E": [
    "170"
   ],
   "182": [
    "217"
   ],
   "186": [
    "221"
   ],
   "188": [
    "223"
   ],
   "189": [
    "224"
   ],
   "191": [
    "227"
   ],
   "193": [
    "229"
   ],
   "201": [
    "238"
   ],
   "228A": [
    "72"
   ],
   "268": [
    "270"
   ],
   "269": [
    "271"
   ],
   "279": [
    "281"
   ],
   "292": [
    "294"
   ],
   "295A": [
    "299"
   ],
   "299": [
    "100"
   ],
   "300": [
    "101"
   ],
   "302": [
    "103"
   ],
   "304": [
    "105"
   ],
   "304A": [
    "106"
   ],
   "304B": [
    "80"
   ],
   "305": [
    "107"
   ],
   "306": [
    "108"
   ],
   "307": [
    "109"
   ],
   "308": [
    "110"
   ],
   "312": [
    "88"
   ],
   "313": [
    "89"
   ],
   "319": [
    "114"
   ],
   "320": [
    "116"
   ],
   "323": [
    "115"
   ],
   "324": [
    "118"
   ],
   "325": [
    "117"
   ],
   "326A": [
    "124"
   ],
   "330": [
    "120"
   ],
   "336": [
    "125"
   ],
   "337": [
    "125"
   ],
   "338": [
    "125"
   ],
   "341": [
    "126"
   ],
   "342": [
    "127"
   ],
   "349": [
    "128"
   ],
   "350": [
    "129"
   ],
   "351": [
    "130"
   ],
   "352": [
    "131"
   ],
   "353": [
    "132"
   ],
   "354": [
    "74"
   ],
   "354A": [
    "75"
   ],
   "354B": [
    "76"
   ],
   "354C": [
    "77"
   ],
   "354D": [
    "78"
   ],
   "362": [
    "138"
   ],
   "363": [
    "137"
   ],
   "364A": [
    "140"
   ],
   "366": [
    "87"
   ],
   "370": [
    "143"
   ],
   "375": [
    "63"
   ],
   "376": [
    "64"
   ],
   "376A": [
    "66"
   ],
   "376D": [
    "70"
   ],
   "378": [
    "303"
   ],
   "379": [
    "303"
   ],
   "380": [
    "305"
   ],
   "381": [
    "306"
   ],
   "383": [
    "308"
   ],
   "384": [
    "308"
   ],
   "390": [
    "309"
   ],
   "391": [
    "310"
   ],
   "392": [
    "309"
   ],
   "395": [
    "310"
   ],
   "403": [
    "314"
   ],
   "405": [
    "316"
   ],
   "406": [
    "316"
   ],
   "409": [
    "316"
   ],
   "410": [
    "317"
   ],
   "411": [
    "317"
   ],
   "415": [
    "318"
   ],
   "416": [
    "319"
   ],
   "419": [
    "319"
   ],
   "420": [
    "318"
   ],
   "425": [
    "324"
   ],
   "441": [
    "329"
   ],
   "454": [
    "331"
   ],
   "463": [
    "336"
   ],
   "465": [
    "336"
   ],
   "467": [
    "338"
   ],
   "468": [
    "336"
   ],
   "471": [
    "340"
   ],
   "489A": [
    "178"
   ],
   "493": [
    "81"
   ],
   "494": [
    "82"
   ],
   "498A": [
    "85"
   ],
   "499": [
    "356"
   ],
   "500": [
    "356"
   ],
   "503": [
    "351"
   ],
   "504": [
    "352"
   ],
   "505": [
    "353"
   ],
   "506": [
    "351"
   ],
   "509": [
    "79"
   ]
  },
  "notes": {
   "34": "BNS 3(5) - common intention is a sub-clause of section 3",
   "120A": "BNS 61(1)",
   "120B": "BNS 61(2)",
   "124A": "BNS 152 replaces sedition but is not an exact copy - read both",
   "420": "BNS 318(4); basic cheating (IPC 415) is BNS 318(1)",
   "302": "BNS 103(1)",
   "378": "BNS 303(1)",
   "379": "BNS 303(2)",
   "498A": "BNS 85; the meaning of cruelty is in BNS 86",
   "376": "BNS 64; definition of rape is BNS 63",
   "354": "BNS 74",
   "506": "BNS 351(2) and (3)",
   "499": "BNS 356(1); IPC 500 punishment is BNS 356(2)"
  }
 },
 "CRPC": {
  "old_name": "Code of Criminal Procedure, 1973",
  "new_act": "BNSS",
  "verified": true,
  "map": {
   "41": [
    "35"
   ],
   "50": [
    "47"
   ],
   "91": [
    "94"
   ],
   "102": [
    "106"
   ],
   "107": [
    "126"
   ],
   "125": [
    "144"
   ],
   "133": [
    "152"
   ],
   "144": [
    "163"
   ],
   "154": [
    "173"
   ],
   "156": [
    "175"
   ],
   "161": [
    "180"
   ],
   "164": [
    "183"
   ],
   "165": [
    "185"
   ],
   "167": [
    "187"
   ],
   "173": [
    "193"
   ],
   "190": [
    "210"
   ],
   "197": [
    "218"
   ],
   "200": [
    "223"
   ],
   "207": [
    "230"
   ],
   "227": [
    "250"
   ],
   "311": [
    "348"
   ],
   "313": [
    "351"
   ],
   "357A": [
    "396"
   ],
   "436A": [
    "479"
   ],
   "437": [
    "480"
   ],
   "438": [
    "482"
   ],
   "439": [
    "483"
   ],
   "482": [
    "528"
   ]
  },
  "notes": {}
 },
 "IEA": {
  "old_name": "Indian Evidence Act, 1872",
  "new_act": "BSA",
  "verified": false,
  "map": {
   "3": [
    "2"
   ],
   "24": [
    "22"
   ],
   "25": [
    "23"
   ],
   "27": [
    "23"
   ],
   "32": [
    "26"
   ],
   "45": [
    "39"
   ],
   "65B": [
    "63"
   ],
   "101": [
    "104"
   ],
   "114": [
    "119"
   ]
  },
  "notes": {}
 }
}
"""


# ---- 1. words with positions -----------------------------------------------------------------------------------------
def words_from_text_layer(page) -> list[dict]:
    return [{"text": w["text"], "x0": w["x0"], "top": w["top"]} for w in page.extract_words()]


def words_from_ocr(page, resolution: int = 200) -> list[dict]:
    import pytesseract
    from pytesseract import Output

    image = page.to_image(resolution=resolution).original
    data = pytesseract.image_to_data(image, output_type=Output.DICT)
    scale = 72 / resolution                       # pixels -> PDF points, same units as the text-layer path
    return [{"text": t, "x0": x * scale, "top": y * scale}
            for t, x, y in zip(data["text"], data["left"], data["top"]) if t and t.strip()]



# ---- 1b. table pages (the "Amended provisions comparative chart" pages) ----------------------------------------------
# These pages are NOT "12. Title.-" headings. They are a two-column table: section number + title on the left, section
# number + title on the right, page number at the far right. Which side is the new law is read from the page header.
NUM = re.compile(r"^(\d{1,3}[A-Z]{0,3}(?:-[A-Z]{1,2})?)[,.]?$")


def chart_kind(lines: list[list[dict]]):
    """('IPC'|'IEA', left_is_new_law) from the header lines of a chart page, or None if it is not a chart page."""
    toks = [(w["text"].upper().strip(",."), w["x0"]) for ln in lines[:3] for w in ln]

    def x(word: str):
        xs = [x0 for t, x0 in toks if t == word]
        return min(xs) if xs else None

    new_x = x("BHARATIYA")
    if new_x is None:
        return None
    if x("NYAYA") is not None and x("PENAL") is not None:
        return "IPC", new_x < x("PENAL")
    if x("SAKSHYA") is not None and x("EVIDENCE") is not None:
        return "IEA", new_x < x("EVIDENCE")
    return None


def table_rows(words: list[dict], page_width: float):
    """Rows that carry a section number in BOTH columns on the same line. Continuation lines (second/third section in a
    cell) and rows whose other side is '-' are left out on purpose: pairing them would need a guess."""
    lines = _lines(words)
    kind = chart_kind(lines)
    if not kind:
        return None, []
    act, left_new = kind
    split = page_width / 2
    rows = []
    for ln in lines[1:]:
        left = next((w for w in ln if w["x0"] < 130 and NUM.match(w["text"])), None)
        right = next((w for w in ln if split - 30 <= w["x0"] <= split + 35 and NUM.match(w["text"])), None)
        if not (left and right):
            continue
        l_title = " ".join(w["text"] for w in ln if left["x0"] < w["x0"] < split - 30)
        r_title = " ".join(w["text"] for w in ln if right["x0"] < w["x0"] < split + 190)
        a, b = NUM.match(left["text"]).group(1), NUM.match(right["text"]).group(1)
        old, new = (b, a) if left_new else (a, b)
        old_t, new_t = (r_title, l_title) if left_new else (l_title, r_title)
        rows.append({"act": act, "old": old, "new": new, "old_title": old_t, "new_title": new_t,
                     "orient": "new_left" if left_new else "old_left"})
    return act, rows


# ---- 2. section headings in each column ------------------------------------------------------------------------------
def _lines(words: list[dict]) -> list[list[dict]]:
    lines: list[list[dict]] = []
    for w in sorted(words, key=lambda item: (item["top"], item["x0"])):
        if lines and abs(lines[-1][0]["top"] - w["top"]) <= 3:
            lines[-1].append(w)
        else:
            lines.append([w])
    return [sorted(line, key=lambda item: item["x0"]) for line in lines]


def _title(rest: list[dict]) -> str:
    out = []
    for w in rest[:12]:
        text = w["text"]
        cut = re.split(f"[{DASHES}]", text)[0]
        out.append(cut)
        if cut != text:                           # reached the dash that ends the heading
            break
    return re.sub(r"\s+", " ", " ".join(out)).strip(" .")


def find_headings(words: list[dict], page_width: float) -> dict[str, list[dict]]:
    found = {"left": [], "right": []}
    halves = {"left": [w for w in words if w["x0"] < page_width / 2],
              "right": [w for w in words if w["x0"] >= page_width / 2]}
    for side, ws in halves.items():
        if len(ws) < 5:
            continue
        xs = sorted(w["x0"] for w in ws)
        margin = xs[int(len(xs) * 0.05)]          # where this column's text starts
        for line in _lines(ws):
            first, rest = line[0], line[1:]
            if abs(first["x0"] - margin) > 12 or not rest or not HEAD.match(first["text"]):
                continue
            if rest[0]["text"][:1].isupper() or rest[0]["text"][:1] == "[":
                found[side].append({"no": first["text"][:-1], "top": first["top"], "title": _title(rest)})
    return found


# ---- 3. pairing ------------------------------------------------------------------------------------------------------
def similarity(a: str, b: str) -> float:
    norm = lambda s: re.sub(r"[^a-z ]", "", s.lower()).split()
    wa, wb = set(norm(a)), set(norm(b))
    if not wa or not wb:
        return 0.0
    contain = len(wa & wb) / min(len(wa), len(wb))
    ratio = difflib.SequenceMatcher(None, " ".join(norm(a)), " ".join(norm(b))).ratio()
    return round(max(contain, ratio), 2)


def extract_pairs(pdf_path: Path, pages: range, use_ocr: bool, chunk: int = 25) -> list[dict]:
    """The PDF is re-opened every `chunk` pages: one long session keeps growing in memory and gets killed."""
    pairs, last_left, scanned = [], None, 0
    numbers = list(pages)
    for start in range(0, len(numbers), chunk):
        with pdfplumber.open(pdf_path) as pdf:
            for number in numbers[start:start + chunk]:
                page = pdf.pages[number - 1]
                words = words_from_text_layer(page)
                read_by = "text"
                if len(words) < 20:               # scanned page: no text layer
                    scanned += 1
                    if not use_ocr:
                        page.flush_cache()
                        continue
                    try:
                        words, read_by = words_from_ocr(page), "ocr"
                    except Exception as exc:
                        print(f"page {number}: OCR failed ({type(exc).__name__}: {str(exc)[:80]})")
                        use_ocr = False
                        page.flush_cache()
                        continue
                heads = find_headings(words, float(page.width))
                if not heads["left"] and not heads["right"]:          # not the heading layout: try the chart-table layout
                    act, rows = table_rows(words, float(page.width))
                    for r in rows:
                        pairs.append({"act": act, "ipc": r["old"], "bns": r["new"], "ipc_title": r["old_title"],
                                      "bns_title": r["new_title"], "page": number, "method": "table",
                                      "read_by": read_by, "orient": r["orient"],
                                      "title_sim": similarity(r["old_title"], r["new_title"])})
                    if rows:
                        page.flush_cache()
                        continue
                page.flush_cache()
                events = sorted([(h["top"], 0, "L", h) for h in heads["left"]]
                                + [(h["top"], 1, "R", h) for h in heads["right"]], key=lambda e: (e[0], e[1]))
                for top, _, side, h in events:
                    if side == "L":
                        last_left = h
                        continue
                    same = next((l for l in heads["left"] if abs(l["top"] - top) <= 4), None)
                    partner, how = (same, "same_row") if same else (last_left, "carried")
                    if partner:
                        pairs.append({"act": "IPC", "ipc": h["no"].upper(), "bns": partner["no"].upper(),
                                      "ipc_title": h["title"], "bns_title": partner["title"], "page": number,
                                      "method": how, "read_by": read_by,
                                      "title_sim": similarity(h["title"], partner["title"])})
    if scanned:
        print(f"{scanned} page(s) had no text layer" + ("" if use_ocr else " and were skipped (use --ocr to read them)"))
    return pairs


# ---- 4. decide what goes into the map --------------------------------------------------------------------------------
def finalize_table_pairs(pairs: list[dict], valid_new: dict[str, set[str]] | None) -> list[dict]:
    """Chart I and Chart II are the same table written twice (new|old and old|new). Merge the two readings of one pair into
    one row, mark it `mirror` when BOTH readings agree, and flag pairs whose new-law section is not in the parsed Act."""
    merged: dict[tuple, dict] = {}
    rest = []
    for p in pairs:
        if p["method"] != "table":
            rest.append(p)
            continue
        key = (p["act"], p["ipc"], p["bns"])
        if key in merged:
            merged[key]["mirror"] = merged[key]["mirror"] or merged[key]["orient"] != p["orient"]
        else:
            merged[key] = {**p, "mirror": False}
    for p in merged.values():
        sections = (valid_new or {}).get("BNS" if p["act"] == "IPC" else "BSA")
        p["corpus_ok"] = True if sections is None else p["bns"] in sections
    return rest + list(merged.values())


def classify(pairs: list[dict], current: dict[str, list[str]] | dict[str, dict[str, list[str]]]) -> None:
    """status: agree (already in the base, same new section) | conflict (base says something else) | new (not in the base).
    `current` is either one old->new dict (IPC only, the old call) or {"IPC": {...}, "IEA": {...}}."""
    by_act = current if current and all(isinstance(v, dict) for v in current.values()) else {"IPC": current}
    for p in pairs:
        known = by_act.get(p.get("act", "IPC"), {}).get(p["ipc"])
        p["status"] = "new" if known is None else ("agree" if p["bns"] in known else "conflict")


def trustworthy(p: dict, same_row_only: bool = False) -> bool:
    if same_row_only:
        return p["method"] == "same_row"
    return p["method"] == "same_row" or p["title_sim"] >= MIN_CARRIED_SIM


def accept(p: dict, include_carried: bool = False) -> bool:
    """The rule that decides whether a NEW pair is added to the map."""
    if p["status"] != "new":
        return False
    if p["method"] == "table":
        # read from the chart table: the new-law section must exist in the parsed Act, and the pair must be confirmed by the
        # mirrored chart or have similar titles
        return bool(p.get("corpus_ok", True)) and (p.get("mirror", False) or p["title_sim"] >= MIN_SAME_ROW_SIM)
    if p["method"] == "same_row":
        return p["title_sim"] >= MIN_SAME_ROW_SIM
    return include_carried and p["title_sim"] >= MIN_CARRIED_SIM


def build_map(pairs: list[dict], include_carried: bool = False) -> tuple[dict, dict[str, dict[str, list[str]]]]:
    data = {"_meta": {"note": NOTE, "effective_date": "2024-07-01"}}
    data.update(json.loads(BASE_JSON))
    classify(pairs, {act: data[act]["map"] for act in ("IPC", "IEA")})
    additions: dict[str, dict[str, list[str]]] = {"IPC": {}, "IEA": {}}
    for p in pairs:
        act = p.get("act", "IPC")
        p["decision"] = "added" if accept(p, include_carried) else (
            "kept_base" if p["status"] == "agree" else "REVIEW" if p["status"] == "conflict" else "rejected")
        if p["decision"] == "added" and p["bns"] not in additions[act].setdefault(p["ipc"], []):
            additions[act][p["ipc"]].append(p["bns"])
    for act, adds in additions.items():
        for old, new in adds.items():
            data[act]["map"][old] = new
    sort_key = lambda s: (int("".join(c for c in s if c.isdigit()) or 0), s)
    data["_meta"]["extracted_additions"] = sorted(additions["IPC"], key=sort_key)
    data["_meta"]["extracted_additions_iea"] = sorted(additions["IEA"], key=sort_key)
    return data, additions


def parse_page_range(spec: str, total: int) -> range:
    first, _, last = spec.partition("-")
    return range(max(1, int(first)), min(int(last or first), total) + 1)


def main() -> None:
    settings = get_settings()
    ap = argparse.ArgumentParser(description="Build section_map.json from the comparison PDF + the hand-written base")
    ap.add_argument("--pdf", type=Path, default=settings.raw_dir / "ipc_bns_comparison.pdf")
    ap.add_argument("--pages", default="1-9999", help="page range, e.g. 40-140")
    ap.add_argument("--ocr", action="store_true", help="read scanned pages with Tesseract")
    ap.add_argument("--include-carried", action="store_true", help="also add 'carried' pairs with title similarity >= 0.6")
    ap.add_argument("--dry-run", action="store_true", help="report only, do not write the json")
    ap.add_argument("--map", type=Path, default=settings.mapping_path, help="json file to write")
    ap.add_argument("--out", type=Path, default=settings.mapping_path.parent / "extracted_pairs.csv", help="csv with every pair")
    args = ap.parse_args()

    if not args.pdf.exists():
        raise SystemExit(f"Comparison PDF not found: {args.pdf}\nPut it in data/raw/ as ipc_bns_comparison.pdf")
    with pdfplumber.open(args.pdf) as pdf:
        total = len(pdf.pages)
    pages = parse_page_range(args.pages, total)
    print(f"reading {args.pdf.name}: pages {pages.start}-{pages.stop - 1} of {total} (about 2 minutes for all pages) ...")

    pairs = extract_pairs(args.pdf, pages, args.ocr)
    valid_new = None
    if settings.sections_path.exists():           # needs `python -m ingestion.run_ingest --parse-only` first
        valid_new = {"BNS": set(), "BSA": set()}
        for line in settings.sections_path.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            if rec.get("short") in valid_new:
                valid_new[rec["short"]].add(str(rec["section_no"]))
    else:
        print("note: data/processed/sections.jsonl not found, so chart-table pairs are NOT checked against the parsed Acts")
    pairs = finalize_table_pairs(pairs, valid_new)
    data, additions = build_map(pairs, args.include_carried)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    fields = ["act", "ipc", "bns", "decision", "status", "method", "mirror", "corpus_ok", "title_sim", "ipc_title", "bns_title", "page", "read_by"]
    with args.out.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(sorted(pairs, key=lambda p: (p["decision"], p["ipc"], p["page"])))

    count = lambda key, value: sum(p[key] == value for p in pairs)
    print(f"\n{len(pairs)} pairs read from the PDF  ->  {args.out}")
    print(f"  same_row: {count('method', 'same_row')}   carried: {count('method', 'carried')}   table: {count('method', 'table')}"
          f"   (table pairs confirmed by the mirrored chart: {sum(bool(p.get('mirror')) for p in pairs)})")
    print(f"  added to the map: {count('decision', 'added')}   already in base: {count('decision', 'kept_base')}   "
          f"rejected (weak): {count('decision', 'rejected')}   conflicts with base: {count('decision', 'REVIEW')}")
    base_maps = {act: json.loads(BASE_JSON)[act]["map"] for act in ("IPC", "IEA")}
    for p in [p for p in pairs if p["decision"] == "REVIEW" and p["method"] in ("same_row", "table")]:
        act = p.get("act", "IPC")
        print(f"  REVIEW {act} {p['ipc']}: base says {base_maps[act][p['ipc']]}, PDF page {p['page']} says {p['bns']}")
    off = [p for p in pairs if p["method"] == "table" and not p.get("corpus_ok", True)]
    if off:
        print(f"  {len(off)} chart pair(s) point at a section that is not in the parsed Act (OCR error?): "
              + ", ".join(f"{p['ipc']}->{p['bns']}" for p in off[:8]))
    sizes = {block: len(data[block]["map"]) for block in ("IPC", "CRPC", "IEA")}
    print(f"\nmap contents: {sizes}   ({len(additions['IPC'])} IPC and {len(additions['IEA'])} IEA entries came from the PDF)")

    if args.dry_run:
        print("dry run: json not written")
        return
    if args.map.exists():
        shutil.copy(args.map, args.map.with_name(args.map.name + ".bak"))
    args.map.parent.mkdir(parents=True, exist_ok=True)
    args.map.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {args.map}")
    print("next: python -m ingestion.run_ingest --parse-only      (fills old_equivalent_section)")


if __name__ == "__main__":
    main()
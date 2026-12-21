"""The chart-table reader in scripts/extract_mapping.py (the scanned 'Amended provisions comparative chart' pages)."""
from scripts.extract_mapping import accept, classify, finalize_table_pairs, table_rows

W = 612.0


def line(top, *cells):
    """cells: (x0, text) pairs on one printed line."""
    return [{"x0": x, "top": top, "text": t} for x, t in cells]


def page(header_new_left: bool, rows):
    head = [(105, "BHARATIYA"), (170, "NYAYA"), (316, "INDIAN"), (360, "PENAL")] if header_new_left else \
           [(105, "INDIAN"), (150, "PENAL"), (316, "BHARATIYA"), (380, "NYAYA")]
    words = line(10, *head)
    for i, cells in enumerate(rows):
        words += line(40 + i * 12, *cells)
    return words


def test_new_law_on_the_left():
    words = page(True, [[(105, "70"), (153, "Gang"), (176, "Rape"), (303, "376D"), (358, "Gang"), (380, "Rape"), (507, "3")]])
    act, rows = table_rows(words, W)
    assert act == "IPC"
    assert (rows[0]["old"], rows[0]["new"], rows[0]["orient"]) == ("376D", "70", "new_left")
    assert rows[0]["new_title"] == "Gang Rape" and rows[0]["old_title"] == "Gang Rape"


def test_old_law_on_the_left_gives_the_same_pair():
    words = page(False, [[(98, "376D"), (150, "Gang"), (176, "Rape"), (306, "70"), (351, "Gang"), (376, "Rape"), (507, "3")]])
    _, rows = table_rows(words, W)
    assert (rows[0]["old"], rows[0]["new"], rows[0]["orient"]) == ("376D", "70", "old_left")


def test_continuation_and_dash_rows_are_not_paired():
    words = page(False, [
        [(98, "376D"), (150, "Gang"), (306, "70"), (351, "Gang")],
        [(94, "376DA"), (150, "Punishment")],                        # second old section of the same cell: no guess
        [(98, "86"), (150, "Cruelty"), (313, "-")],                  # nothing on the other side
    ])
    _, rows = table_rows(words, W)
    assert [(r["old"], r["new"]) for r in rows] == [("376D", "70")]


def test_page_without_chart_header_is_ignored():
    assert table_rows(line(10, (100, "Some"), (140, "text")), W) == (None, [])


def _pair(old, new, orient, sim=0.1):
    return {"act": "IPC", "ipc": old, "bns": new, "method": "table", "orient": orient, "title_sim": sim,
            "ipc_title": "", "bns_title": "", "page": 5, "read_by": "ocr"}


def test_mirror_confirmation_and_corpus_check():
    pairs = [_pair("376D", "70", "new_left"), _pair("376D", "70", "old_left"),      # same pair, both charts
             _pair("999", "70", "new_left"), _pair("420", "3760", "new_left", 0.9)]  # 3760 = OCR error, not an Act section
    pairs = finalize_table_pairs(pairs, {"BNS": {"70"}, "BSA": set()})
    assert len(pairs) == 3                                              # the mirrored pair was merged
    classify(pairs, {"IPC": {}, "IEA": {}})
    by_old = {p["ipc"]: p for p in pairs}
    assert by_old["376D"]["mirror"] and accept(by_old["376D"])          # confirmed by both charts, no title needed
    assert not accept(by_old["999"])                                   # one reading, titles differ: stays rejected
    assert not accept(by_old["420"])                                   # new-law section not in the parsed Act


def test_conflict_with_base_is_not_added():
    p = finalize_table_pairs([_pair("420", "999", "new_left"), _pair("420", "999", "old_left")], None)
    classify(p, {"IPC": {"420": ["318"]}, "IEA": {}})
    assert p[0]["status"] == "conflict" and not accept(p[0])
"""Change-detection tests use SYNTHETIC statute-like text (fixtures, not legal data)."""
from legal.compare import compare_texts, normalise, punishment

OLD = ("Whoever dishonestly induces delivery of property shall be punished with imprisonment of either description "
       "for a term which may extend to three years, or with fine, or with both.")


def test_identical_after_normalisation_is_the_only_no_change_route():
    new = "(4) Whoever dishonestly induces delivery of property shall be punished with imprisonment of either description for a term which may extend to three years, or with fine, or with both."
    r = compare_texts(OLD, new, "OLD 1", "NEW 1", "direct_equivalent", "human_verified")
    assert "no_material_change_identified" in r.classes and "not_legally_reviewed" in r.classes
    assert r.evidence_level == "high"


def test_rewording_alone_is_not_a_mens_rea_change():
    new = "Whoever dishonestly causes delivery of property shall be punished with imprisonment of either description for a term which may extend to three years, or with fine, or with both."
    r = compare_texts(OLD, new, "O", "N")
    assert "mens_rea_changed" not in r.classes and "partially_changed" in r.classes
    assert "no_material_change_identified" not in r.classes and r.differences


def test_mens_rea_vocabulary_difference_is_flagged_for_review():
    new = OLD.replace("dishonestly", "fraudulently")
    r = compare_texts(OLD, new, "O", "N")
    assert "mens_rea_changed" in r.classes and r.feature_differences["mens_rea"]["new"] == ["fraud"]


def test_punishment_change_detected_from_terms_not_words():
    new = OLD.replace("three years", "five years")
    r = compare_texts(OLD, new, "O", "N")
    assert "punishment_changed" in r.classes
    assert r.feature_differences["punishment"]["max_years"] == {"old": [3], "new": [5]}


def test_time_limit_and_evidence_changes():
    a = "The officer shall forward the report within twenty-four hours to the Magistrate."
    b = "The officer shall forward the report within seventy-two hours to the Magistrate with a certificate."
    r = compare_texts(a, b, "O", "N")
    assert "procedural_requirement_changed" in r.classes and "evidence_requirement_changed" in r.classes


def test_missing_old_text_is_insufficient_not_unchanged():
    r = compare_texts(None, OLD, "IPC 420", "BNS 318(4)", "modified", "machine_checked")
    assert r.classes[0] == "insufficient_source_material" and "not_legally_reviewed" in r.classes
    assert "no_material_change_identified" not in r.classes
    assert compare_texts(OLD, "", "O", "N").classes[0] == "insufficient_source_material"


def test_no_direct_equivalent_short_circuits():
    r = compare_texts(OLD, None, "IPC 377", "", "no_direct_equivalent")
    assert r.classes[0] == "no_direct_equivalent"


def test_confidence_is_categorical_and_explains_itself():
    r = compare_texts(OLD, OLD, "O", "N", "direct_equivalent", "machine_checked")
    assert r.evidence_level == "low" and any("not human-verified" in x for x in r.evidence_reasons)
    r2 = compare_texts(OLD, OLD, "O", "N", "direct_equivalent", "human_verified", caveats=["OCR repairs present"])
    assert r2.evidence_level == "low"


def test_punishment_parser_on_real_shipped_text(statutes):
    p = punishment(statutes.get("BNS-318").subsection("(4)").text)
    assert p["max_years"] == [7] and p["fine_mandatory"] and not p["life_imprisonment"]
    assert punishment(statutes.get("BNS-103").text_retrieval)["death"] is True


def test_real_compare_without_old_text_reports_insufficient(statutes, crosswalk):
    from legal.compare import compare_provisions
    e = crosswalk.to_new("IPC", "420")[0]
    r = compare_provisions(statutes, e, ("IPC", "420"), ("BNS", "318(4)"))
    assert "insufficient_source_material" in r.classes and r.new_extract


def test_normalise_ignores_numbering_and_statute_names():
    assert normalise("(1) Section 5 of the Indian Penal Code, 1860") == ["secref", "of", "actref"]
    assert normalise("under section 318 of the Bharatiya Nyaya Sanhita") == ["under", "secref", "of", "actref"]

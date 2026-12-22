

def test_provision_with_subsection_and_sources(legal_client):
    r = legal_client.get("/v1/provisions/BNS/318", params={"subsection": "(4)"})
    j = r.json()
    assert r.status_code == 200 and "seven years" in j["text"] and j["verification_status"] == "unverified"
    assert j["source"]["authority"].startswith("India Code") and j["kind_label"] == "Central Act"


def test_original_vs_retrieval_text_and_ocr_warning(legal_client):
    o = legal_client.get("/v1/provisions/BSA/63", params={"text": "original"}).json()
    c = legal_client.get("/v1/provisions/BSA/63").json()
    assert "coomputer" in o["text"] or "elecntronic" in o["text"] or o["text"] != c["text"]
    assert o["text_warning"] and (o["ocr_repairs"] or o["ocr_suspects"])


def test_model_law_is_labelled(legal_client):
    assert "MODEL LAW" in legal_client.get("/v1/provisions/MTA/11").json()["kind_label"]


def test_missing_provision_and_subsection_errors_use_envelope(legal_client):
    r = legal_client.get("/v1/provisions/BNS/9999")
    assert r.status_code == 404 and r.json()["error"]["code"] == 404 and r.json()["error"]["request_id"]
    assert legal_client.get("/v1/provisions/BNS/103", params={"subsection": "(9)"}).status_code == 404


def test_pagination(legal_client):
    j = legal_client.get("/v1/provisions", params={"act": "BNS", "page_size": 10, "page": 2}).json()
    assert j["page"] == 2 and len(j["items"]) == 10 and j["total"] == 358 and j["pages"] == 36
    assert legal_client.get("/v1/provisions", params={"page_size": 101}).status_code == 422


def test_crosswalk_forward_and_reverse(legal_client):
    f = legal_client.get("/v1/crosswalk/old/IPC/420").json()
    assert f["found"] and f["entries"][0]["new"][0]["heading"] == "Cheating"
    assert "NOT legal verification" in f["entries"][0]["verification_note"]
    rev = legal_client.get("/v1/crosswalk/new/BNS/318(4)").json()
    assert any(e["old"]["ref"] == "420" for e in rev["entries"])


def test_unmapped_provision_says_no_mapping_is_claimed(legal_client):
    j = legal_client.get("/v1/crosswalk/old/IPC/9999").json()
    assert j["found"] is False and "No equivalent is claimed" in j["message"]


def test_compare_returns_insufficient_without_old_text_and_mens_rea_is_null(legal_client):
    j = legal_client.get("/v1/compare/IPC/420", params={"focus": "mens_rea"}).json()["results"][0]
    assert j["terms_set_differs"] is None and "insufficient_source_material" in j["classes"]
    full = legal_client.get("/v1/compare/IPC/420").json()["results"][0]
    assert full["comparison"]["legal_review"] == "not_legally_reviewed" and full["reported_changes_secondary"]


def test_compare_unmapped_is_404(legal_client):
    assert legal_client.get("/v1/compare/IPC/9999").status_code == 404


def test_markdown_report_has_required_sections(legal_client):
    md = legal_client.get("/v1/reports/comparison/IPC/420", params={"format": "md"}).text
    for h in ("OLD PROVISION", "NEW PROVISION", "COMPARISON", "LEGAL IMPACT", "SOURCE", "CONFIDENCE"):
        assert h in md


def test_electronic_evidence_pack(legal_client):
    j = legal_client.get("/v1/topics/electronic-evidence").json()
    ids = {p["id"] for p in j["provisions"]}
    assert {"BSA-61", "BSA-62", "BSA-63", "BNSS-94"} <= ids and j["certificate_requirement"]["clauses"]
    assert "OCR" in j["certificate_requirement"]["warning"]


def test_amendment_and_regime(legal_client):
    a = legal_client.get("/v1/amendments/BNS/318").json()
    assert a["repeal_and_savings"]["provision"] == "BNS-358" and a["amendment_history_status"] == "not recorded"
    assert "ITA-" in " ".join(legal_client.get("/v1/amendments/ITA/66C").json()["omitted_sections_in_act"][:1] or ["ITA-"])
    before = legal_client.get("/v1/regime", params={"offence_date": "2024-06-30"}).json()
    after = legal_client.get("/v1/regime", params={"offence_date": "2024-07-01"}).json()
    assert before["substantive_law"].startswith("IPC") and after["substantive_law"].startswith("BNS")
    assert "358" in "".join(before["savings_text"])


def test_temporal_warning_when_act_not_yet_in_force(legal_client):
    j = legal_client.get("/v1/provisions/BNS/318", params={"as_of": "2023-01-01"}).json()
    assert "not in force" in j["temporal_warning"]


def test_scenario_triage_is_candidates_only(legal_client):
    j = legal_client.post("/v1/scenario", json={"facts": "He forged a document and cheated me; I have whatsapp screenshots."}).json()
    assert {i["issue"] for i in j["issues"]} >= {"forgery / false documents", "electronic evidence"}
    assert any("not legal advice" in x.lower() for x in j["limitations"])


def test_review_queue_lists_unverified_first(legal_client):
    j = legal_client.get("/v1/review/queue", params={"page_size": 5}).json()
    assert j["total"] > 300 and j["items"][0]["verification_status"] == "unverified"


def test_v1_returns_503_when_legal_data_missing(services):
    from fastapi.testclient import TestClient

    from app.main import create_app
    assert TestClient(create_app(services)).get("/v1/provisions/BNS/318").status_code == 503


def test_readiness_and_liveness(legal_client, services):
    from fastapi.testclient import TestClient

    from app.main import create_app
    assert legal_client.get("/health/live").json() == {"status": "alive"}
    assert legal_client.get("/health/ready").status_code == 200
    services.crosswalk = None
    assert TestClient(create_app(services)).get("/health/ready").status_code == 503


def test_optional_api_key_protects_v1(legal_client):
    legal_client.app.state.services.settings.api_keys = "k1-abcdefghijklmnop"
    assert legal_client.get("/v1/provisions/BNS/318").status_code == 401
    assert legal_client.get("/v1/provisions/BNS/318", headers={"X-API-Key": "k1-abcdefghijklmnop"}).status_code == 200

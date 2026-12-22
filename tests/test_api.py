import json

from fastapi.testclient import TestClient

from app.main import create_app


def client(services):
    return TestClient(create_app(services))


def test_health_and_docs(services):
    c = client(services)
    body = c.get("/health").json()
    assert body["status"] == "ok" and body["sections_loaded"] == 9 and body["ready"] is True
    assert c.get("/docs").status_code == 200
    assert "X-Request-ID" in c.get("/health").headers


def test_section_and_acts(services):
    c = client(services)
    assert c.get("/section/bns/318").json()["title"] == "Cheating"
    assert c.get("/section/BNS/9999").status_code == 404
    assert c.get("/acts").json()["BNS"] == 5


def test_map_endpoint(services):
    c = client(services)
    body = c.get("/map/ipc/420").json()
    assert body["new_act"] == "BNS" and body["new_sections"][0]["title"] == "Cheating" and body["verified"] is True
    assert c.get("/map/ipc/99999").status_code == 404


def test_map_endpoint_returns_subsections(services):
    c = client(services)
    body = c.get("/map/ipc/420").json()
    sub = body["subsections"][0]
    assert sub["new_ref"] == "318(4)" and sub["punishment_changed"] is False and sub["verified"] is False
    # a provision that only the subsection table knows, and a subsection typed by the user
    assert c.get("/map/ipc/417").json()["subsections"][0]["new_ref"] == "318(2)"
    assert c.get("/map/iea/65B(4)").json()["subsections"][0]["new_ref"] == "63(4)"
    assert c.get("/map/ipc/99999").status_code == 404


def test_ask(services):
    c = client(services)
    r = c.post("/ask", json={"question": "What is Section 318 of BNS?", "debug": True})
    body = r.json()
    assert r.status_code == 200 and body["route"] == "lookup" and body["citations"][0]["id"] == "BNS-318"
    assert body["run_id"] and body["debug"]["context_ids"] == ["BNS-318"]
    assert c.post("/ask", json={"question": ""}).status_code == 422


def test_ask_stream_sse(services):
    c = client(services)
    with c.stream("POST", "/ask/stream", json={"question": "What is Section 318 of BNS?"}) as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        text = "".join(r.iter_text())
    events = [json.loads(l[6:]) for l in text.splitlines() if l.startswith("data: ")]
    assert events[0]["type"] == "meta" and events[-1]["type"] == "final"
    assert events[-1]["type"] == "final" and not any(e["type"] == "token" for e in events)


def test_feedback_is_stored(services, tmp_path):
    c = client(services)
    run_id = c.post("/ask", json={"question": "What is Section 318 of BNS?"}).json()["run_id"]
    r = c.post("/feedback", json={"run_id": run_id, "score": 0, "key": "wrong_section", "comment": "bad"})
    assert r.status_code == 200 and r.json()["stored_locally"] is True
    saved = (tmp_path / "feedback.jsonl").read_text().splitlines()
    assert json.loads(saved[0])["run_id"] == run_id
    assert c.post("/feedback", json={"run_id": run_id, "score": 5}).status_code == 422


def test_admin_routes_need_the_key(services):
    c = client(services)
    assert c.get("/metrics").status_code == 401
    assert c.get("/metrics", headers={"X-API-Key": "wrong"}).status_code == 401
    ok = c.get("/metrics", headers={"X-API-Key": "Zq81-vNd47-Lm20-Xc95"})
    assert ok.status_code == 200 and "zero_citation_rate" in ok.json()
    assert c.post("/ingest", data={"short": "BSA", "act_name": "x", "year": 2023},
                  files={"file": ("a.pdf", b"x")}).status_code == 401


def test_admin_routes_locked_when_no_key_configured(services):
    services.settings.admin_api_key = ""
    assert client(services).get("/metrics", headers={"X-API-Key": "anything"}).status_code == 403


def test_rate_limit_and_body_limit(services):
    services.settings.rate_limit_per_minute = 2
    c = client(services)
    codes = [c.get("/acts").status_code for _ in range(4)]
    assert codes == [200, 200, 429, 429]
    assert c.get("/health").status_code == 200                         # health is never limited
    services.settings.rate_limit_per_minute = 1000
    big = client(services).post("/ask", content=b"x" * 200_000, headers={"content-type": "application/json"})
    assert big.status_code == 413

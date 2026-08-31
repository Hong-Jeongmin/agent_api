import pytest
from fastapi.testclient import TestClient

from backend.app.api.deps import get_db
from backend.app.main import app


@pytest.fixture()
def client(session):
    app.dependency_overrides[get_db] = lambda: session
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_analyze_data_csv_upload_returns_basic_stats_and_records_chat_history(client):
    csv_bytes = b"value,site\n1.0,1\n2.0,1\n3.0,2\n4.0,2\n"
    response = client.post("/data/analyze", files={"file": ("sample.csv", csv_bytes, "text/csv")})
    assert response.status_code == 200
    body = response.json()
    assert body["row_count"] == 4
    assert "value" in [row["column"] for row in body["basic_stats"]["table"]]
    assert body["answer"]
    assert any(a["name"] == "sample.csv" for a in body["artifacts"])

    messages = client.get(f"/threads/{body['thread_id']}/messages").json()
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert "sample.csv" in messages[0]["content"]


def test_analyze_data_json_rows_runs_site_correlation_when_columns_present(client):
    rows = [
        {"hard_bin": 1, "site": 1, "VTH_P1": -0.45},
        {"hard_bin": 7, "site": 3, "VTH_P1": -0.20},
    ]
    response = client.post("/data/analyze", json={"rows": rows, "file_name": "manual_input.json"})
    assert response.status_code == 200
    body = response.json()
    assert "site_correlation" in body
    assert "parametric_analysis" in body


def test_analyze_data_appends_to_existing_thread(client):
    thread = client.post("/threads", json={"title": "existing"}).json()
    response = client.post("/data/analyze", json={"rows": [{"a": 1}], "thread_id": thread["id"]})
    assert response.status_code == 200
    assert response.json()["thread_id"] == thread["id"]


def test_analyze_data_rejects_empty_rows(client):
    response = client.post("/data/analyze", json={"rows": []})
    assert response.status_code == 400

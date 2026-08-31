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


def test_list_lot_ids_returns_seeded_lots(client):
    response = client.get("/tools/lot-ids")
    assert response.status_code == 200
    assert set(response.json()) == {"ABC123", "LOT-9F21", "LOT-9F22", "LOT-8C03", "LOT-8C04", "LOT-7A55"}

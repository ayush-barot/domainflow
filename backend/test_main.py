from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_health():
    assert client.get("/health").json()["status"] == "ok"

def test_valid_label():
    result = client.post("/api/v1/domains/validate", json={"name": "My-Portfolio"})
    assert result.status_code == 200
    assert result.json()["name"] == "my-portfolio"
    assert result.json()["availability"] == "not_checked"

def test_invalid_label():
    assert client.post("/api/v1/domains/validate", json={"name": "-invalid"}).status_code == 422

def test_reserved():
    assert client.post("/api/v1/domains/validate", json={"name": "admin"}).json()["reserved"]

from test_auth import client
from test_domains import account

def test_domain_quota(client):
    headers = account(client, "quota@example.com")
    for i in range(5):
        assert client.post("/api/v1/domains", json={"name":f"site-{i}"}, headers=headers).status_code == 201
    assert client.post("/api/v1/domains", json={"name":"extra"}, headers=headers).status_code == 409

def test_auth_throttle(client):
    for _ in range(10):
        client.post("/api/v1/auth/login", json={"email":"bad","password":"short"})
    result = client.post("/api/v1/auth/login", json={"email":"bad","password":"short"})
    assert result.status_code == 429
    assert result.headers["Retry-After"] == "60"

from test_auth import client

def account(client, email):
    response = client.post("/api/v1/auth/register", json={"email": email, "password": "long-test-password"})
    assert response.status_code == 201
    return {"Authorization": "Bearer " + response.json()["access_token"]}

def test_domain_lifecycle(client):
    first = account(client, "first@example.com")
    second = account(client, "second@example.com")
    root = "/api/v1/domains"
    assert client.get(root + "/availability", params={"name": "portfolio"}).json()["available"]
    assert client.post(root, json={"name": "portfolio"}).status_code == 401
    assert client.post(root, json={"name": "admin"}, headers=first).status_code == 409
    response = client.post(root, json={"name": "Portfolio"}, headers=first)
    assert response.status_code == 201
    domain = response.json()
    assert domain["name"] == "portfolio" and not domain["dns_active"]
    assert not client.get(root + "/availability", params={"name": "portfolio"}).json()["available"]
    assert client.post(root, json={"name": "portfolio"}, headers=second).status_code == 409
    assert client.get(root, headers=second).json() == []
    assert client.get(root, headers=first).json() == [domain]
    path = root + "/" + str(domain["id"])
    assert client.delete(path, headers=second).status_code == 404
    assert client.delete(path, headers=first).status_code == 204
    assert client.get(root + "/availability", params={"name": "portfolio"}).json()["available"]

def test_invalid_name(client):
    assert client.get("/api/v1/domains/availability", params={"name": "bad.name"}).status_code == 422

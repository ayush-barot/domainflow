from test_auth import client
from test_domains import account

def test_record_lifecycle(client):
    owner = account(client, "owner@example.com")
    other = account(client, "other@example.com")
    domain = client.post("/api/v1/domains", json={"name":"portfolio"}, headers=owner).json()
    root = "/api/v1/domains/" + str(domain["id"])
    url = root + "/dns/records"
    body = {"type":"A","value":"8.8.8.8"}
    assert client.put(url, json=body, headers=other).status_code == 404
    assert client.put(url, json=body, headers=owner).json()["status"] == "pending"
    assert client.put(url, json={"type":"CNAME","value":"example.org"}, headers=owner).status_code == 409
    assert client.get(url, headers=owner).json()[0]["value"] == "8.8.8.8"
    assert client.delete(root, headers=owner).status_code == 409
    assert client.delete(url+"/A", headers=owner).status_code == 204
    assert client.get(url, headers=owner).json()[0]["deleted"] is True
    assert client.delete(root, headers=owner).status_code == 409

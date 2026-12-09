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


def test_multi_value_mx_caa_srv_edit_retry_and_history(client):
    owner = account(client, "multi-dns@example.com")
    domain = client.post("/api/v1/domains", json={"name": "multi-dns"}, headers=owner).json()
    did = domain["id"]
    root = f"/api/v1/domains/{did}"
    url = f"{root}/dns/records"

    # Multiple values per type
    a1 = client.post(url, json={"type": "A", "value": "8.8.8.8", "ttl": 300}, headers=owner)
    assert a1.status_code == 201
    a2 = client.post(url, json={"type": "A", "value": "1.1.1.1", "ttl": 600}, headers=owner)
    assert a2.status_code == 201
    assert client.post(url, json={"type": "A", "value": "8.8.8.8", "ttl": 300}, headers=owner).status_code == 409

    # MX, CAA, SRV records
    assert client.post(url, json={"type": "MX", "value": "10 mx1.example.org", "ttl": 300}, headers=owner).status_code == 201
    assert client.post(url, json={"type": "MX", "value": "20 mx2.example.org", "ttl": 300}, headers=owner).status_code == 201
    assert client.post(url, json={"type": "CAA", "value": "0 issue letsencrypt.org", "ttl": 300}, headers=owner).status_code == 201
    assert client.post(url, json={"type": "SRV", "value": "10 5 443 svc.example.org", "ttl": 300}, headers=owner).status_code == 201

    # Domain details reflects count
    details = client.get(root, headers=owner).json()
    assert details["record_count"] == 6
    assert details["pending_changes"] == 6

    # Edit specific record by ID and delete by ID
    rec_id = a1.json()["id"]
    patched = client.patch(f"{url}/{rec_id}", json={"value": "9.9.9.9", "ttl": 900}, headers=owner)
    assert patched.status_code == 200
    assert patched.json()["value"] == "9.9.9.9"

    assert client.delete(f"{url}/{rec_id}", headers=owner).status_code == 204
    rows = client.get(url, headers=owner).json()
    assert sum(1 for r in rows if r["type"] == "A" and not r["deleted"]) == 1

    # Retry endpoint clears sync_error
    assert client.post(f"{url}/{rec_id}/retry", headers=owner).status_code == 200

    # History recorded
    history = client.get(f"{root}/dns/history", headers=owner).json()
    assert len(history) >= 8
    assert history[0]["action"] == "retry_queued"

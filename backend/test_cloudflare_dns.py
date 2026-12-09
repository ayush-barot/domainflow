import json
import httpx
import pytest
from cloudflare_dns import CloudflareDNSClient, MARKER
from dns import build_rrset, RecordRequest

def test_scoped_batch_and_conflict():
    calls = []
    existing = [{"id":"old", "name":"portfolio.example.org", "type":"A", "content":"1.1.1.1", "ttl":300, "comment":MARKER}]
    def handler(req):
        assert req.headers["Authorization"] == "Bearer test-token"
        if req.url.path.endswith("/batch"):
            calls.append(json.loads(req.content))
            return httpx.Response(200, json={"success":True,"result":{}})
        if req.url.path.endswith("/dns_records"):
            assert req.url.params["name.exact"] == "portfolio.example.org"
            return httpx.Response(200,json={"success":True,"result":existing,"result_info":{"total_pages":1}})
        return httpx.Response(200,json={"success":True,"result":{"name":"example.org","status":"active"}})
    adapter=CloudflareDNSClient("test-token","a"*32,"example.org",httpx.MockTransport(handler))
    try:
        rr=build_rrset("portfolio","example.org",RecordRequest(type="A",value="8.8.8.8"))
        adapter.apply([rr])
        assert calls[0]["deletes"] == [{"id":"old"}]
        assert calls[0]["posts"][0]["content"] == "8.8.8.8"
        assert calls[0]["posts"][0]["proxied"] is False
        existing[0]["comment"]="manual"
        with pytest.raises(ValueError,match="Unmanaged"):
            adapter.apply([rr])
        with pytest.raises(ValueError,match="direct child"):
            adapter.apply([{**rr,"name":"example.org."}])
        assert len(calls)==1
    finally:
        adapter.close()

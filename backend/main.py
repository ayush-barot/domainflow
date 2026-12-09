import os
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

public_mode = os.getenv("DOMAINFLOW_PUBLIC_MODE") == "true"
if public_mode:
    from preflight import validate_public_config
    validate_public_config(os.environ)
app = FastAPI(title="Nexora", version="0.1.0", docs_url=None if public_mode else "/docs", redoc_url=None if public_mode else "/redoc", openapi_url=None if public_mode else "/openapi.json")
from domains import router as domains_router, RESERVED, normalize

class NameRequest(BaseModel):
    name: str

@app.get("/health")
def health():
    return {"status": "ok", "dns_provisioning": False}

@app.post("/api/v1/domains/validate")
def validate(request: NameRequest):
    name = normalize(request.name)
    return {"name": name, "valid": True, "reserved": name in RESERVED,
            "availability": "not_checked", "provisioning_enabled": False}

from auth import router as auth_router
app.include_router(auth_router)

app.include_router(domains_router)

from dns import router as dns_router
app.include_router(dns_router)

from admin import router as admin_router
app.include_router(admin_router)

from records import router as records_router
app.include_router(records_router)

from abuse import router as abuse_router
from security import protect
app.include_router(abuse_router)
from developer_tools import router as tools_router
app.include_router(tools_router)
from billing import router as billing_router
app.include_router(billing_router)
app.middleware('http')(protect)

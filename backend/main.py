import re
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="DomainFlow", version="0.1.0")
RESERVED = {"www", "api", "admin", "mail", "dns", "ns1", "ns2", "support", "app", "localhost"}
LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")

class NameRequest(BaseModel):
    name: str

@app.get("/health")
def health():
    return {"status": "ok", "dns_provisioning": False}

@app.post("/api/v1/domains/validate")
def validate(request: NameRequest):
    name = request.name.strip().lower()
    if not LABEL.fullmatch(name):
        raise HTTPException(422, "Invalid DNS label")
    return {"name": name, "valid": True, "reserved": name in RESERVED,
            "availability": "not_checked", "provisioning_enabled": False}

from auth import router as auth_router
app.include_router(auth_router)

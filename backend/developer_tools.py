import re
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from typing import Literal
from sqlalchemy import select
from sqlalchemy.orm import Session
from db import Domain, get_db
from domains import RESERVED

router = APIRouter(prefix="/api/v1/tools", tags=["developer tools"])

class NamingRequest(BaseModel):
    keywords: str = Field(min_length=1, max_length=160)
    style: Literal["modern", "professional", "minimal", "startup", "developer", "creative"] = "modern"
    max_length: int = Field(default=24, ge=4, le=63)

def candidates(body):
    words = re.findall(r"[a-z0-9]+", body.keywords.lower())[:6]
    suffixes = {
        "modern": ["nova", "flow", "grid", "lab"],
        "professional": ["studio", "works", "group", "hub"],
        "minimal": ["io", "one", "base", "core"],
        "startup": ["launch", "build", "forge", "spark"],
        "developer": ["dev", "code", "stack", "kit"],
        "creative": ["pixel", "craft", "wave", "bloom"],
    }[body.style]
    result = []
    for base in dict.fromkeys(["".join(words[:2]), *words]):
        if not base:
            continue
        for name in [base, *[base + s for s in suffixes], *[s + base for s in suffixes]]:
            if 1 <= len(name) <= body.max_length and name not in RESERVED and name not in result:
                result.append(name)
    return result[:16]

@router.post("/names")
def names(body: NamingRequest, db: Session = Depends(get_db)):
    options = candidates(body)
    taken = set(db.scalars(select(Domain.name).where(Domain.name.in_(options)))) if options else set()
    return {"method": "rule_based", "scope": "local_registry", "suggestions": [{"name": n, "available": n not in taken} for n in options]}

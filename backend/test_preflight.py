import pytest
from preflight import validate_public_config

def config():
    return {"JWT_SECRET":"0123456789abcdef"*4,"DATABASE_URL":"postgresql+psycopg://user:secret@db/app","DNS_PARENT_ZONE":"domains.example.org","RATE_LIMIT_BACKEND":"database"}

def test_preflight_configuration():
    validate_public_config(config())

@pytest.mark.parametrize("key,value", [
    ("JWT_SECRET","weak"),
    ("RATE_LIMIT_BACKEND","memory"),
    ("RATE_LIMIT_BACKEND",""),
    ("DNS_PARENT_ZONE","domainflow.test"),
    ("DATABASE_URL","sqlite://"),
    ("DNS_PUBLISH_ENABLED","true"),
    ("PUBLIC_REGISTRATION_ENABLED","true"),
])
def test_preflight_rejects_unsafe_configuration(key,value):
    env = config()
    env[key] = value
    with pytest.raises(ValueError):
        validate_public_config(env)

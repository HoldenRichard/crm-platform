"""Who can see what: one owner's data stays hidden from another, and tokens are checked."""
import dataclasses
import os
import subprocess
import sys
import time

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwk, jwt

from app import auth
from app.main import app

BODIES = {
    "/crm/businesses/{business_id}": {"name": "Hijacked"},
    "/crm/leads/{lead_id}/sms": {"body": "hi"},
    "/crm/leads/{lead_id}/state": {"state": "COMPLETED"},
    "/crm/leads/{lead_id}/note": {"note": "hi"},
    "/crm/businesses/{business_id}/templates/{purpose}": {"body": "hi"},
}
SIGNED_IN_ROUTES = [
    (method.upper(), path)
    for path, ops in app.openapi()["paths"].items()
    for method, op in ops.items()
    if op.get("security")
]
OWNED_ROUTES = [r for r in SIGNED_IN_ROUTES if "{" in r[1]]


def call(world, method, path, biz, lead, **kw):
    task = world.db.execute("SELECT id FROM tasks WHERE lead_id=%s LIMIT 1", (lead,)).fetchone()[0]
    url = path.format(business_id=biz, lead_id=lead, task_id=task, purpose="ACK")
    return world.http.request(method, url, json=BODIES.get(path) if method != "GET" else None, **kw)


def test_only_the_expected_routes_are_public():
    public = {
        path for path, ops in app.openapi()["paths"].items() for op in ops.values() if not op.get("security")
    }
    assert public == {
        "/health",
        "/webhooks/webform/{business_id}",
        "/webhooks/sms/{business_id}",
        "/webhooks/call/twiml/{business_id}",
        "/webhooks/call/status/{business_id}",
    }


@pytest.mark.parametrize("method,path", OWNED_ROUTES)
def test_another_owner_gets_403_and_the_real_owner_does_not(world, method, path):
    biz = world.business(owner="owner-a")
    world.business(owner="owner-b")
    lead = world.acked_lead(biz)
    world.sign_in("owner-b")
    assert call(world, method, path, biz, lead).status_code == 403
    world.sign_in("owner-a")
    assert call(world, method, path, biz, lead).status_code in (200, 201)


def test_the_business_list_shows_only_your_own(world):
    mine = world.business(owner="owner-a")
    world.business(owner="owner-b")
    world.sign_in("owner-a")
    assert [b["id"] for b in world.http.get("/crm/businesses").json()] == [str(mine)]


@pytest.mark.parametrize("method,path", SIGNED_IN_ROUTES)
def test_no_token_is_refused(world, method, path):
    biz = world.business()
    assert call(world, method, path, biz, world.new_lead(biz)).status_code in (401, 403)


@pytest.fixture
def token(monkeypatch):
    """Makes real signed tokens, with this test's key standing in for Kinde's."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    public = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode()

    async def jwks():
        return {"keys": [{**jwk.construct(public, "RS256").to_dict(), "kid": "k1"}]}

    monkeypatch.setattr(auth, "_get_jwks", jwks)
    monkeypatch.setattr(auth, "settings", dataclasses.replace(auth.settings, kinde_audience="https://crm.test"))

    def make(**claims):
        base = {"sub": "owner-a", "iss": "https://test.kinde.invalid", "exp": time.time() + 60}
        return jwt.encode({**base, "aud": "https://crm.test", **claims}, pem, "RS256", headers={"kid": "k1"})

    return make


@pytest.mark.parametrize(
    "claims,status",
    [
        ({}, 200),
        ({"aud": "https://another-app.test"}, 401),
        ({"aud": []}, 401),
        ({"iss": "https://someone-else.invalid"}, 401),
        ({"exp": 1}, 401),
    ],
)
def test_token_checks(world, token, claims, status):
    r = world.http.get("/crm/businesses", headers={"Authorization": f"Bearer {token(**claims)}"})
    assert r.status_code == status


@pytest.mark.parametrize(
    "provider,audience,starts", [("twilio", "", False), ("twilio", "https://crm.test", True), ("stub", "", True)]
)
def test_app_refuses_to_start_for_real_texting_without_an_audience(provider, audience, starts):
    env = {
        **os.environ,
        "PYTHONPATH": "apps/api",
        "SMS_PROVIDER": provider,
        "KINDE_AUDIENCE": audience,
        "TWILIO_ACCOUNT_SID": "test",
        "TWILIO_AUTH_TOKEN": "test",
        "TWILIO_FROM_NUMBER": "test",
    }
    r = subprocess.run([sys.executable, "-c", "import app.settings"], env=env, capture_output=True, text=True)
    assert (r.returncode == 0) is starts
    if not starts:
        assert "KINDE_AUDIENCE" in r.stderr

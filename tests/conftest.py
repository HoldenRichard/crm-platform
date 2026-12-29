"""Tests run against a real Postgres and Redis. Only the SMS provider and sign-in are faked."""
import os
from datetime import datetime, timezone
from uuid import uuid4

TEST_DB = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/sms_enforcer_test"
)
TEST_REDIS = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15")
# Every test empties these, so refuse anything that is not clearly a test database.
assert TEST_DB.endswith("_test"), "TEST_DATABASE_URL must name a database ending in _test"
assert TEST_REDIS.endswith("/15"), "TEST_REDIS_URL must use Redis database 15"
os.environ.update(
    DATABASE_URL=TEST_DB,
    REDIS_URL=TEST_REDIS,
    SMS_PROVIDER="stub",
    KINDE_ISSUER_URL="https://test.kinde.invalid",
    KINDE_AUDIENCE="",
)

import psycopg
import pytest
from fastapi.testclient import TestClient
from redis import Redis
from rq import Queue, SimpleWorker

from app.auth import get_current_user
from app.integrations.sms_provider import SendResult
from app.integrations.twilio_sms import TwilioSmsProvider
from app.main import app
from apps.worker import jobs
from scripts import migrate

LEAD_PHONE = "+15551234567"
OWNER_PHONE = "+15550001000"


@pytest.fixture(scope="session", autouse=True)
def schema():
    migrate.main()


@pytest.fixture
def db():
    with psycopg.connect(TEST_DB, autocommit=True) as conn:
        conn.execute(
            "TRUNCATE businesses, leads, events, lead_projection, tasks, sms_outbox, sms_templates CASCADE"
        )
        yield conn


@pytest.fixture
def redis():
    r = Redis.from_url(TEST_REDIS)
    r.flushdb()
    yield r
    r.flushdb()


class FakePhoneNetwork:
    """Stands in for Twilio: records texts, and can be told to fail."""

    def __init__(self):
        self.sent = []
        self.attempts = 0
        self.error = None
        self.during_send = None

    def send(self, _provider, to_phone, from_phone, body):
        self.attempts += 1
        if self.error:
            raise self.error
        self.sent.append((to_phone, body))
        if self.during_send:
            self.during_send()
        return SendResult(provider_msg_id=f"fake-{len(self.sent)}")

    def to(self, phone):
        return [body for to, body in self.sent if to == phone]


@pytest.fixture
def phones(monkeypatch):
    net = FakePhoneNetwork()
    monkeypatch.setattr(TwilioSmsProvider, "send_sms", lambda self, **kw: net.send(self, **kw))
    return net


def zone_where_it_is(hour):
    """A timezone whose local hour is `hour` right now, so tests do not depend on the clock."""
    offset = (hour - datetime.now(timezone.utc).hour + 11) % 24 - 11
    return f"Etc/GMT{-offset:+d}"


class World:
    def __init__(self, db, redis, phones):
        self.db, self.redis, self.phones = db, redis, phones
        self.http = TestClient(app)

    def business(self, owner="owner-a", hour=12):
        biz = uuid4()
        self.db.execute(
            "INSERT INTO businesses (id, name, owner_phone, timezone, sms_number, kinde_user_id)"
            " VALUES (%s, 'Test Plumbing', %s, %s, '+15550002000', %s)",
            (biz, OWNER_PHONE, zone_where_it_is(hour), owner),
        )
        return biz

    def sign_in(self, sub):
        app.dependency_overrides[get_current_user] = lambda: {"sub": sub}

    def new_lead(self, biz, phone=LEAD_PHONE):
        r = self.http.post(
            f"/webhooks/call/status/{biz}",
            data={"CallStatus": "no-answer", "From": phone, "CallSid": uuid4().hex},
        )
        assert r.status_code == 200
        self.run_queue()
        return self.db.execute(
            "SELECT id FROM leads WHERE business_id=%s AND primary_phone=%s ORDER BY created_at DESC",
            (biz, phone),
        ).fetchone()[0]

    def text_in(self, biz, body, phone=LEAD_PHONE):
        r = self.http.post(
            f"/webhooks/sms/{biz}", data={"From": phone, "Body": body, "MessageSid": uuid4().hex}
        )
        assert r.status_code == 200

    def run_queue(self):
        SimpleWorker([Queue("default", connection=self.redis)], connection=self.redis).work(
            burst=True, logging_level="ERROR"
        )

    def beat(self):
        """One heartbeat, the way the worker runs it."""
        jobs.ops_heartbeat_job(15)

    def due(self, lead, *task_types):
        self.db.execute(
            "UPDATE tasks SET due_at=now() WHERE lead_id=%s AND status='OPEN' AND task_type=ANY(%s)",
            (lead, list(task_types)),
        )

    def acked_lead(self, biz):
        """A lead that has had its first text, with follow-ups waiting."""
        lead = self.new_lead(biz)
        self.due(lead, "ACK_DUE")
        self.beat()
        assert self.state(lead) == "ACKED"
        return lead

    def state(self, lead):
        return self.db.execute("SELECT state FROM lead_projection WHERE lead_id=%s", (lead,)).fetchone()[0]

    def tasks(self, lead):
        return dict(self.db.execute("SELECT task_type, status FROM tasks WHERE lead_id=%s", (lead,)).fetchall())

    def outbox(self, lead):
        return self.db.execute(
            "SELECT purpose, status FROM sms_outbox WHERE lead_id=%s ORDER BY created_at", (lead,)
        ).fetchall()

    def alerts(self):
        return [b for b in self.phones.to(OWNER_PHONE) if "obligation" in b]


@pytest.fixture
def world(db, redis, phones):
    w = World(db, redis, phones)
    with w.http:
        yield w
    app.dependency_overrides.clear()

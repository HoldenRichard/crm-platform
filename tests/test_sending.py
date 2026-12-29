"""Sending the outbox: two senders at once, failures, and safe retries of a manual text."""
from uuid import uuid4

import pytest
from conftest import LEAD_PHONE, zone_where_it_is

from apps.worker import jobs


def queue_texts(world, biz, lead, *bodies):
    for body in bodies:
        world.db.execute(
            "INSERT INTO sms_outbox (id, business_id, lead_id, to_phone, body, purpose, idempotency_key, status)"
            " VALUES (%s, %s, %s, %s, %s, 'MANUAL', %s, 'PENDING')",
            (uuid4(), biz, lead, LEAD_PHONE, body, uuid4().hex),
        )


@pytest.fixture
def lead(world):
    world.biz = world.business()
    lead = world.acked_lead(world.biz)
    world.phones.sent.clear()
    world.phones.attempts = 0
    world.sign_in("owner-a")
    return lead


def test_two_senders_at_once_send_each_text_once(world, lead):
    queue_texts(world, world.biz, lead, "one", "two", "three")

    def second_sender_joins():
        if len(world.phones.sent) == 2:
            jobs.send_sms_outbox_job()  # its own connection, while the first is mid-send

    world.phones.during_send = second_sender_joins
    jobs.send_sms_outbox_job()
    assert sorted(world.phones.to(LEAD_PHONE)) == ["one", "three", "two"]


def test_a_sent_text_is_not_sent_again_when_recording_it_fails(world, lead):
    queue_texts(world, world.biz, lead, "hello")
    world.db.execute(
        "CREATE FUNCTION refuse() RETURNS trigger AS $$ BEGIN RAISE EXCEPTION 'disk full'; END $$ LANGUAGE plpgsql"
    )
    world.db.execute("CREATE TRIGGER refuse BEFORE INSERT ON events FOR EACH ROW EXECUTE FUNCTION refuse()")
    try:
        with pytest.raises(Exception, match="disk full"):
            jobs.send_sms_outbox_job()
    finally:
        world.db.execute("DROP FUNCTION refuse CASCADE")
    jobs.send_sms_outbox_job()
    assert world.phones.to(LEAD_PHONE) == ["hello"]
    assert world.outbox(lead)[-1] == ("MANUAL", "SENT")


def test_a_failed_text_is_not_retried_on_the_very_next_beat(world, lead):
    queue_texts(world, world.biz, lead, "hello")
    world.phones.error = RuntimeError("carrier down")
    world.beat()
    world.beat()
    assert world.phones.attempts == 1
    assert world.outbox(lead)[-1] == ("MANUAL", "FAILED")


def test_retries_stop_after_five_tries(world, lead):
    queue_texts(world, world.biz, lead, "hello")
    world.phones.error = RuntimeError("not a mobile number")
    for _ in range(8):
        jobs.send_sms_outbox_job()
        world.db.execute("UPDATE sms_outbox SET next_attempt_at = now()")
    assert world.phones.attempts == 5


def test_retrying_a_manual_text_with_the_same_key_returns_the_first_one(world, lead):
    text = {"body": "on my way", "idempotency_key": "k1"}
    first = world.http.post(f"/crm/leads/{lead}/sms", json=text).json()
    again = world.http.post(f"/crm/leads/{lead}/sms", json=text).json()
    assert again["id"] == first["id"]
    assert again["status"] == "SENT"
    assert world.phones.to(LEAD_PHONE) == ["on my way"]


def test_retrying_a_manual_text_that_failed_sends_it_now(world, lead):
    text = {"body": "on my way", "idempotency_key": "k1"}
    world.phones.error = RuntimeError("carrier down")
    assert world.http.post(f"/crm/leads/{lead}/sms", json=text).json()["status"] == "FAILED"
    world.phones.error = None
    assert world.http.post(f"/crm/leads/{lead}/sms", json=text).json()["status"] == "SENT"
    assert world.phones.to(LEAD_PHONE) == ["on my way"]


def test_the_same_key_on_another_lead_is_a_different_text(world, lead):
    other = world.new_lead(world.biz, phone="+15557654321")
    for target in (lead, other):
        world.http.post(f"/crm/leads/{target}/sms", json={"body": "on my way", "idempotency_key": "k1"})
    assert world.phones.to("+15557654321") == ["on my way"]


@pytest.fixture
def failed_follow_up(world):
    """A follow-up that failed during an outage. The carrier is back, so its retry is due."""
    world.biz = world.business()
    lead = world.acked_lead(world.biz)
    world.due(lead, "FOLLOWUP_1_DUE")
    world.phones.error = RuntimeError("carrier down")
    world.beat()
    assert ("FOLLOWUP_1", "FAILED") in world.outbox(lead)
    world.phones.error = None
    world.phones.sent.clear()
    world.db.execute("UPDATE sms_outbox SET next_attempt_at = now()")
    return lead


def test_a_failed_follow_up_is_retried(world, failed_follow_up):
    world.beat()
    assert len(world.phones.to(LEAD_PHONE)) == 1


def test_a_retry_waits_for_business_hours(world, failed_follow_up):
    world.db.execute("UPDATE businesses SET timezone = %s", (zone_where_it_is(22),))
    world.beat()
    world.beat()
    assert world.phones.to(LEAD_PHONE) == []


def test_a_retry_waits_while_a_reply_pauses_follow_ups(world, failed_follow_up):
    world.text_in(world.biz, "can you come Tuesday?")
    world.run_queue()
    world.beat()
    assert world.phones.to(LEAD_PHONE) == []


def test_a_retry_is_cancelled_once_the_job_is_done(world, failed_follow_up):
    world.sign_in("owner-a")
    world.http.post(f"/admin/leads/{failed_follow_up}/complete")
    world.run_queue()
    world.beat()
    assert world.phones.to(LEAD_PHONE) == []
    assert ("FOLLOWUP_1", "CANCELLED") in world.outbox(failed_follow_up)


def test_a_retry_does_not_slip_out_before_a_completed_job_is_processed(world, failed_follow_up):
    world.sign_in("owner-a")
    world.http.post(f"/admin/leads/{failed_follow_up}/complete")
    world.beat()  # sends before it processes new events
    assert world.phones.to(LEAD_PHONE) == []

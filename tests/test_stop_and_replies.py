"""STOP ends all texts to that person. Any other reply pauses follow-ups for 48 hours."""
from conftest import LEAD_PHONE, OWNER_PHONE

FOLLOWUPS = ("FOLLOWUP_1_DUE", "FOLLOWUP_2_DUE", "FOLLOWUP_3_DUE")


def queue_text(world, biz, lead, purpose="FOLLOWUP_1"):
    world.db.execute(
        "INSERT INTO sms_outbox (id, business_id, lead_id, to_phone, body, purpose, idempotency_key, status)"
        " VALUES (gen_random_uuid(), %s, %s, %s, 'queued earlier', %s, gen_random_uuid()::text, 'PENDING')",
        (biz, lead, LEAD_PHONE, purpose),
    )


def test_stop_ends_follow_ups_without_alerting_the_owner(world):
    biz = world.business()
    lead = world.acked_lead(biz)
    world.text_in(biz, "STOP")
    world.run_queue()
    world.due(lead, *FOLLOWUPS)
    world.beat()
    world.beat()
    assert len(world.phones.to(LEAD_PHONE)) == 1  # only the first text, from before
    assert world.alerts() == []


def test_stop_cancels_a_text_that_was_already_queued(world):
    biz = world.business()
    lead = world.acked_lead(biz)
    queue_text(world, biz, lead)
    # The STOP request itself flushes the outbox, before the worker has seen the event.
    world.text_in(biz, "stop")
    world.beat()
    assert "queued earlier" not in world.phones.to(LEAD_PHONE)
    assert ("FOLLOWUP_1", "CANCELLED") in world.outbox(lead)


def test_stop_covers_the_same_person_under_a_newer_lead(world):
    biz = world.business()
    old = world.acked_lead(biz)
    world.db.execute("UPDATE leads SET created_at = now() - interval '8 days'")
    world.text_in(biz, "STOP")  # too old to reuse, so this lands on a new lead
    world.run_queue()
    world.due(old, "FOLLOWUP_1_DUE")
    world.beat()
    # A web form may give the number without its country code.
    r = world.http.post(f"/webhooks/webform/{biz}", json={"phone": "5551234567", "submission_id": "s1"})
    assert r.status_code == 200
    world.run_queue()
    world.due(r.json()["lead_id"], "ACK_DUE")
    world.beat()
    assert len(world.phones.to(LEAD_PHONE)) == 1
    assert world.phones.to("5551234567") == []


def test_stop_for_one_business_does_not_affect_another(world):
    a, b = world.business(), world.business(owner="owner-b")
    world.acked_lead(a)
    world.text_in(a, "STOP")
    world.acked_lead(b)
    assert len(world.phones.to(LEAD_PHONE)) == 2


def test_manual_text_is_refused_after_stop(world):
    biz = world.business()
    lead = world.acked_lead(biz)
    world.sign_in("owner-a")
    assert world.http.post(f"/crm/leads/{lead}/sms", json={"body": "on my way"}).status_code == 201
    world.text_in(biz, "STOP")
    assert world.http.post(f"/crm/leads/{lead}/sms", json={"body": "one more"}).status_code == 409
    assert "one more" not in world.phones.to(LEAD_PHONE)


def test_owner_still_gets_texts_about_a_lead_who_said_stop(world):
    biz = world.business()
    lead = world.acked_lead(biz)
    world.text_in(biz, "STOP")
    task = world.db.execute("SELECT id FROM tasks WHERE lead_id=%s LIMIT 1", (lead,)).fetchone()[0]
    world.text_in(biz, f"DONE {str(task)[:8]}", phone=OWNER_PHONE)
    assert world.phones.to(OWNER_PHONE)[-1].startswith("Resolved.")


def test_a_reply_pauses_follow_ups_for_48_hours(world):
    biz = world.business()
    lead = world.acked_lead(biz)
    world.text_in(biz, "can you come Tuesday?")
    world.run_queue()
    world.due(lead, *FOLLOWUPS)
    world.beat()
    assert len(world.phones.to(LEAD_PHONE)) == 1
    assert world.alerts() == []
    hours = world.db.execute(
        "SELECT extract(epoch FROM paused_until - now()) / 3600 FROM lead_projection WHERE lead_id=%s", (lead,)
    ).fetchone()[0]
    assert 47.9 < hours <= 48


def test_follow_ups_resume_after_the_pause(world):
    biz = world.business()
    lead = world.acked_lead(biz)
    world.text_in(biz, "can you come Tuesday?")
    world.run_queue()
    world.due(lead, "FOLLOWUP_1_DUE")
    world.beat()
    assert world.tasks(lead)["FOLLOWUP_1_DUE"] == "OPEN"
    world.db.execute("UPDATE lead_projection SET paused_until = now()")
    world.due(lead, "FOLLOWUP_1_DUE")
    world.beat()
    assert len(world.phones.to(LEAD_PHONE)) == 2


def test_each_text_from_a_lead_shows_once_on_the_lead_page(world):
    biz = world.business()
    lead = world.acked_lead(biz)
    world.sign_in("owner-a")
    world.text_in(biz, "yes please")
    world.text_in(biz, "STOP")
    world.run_queue()

    messages = world.http.get(f"/crm/leads/{lead}/sms-thread").json()["messages"]
    assert [m["body"] for m in messages if m["direction"] == "inbound"] == ["yes please", "STOP"]

    labels = [t["label"] for t in world.http.get(f"/crm/leads/{lead}/timeline").json()["timeline"]]
    assert labels.count("Lead replied") == 1
    assert labels.count("Lead unsubscribed") == 1

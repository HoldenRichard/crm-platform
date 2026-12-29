"""The automated flow: first text, follow-ups, review request, and owner alerts."""
from conftest import LEAD_PHONE, OWNER_PHONE
from rq import Queue
from rq.job import Job

FOLLOWUPS = ["FOLLOWUP_1_DUE", "FOLLOWUP_2_DUE", "FOLLOWUP_3_DUE"]


def waiting_beats(redis):
    """Take the scheduled heartbeats out of the queue, as RQ's scheduler does, and count them."""
    registry = Queue("default", connection=redis).scheduled_job_registry
    ids = registry.get_job_ids()
    names = [Job.fetch(i, connection=redis).func_name for i in ids]
    for i in ids:
        registry.remove(i)
    return names.count("apps.worker.jobs.ops_heartbeat_job")


def test_heartbeat_keeps_going_when_a_beat_comes_early(world):
    world.beat()
    assert waiting_beats(world.redis) == 1
    world.beat()  # RQ rounds times down to a second, so this can be under 15 s later
    assert waiting_beats(world.redis) == 1


def test_starting_the_heartbeat_twice_does_not_double_it(world):
    world.beat()
    world.beat()
    assert waiting_beats(world.redis) == 1


def test_first_text_starts_the_follow_ups(world):
    lead = world.new_lead(world.business())
    world.due(lead, "ACK_DUE")
    world.beat()
    assert world.state(lead) == "ACKED"
    assert world.tasks(lead) == {"ACK_DUE": "SATISFIED", **dict.fromkeys(FOLLOWUPS, "OPEN")}


def test_texts_that_went_out_raise_no_overdue_alert(world):
    biz = world.business()
    lead = world.acked_lead(biz)
    world.due(lead, "FOLLOWUP_1_DUE")
    world.beat()
    assert world.tasks(lead)["FOLLOWUP_1_DUE"] == "SATISFIED"
    assert world.tasks(lead)["FOLLOWUP_2_DUE"] == "OPEN"
    assert world.alerts() == []


def test_owner_is_alerted_when_a_text_fails_and_the_late_send_closes_the_task(world):
    lead = world.new_lead(world.business())
    world.due(lead, "ACK_DUE")
    world.phones.error = RuntimeError("carrier down")
    world.beat()
    assert world.tasks(lead)["ACK_DUE"] == "OVERDUE"

    world.phones.error = None
    world.db.execute("UPDATE sms_outbox SET next_attempt_at = now()")  # the retry is due
    world.beat()
    world.beat()
    assert len(world.alerts()) == 1
    assert world.tasks(lead)["ACK_DUE"] == "SATISFIED"


def test_whole_flow_reaches_done_with_no_help(world):
    biz = world.business()
    lead = world.acked_lead(biz)
    world.due(lead, "FOLLOWUP_1_DUE")
    world.beat()
    assert world.state(lead) == "FOLLOWUP_PENDING"
    world.sign_in("owner-a")
    assert world.http.post(f"/admin/leads/{lead}/complete").status_code == 200
    world.run_queue()
    world.due(lead, "REVIEW_DUE", *FOLLOWUPS)
    world.beat()
    assert world.state(lead) == "DONE"
    # First text, one follow-up, review. No follow-up after the job was done.
    assert len(world.phones.to(LEAD_PHONE)) == 3
    assert "OPEN" not in world.tasks(lead).values()
    assert world.alerts() == []
    assert len(world.phones.to(OWNER_PHONE)) == 1  # the new-lead notice


def test_a_second_missed_call_does_not_double_the_follow_ups(world):
    biz = world.business()
    lead = world.acked_lead(biz)
    assert world.new_lead(biz) == lead
    world.due(lead, "ACK_DUE")
    world.beat()
    n = world.db.execute(
        "SELECT count(*) FROM tasks WHERE lead_id=%s AND status='OPEN' AND task_type LIKE 'FOLLOWUP%%'", (lead,)
    ).fetchone()[0]
    assert n == 3


def test_follow_ups_that_pile_up_overnight_go_out_one_at_a_time(world):
    lead = world.acked_lead(world.business())
    world.due(lead, "FOLLOWUP_1_DUE", "FOLLOWUP_2_DUE")
    world.beat()
    world.beat()
    assert len(world.phones.to(LEAD_PHONE)) == 2  # first text and one follow-up
    assert world.tasks(lead)["FOLLOWUP_2_DUE"] == "OPEN"
    assert world.alerts() == []


def test_after_hours_follow_up_waits_for_morning(world):
    lead = world.acked_lead(world.business(hour=22))
    world.due(lead, "FOLLOWUP_1_DUE")
    world.beat()
    assert len(world.phones.to(LEAD_PHONE)) == 1
    assert world.tasks(lead)["FOLLOWUP_1_DUE"] == "OPEN"
    assert world.alerts() == []


def test_state_set_on_the_dashboard_survives_later_events(world):
    biz = world.business()
    lead = world.acked_lead(biz)
    world.sign_in("owner-a")
    assert world.http.post(f"/crm/leads/{lead}/state", json={"state": "COMPLETED"}).status_code == 200
    world.text_in(biz, "thanks!")
    world.run_queue()
    assert world.state(lead) == "COMPLETED"

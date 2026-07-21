from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

ACK_SLA_SECONDS = 60
FOLLOWUP_SCHEDULE = [
    ("FOLLOWUP_1_DUE", timedelta(minutes=15)),
    ("FOLLOWUP_2_DUE", timedelta(hours=4)),
    ("FOLLOWUP_3_DUE", timedelta(hours=24)),
]
REVIEW_DELAY = timedelta(minutes=10)

@dataclass(frozen=True)
class Obligation:
    task_type: str
    due_at: datetime

def obligations_for_event(event_type: str, now: datetime) -> list[Obligation]:
    now = now.astimezone(timezone.utc)
    if event_type == "LEAD_INGESTED":
        return [Obligation("ACK_DUE", now + timedelta(seconds=ACK_SLA_SECONDS))]
    if event_type == "ACK_SENT":
        return [Obligation(tt, now + delta) for tt, delta in FOLLOWUP_SCHEDULE]
    if event_type == "JOB_COMPLETED":
        return [Obligation("REVIEW_DUE", now + REVIEW_DELAY)]
    return []

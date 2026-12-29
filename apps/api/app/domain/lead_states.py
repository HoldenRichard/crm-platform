from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from typing import Iterable

class LeadState(str, Enum):
    NEW = "NEW"
    ACKED = "ACKED"
    FOLLOWUP_PENDING = "FOLLOWUP_PENDING"
    COMPLETED = "COMPLETED"
    REVIEW_REQUESTED = "REVIEW_REQUESTED"
    DONE = "DONE"

# The owner moved the lead by hand, e.g. STATE_SET_COMPLETED.
STATE_SET_PREFIX = "STATE_SET_"

@dataclass(frozen=True)
class Event:
    id: int
    type: str

def reduce_state(events: Iterable[Event]) -> LeadState:
    state = LeadState.NEW
    for e in events:
        if e.type == "LEAD_INGESTED":
            state = LeadState.NEW
        elif e.type == "ACK_SENT":
            state = LeadState.ACKED
        elif e.type == "FOLLOWUP_SENT":
            if state in (LeadState.ACKED, LeadState.NEW, LeadState.FOLLOWUP_PENDING):
                state = LeadState.FOLLOWUP_PENDING
        elif e.type == "JOB_COMPLETED":
            state = LeadState.COMPLETED
        elif e.type == "REVIEW_SENT":
            state = LeadState.REVIEW_REQUESTED
        elif e.type == "DONE":
            state = LeadState.DONE
        elif e.type.startswith(STATE_SET_PREFIX):
            state = LeadState(e.type.removeprefix(STATE_SET_PREFIX))

    if state == LeadState.REVIEW_REQUESTED:
        return LeadState.DONE
    return state

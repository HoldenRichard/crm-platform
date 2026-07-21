from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


START_LOCAL = time(8, 0)
END_LOCAL = time(18, 0)  # 6pm


@dataclass(frozen=True)
class BusinessHoursDecision:
    can_send_now: bool
    next_send_at_utc: datetime | None


def within_business_hours(now_utc: datetime, tz_name: str) -> BusinessHoursDecision:
    now_utc = now_utc.astimezone(timezone.utc)
    tz = ZoneInfo(tz_name)
    local = now_utc.astimezone(tz)

    start_dt = datetime.combine(local.date(), START_LOCAL, tzinfo=tz)
    end_dt = datetime.combine(local.date(), END_LOCAL, tzinfo=tz)

    if start_dt <= local <= end_dt:
        return BusinessHoursDecision(True, None)

    # next window: if after end, next day at start; if before start, today at start
    if local > end_dt:
        next_local = start_dt + timedelta(days=1)
    else:
        next_local = start_dt

    return BusinessHoursDecision(False, next_local.astimezone(timezone.utc))

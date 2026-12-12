"""Dates for disposable publication scenarios, independent of archived issue dates."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo


def upcoming_overnight(now):
    if now.utcoffset() is None:
        raise ValueError('An aware qualification clock is required')
    kampala = ZoneInfo('Africa/Kampala')
    day = now.astimezone(kampala).date() + timedelta(days=3)
    start = datetime.combine(day, time(23, 30), kampala)
    return start, start + timedelta(hours=2)

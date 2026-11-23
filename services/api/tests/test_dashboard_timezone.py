from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfoNotFoundError

import pytest
from fastapi import HTTPException

from app.api import dashboard


@pytest.mark.parametrize(('utc_time', 'shanghai_time', 'utc_start'), [
    ('2026-11-22T15:59Z', '2026-11-22T23:59', '2026-11-21T16:00Z'),
    ('2026-11-22T16:00Z', '2026-11-23T00:00', '2026-11-22T16:00Z'),
    ('2026-11-22T23:59Z', '2026-11-23T07:59', '2026-11-22T16:00Z'),
    ('2026-11-23T00:00Z', '2026-11-23T08:00', '2026-11-22T16:00Z'),
])
def test_shanghai_day_bounds(utc_time, shanghai_time, utc_start):
    now = datetime.fromisoformat(utc_time)
    local = datetime.fromisoformat(shanghai_time)
    start, end = dashboard.local_day_bounds(now, 'Asia/Shanghai')
    assert now.astimezone(start.tzinfo).replace(tzinfo=None) == local
    assert start.date() == local.date()
    assert start == datetime.fromisoformat(utc_start)
    assert end == datetime.fromisoformat(utc_start) + timedelta(days=1)
    assert start <= now < end

    utc_day, _ = dashboard.local_day_bounds(now, 'UTC')
    assert utc_day == now.replace(hour=0, minute=0)


def test_profile_timezone_on_a_short_day():
    now = datetime(2026, 3, 8, 18, tzinfo=timezone.utc)
    start, end = dashboard.local_day_bounds(now, 'America/New_York')
    assert start == datetime(2026, 3, 8, 5, tzinfo=timezone.utc)
    assert end == datetime(2026, 3, 9, 4, tzinfo=timezone.utc)


def test_missing_timezone_data_stops_dashboard_before_queries(monkeypatch):
    def missing_zone(name):
        raise ZoneInfoNotFoundError(name)

    monkeypatch.setattr(dashboard, 'ZoneInfo', missing_zone)
    current = SimpleNamespace(profile=SimpleNamespace(timezone='Asia/Shanghai'))
    with pytest.raises(HTTPException) as error:
        dashboard.dashboard(db=None, current=current)
    assert error.value.status_code == 503
    assert 'tzdata' in error.value.detail

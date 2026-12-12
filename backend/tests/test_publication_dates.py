from datetime import datetime, timedelta

import pytest

from publishing.qualification_dates import upcoming_overnight


@pytest.mark.parametrize('instant, expected', [
    ('2026-12-12T17:51:39+00:00', '2026-12-15'),
    ('2026-12-31T20:59:59+00:00', '2027-01-03'),
    ('2026-12-31T21:00:00+00:00', '2027-01-04'),
    ('2028-02-26T12:00:00+00:00', '2028-02-29'),
])
def test_discovery_fixture_uses_kampala_calendar(instant, expected):
    now = datetime.fromisoformat(instant)
    start, end = upcoming_overnight(now)
    assert start.isoformat() == expected + 'T23:30:00+03:00'
    assert now < start < end < now + timedelta(days=31)
    assert end - start == timedelta(hours=2)
    assert end.date() == start.date() + timedelta(days=1)


def test_discovery_fixture_rejects_naive_clock():
    with pytest.raises(ValueError):
        upcoming_overnight(datetime(2026, 12, 12))

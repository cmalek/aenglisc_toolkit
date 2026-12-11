"""Tests for DateHumanizer (Task 13A)."""

import time
from datetime import UTC, datetime, timedelta

import pytest
from oeapp.services.date_humanizer import DateHumanizer

NOW = datetime(2026, 12, 10, 15, 0, 0)  # noqa: DTZ001 - naive UTC by convention


@pytest.fixture(autouse=True)
def utc_zone(monkeypatch):
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


@pytest.fixture
def humanizer():
    return DateHumanizer(now=lambda: NOW)


def test_just_now_and_future_moments(humanizer):
    assert humanizer.relative(NOW - timedelta(seconds=30)) == "just now"
    assert humanizer.relative(NOW + timedelta(hours=1)) == "just now"


def test_minutes_hours_singular_and_plural(humanizer):
    assert humanizer.relative(NOW - timedelta(minutes=1)) == "1 minute ago"
    assert humanizer.relative(NOW - timedelta(minutes=5)) == "5 minutes ago"
    assert humanizer.relative(NOW - timedelta(hours=1)) == "1 hour ago"
    assert humanizer.relative(NOW - timedelta(hours=7)) == "7 hours ago"


def test_yesterday_uses_the_local_calendar_day_not_24_hours(humanizer):
    assert humanizer.relative(datetime(2026, 12, 9, 23, 50)) == "yesterday"  # noqa: DTZ001
    assert humanizer.relative(datetime(2026, 12, 9, 1, 0)) == "yesterday"  # noqa: DTZ001
    assert humanizer.relative(datetime(2026, 12, 8, 23, 0)) == "2 days ago"  # noqa: DTZ001


def test_days_weeks_months_years_boundaries(humanizer):
    assert humanizer.relative(NOW - timedelta(days=13)) == "13 days ago"
    assert humanizer.relative(NOW - timedelta(days=14)) == "2 weeks ago"
    assert humanizer.relative(NOW - timedelta(weeks=8)) == "8 weeks ago"
    assert humanizer.relative(NOW - timedelta(days=60)) == "2 months ago"
    assert humanizer.relative(NOW - timedelta(days=30 * 23)) == "23 months ago"
    assert humanizer.relative(NOW - timedelta(days=30 * 24)) == "2 years ago"


def test_describe_formats_label_relative_and_calendar_date(humanizer):
    moment = datetime(2026, 12, 7, 9, 0)  # noqa: DTZ001
    assert humanizer.describe("Created", moment) == "Created 3 days ago · Dec 7, 2026"


def test_phrase_has_no_label_and_describe_is_label_plus_phrase(humanizer):
    moment = datetime(2026, 12, 7, 9, 0)  # noqa: DTZ001
    assert humanizer.phrase(moment) == "3 days ago · Dec 7, 2026"
    assert humanizer.phrase(None) == "unknown"
    assert humanizer.describe("Created", moment) == f"Created {humanizer.phrase(moment)}"


def test_naive_utc_is_converted_to_local_date_near_midnight(monkeypatch):
    monkeypatch.setenv("TZ", "Pacific/Auckland")  # UTC+13 in December
    time.tzset()
    humanizer = DateHumanizer(now=lambda: NOW)
    moment = datetime(2026, 12, 6, 23, 30)  # noqa: DTZ001
    assert humanizer.describe("Created", moment).endswith("· Dec 7, 2026")


def test_missing_moment_reads_unknown(humanizer):
    assert humanizer.describe("Created", None) == "Created: unknown"


def test_default_clock_is_naive_utc():
    humanizer = DateHumanizer()
    assert humanizer.relative(datetime.now(UTC).replace(tzinfo=None)) == "just now"

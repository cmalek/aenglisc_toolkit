"""Tests for :mod:`oeapp.services.backup_interval`."""

from __future__ import annotations

import pytest

from oeapp.services.backup_interval import BackupInterval, IntervalUnit

H = IntervalUnit.HOURS
M = IntervalUnit.MINUTES


@pytest.mark.parametrize(
    ("minutes", "expected"),
    [
        (720, H),
        (90, M),
        (1440, H),
        (30, M),
        (60, H),
        (10, M),
        (1500, M),
        (1560, M),
        (0, M),
        (59, M),
        (1441, M),
    ],
)
def test_unit_for(minutes, expected):
    assert BackupInterval.unit_for(minutes) is expected


@pytest.mark.parametrize(
    ("minutes", "expected"),
    [(720, True), (90, False), (30, False), (60, True), (1500, False)],
)
def test_hours_allowed(minutes, expected):
    assert BackupInterval.hours_allowed(minutes) is expected


@pytest.mark.parametrize(
    ("minutes", "expected"),
    [
        (720, None),
        (
            90,
            "Hours is unavailable because 90 minutes is not a whole number of hours.",
        ),
        (
            45,
            "Hours is unavailable because 45 minutes is less than one hour.",
        ),
        (
            1500,
            "Hours is unavailable because 1500 minutes is more than 24 hours.",
        ),
        (
            1441,
            "Hours is unavailable because 1441 minutes is more than 24 hours.",
        ),
        (
            0,
            "Hours is unavailable because 0 minutes is less than one hour.",
        ),
        (
            59,
            "Hours is unavailable because 59 minutes is less than one hour.",
        ),
    ],
)
def test_hours_unavailable_reason(minutes, expected):
    assert BackupInterval.hours_unavailable_reason(minutes) == expected


@pytest.mark.parametrize(
    ("minutes", "unit", "expected"),
    [(720, H, 12), (90, M, 90), (10, M, 30), (5000, M, 1440)],
)
def test_to_display(minutes, unit, expected):
    assert BackupInterval.to_display(minutes, unit) == expected


@pytest.mark.parametrize(
    ("value", "unit", "expected"),
    [(12, H, 720), (90, M, 90), (25, H, 1440), (5, M, 30)],
)
def test_to_minutes(value, unit, expected):
    assert BackupInterval.to_minutes(value, unit) == expected


def test_display_range():
    assert BackupInterval.display_range(H) == (1, 24)
    assert BackupInterval.display_range(M) == (30, 1440)


@pytest.mark.parametrize("minutes", range(60, 1441, 60))
def test_round_trip(minutes):
    assert (
        BackupInterval.to_minutes(BackupInterval.to_display(minutes, H), H) == minutes
    )

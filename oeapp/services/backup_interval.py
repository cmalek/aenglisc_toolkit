"""Backup interval ranges and minutes/hours unit conversion (Qt-free)."""

from __future__ import annotations

from enum import StrEnum
from typing import Final


class IntervalUnit(StrEnum):
    """Unit in which a backup interval is shown to the user."""

    #: Interval shown in minutes.
    MINUTES = "minutes"
    #: Interval shown in whole hours.
    HOURS = "hours"


class BackupInterval:
    """
    Limits and conversions for the backup interval and backup count.

    The interval is stored in minutes; the Preferences dialog may show it in
    minutes or whole hours. These limits are dialog policy only:
    ``BackupService`` does not use them (ADR D4). The class lives in
    ``services`` only because it is Qt-free business rules.
    """

    #: Smallest allowed interval, in minutes.
    MIN_MINUTES: Final[int] = 30
    #: Largest allowed interval, in minutes.
    MAX_MINUTES: Final[int] = 1440
    #: Default interval, in minutes.
    DEFAULT_MINUTES: Final[int] = 720
    #: Smallest allowed number of retained backups.
    MIN_BACKUPS: Final[int] = 1
    #: Largest allowed number of retained backups.
    MAX_BACKUPS: Final[int] = 25
    #: Default number of retained backups.
    DEFAULT_BACKUPS: Final[int] = 5
    #: Minutes in one hour.
    MINUTES_PER_HOUR: Final[int] = 60

    @staticmethod
    def hours_allowed(minutes: int) -> bool:
        """
        Return whether ``minutes`` can be shown as whole hours.

        Args:
            minutes: Stored interval in minutes

        Returns:
            True for whole-hour values from 60 to 1440 minutes.

        """
        per_hour = BackupInterval.MINUTES_PER_HOUR
        return (
            per_hour <= minutes <= BackupInterval.MAX_MINUTES
            and minutes % per_hour == 0
        )

    @staticmethod
    def unit_for(minutes: int) -> IntervalUnit:
        """
        Return the unit in which to display ``minutes``.

        Args:
            minutes: Stored interval in minutes

        Returns:
            ``HOURS`` when hours are allowed, else ``MINUTES``.

        """
        if BackupInterval.hours_allowed(minutes):
            return IntervalUnit.HOURS
        return IntervalUnit.MINUTES

    @staticmethod
    def hours_unavailable_reason(minutes: int) -> str | None:
        """
        Explain why hours cannot be used for ``minutes``.

        Args:
            minutes: Stored interval in minutes

        Returns:
            None when hours are allowed, otherwise a user-facing reason.

        """
        if BackupInterval.hours_allowed(minutes):
            return None
        if minutes < BackupInterval.MINUTES_PER_HOUR:
            return (
                f"Hours is unavailable because {minutes} minutes is less than one hour."
            )
        if minutes > BackupInterval.MAX_MINUTES:
            return (
                f"Hours is unavailable because {minutes} minutes is more than 24 hours."
            )
        return (
            f"Hours is unavailable because {minutes} minutes is not a "
            "whole number of hours."
        )

    @staticmethod
    def display_range(unit: IntervalUnit) -> tuple[int, int]:
        """
        Return the inclusive spin-box range for ``unit``.

        Args:
            unit: Display unit

        Returns:
            ``(min, max)`` in that unit.

        """
        if unit is IntervalUnit.HOURS:
            return (1, BackupInterval.MAX_MINUTES // BackupInterval.MINUTES_PER_HOUR)
        return (BackupInterval.MIN_MINUTES, BackupInterval.MAX_MINUTES)

    @staticmethod
    def to_display(minutes: int, unit: IntervalUnit) -> int:
        """
        Convert stored minutes to a display value, clamped to range.

        Args:
            minutes: Stored interval in minutes
            unit: Display unit

        Returns:
            The value to show in ``unit``.

        """
        per_hour = BackupInterval.MINUTES_PER_HOUR
        value = minutes // per_hour if unit is IntervalUnit.HOURS else minutes
        low, high = BackupInterval.display_range(unit)
        return max(low, min(high, value))

    @staticmethod
    def to_minutes(value: int, unit: IntervalUnit) -> int:
        """
        Convert a display value to stored minutes, clamped to range.

        Args:
            value: Value shown in ``unit``
            unit: Display unit

        Returns:
            Interval in minutes, within ``MIN_MINUTES..MAX_MINUTES``.

        """
        per_hour = BackupInterval.MINUTES_PER_HOUR
        minutes = value * per_hour if unit is IntervalUnit.HOURS else value
        return max(BackupInterval.MIN_MINUTES, min(BackupInterval.MAX_MINUTES, minutes))

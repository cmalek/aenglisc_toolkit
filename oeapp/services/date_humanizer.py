"""Human wording for project timestamps (Task 13A)."""

from collections.abc import Callable
from datetime import UTC, datetime

#: Seconds in a minute.
_MINUTE: int = 60
#: Seconds in an hour.
_HOUR: int = 3600
#: Largest day count worded as days.
_MAX_DAYS: int = 13
#: Largest day count worded as weeks.
_MAX_WEEKS_DAYS: int = 59
#: Days per month used for the month bands.
_DAYS_PER_MONTH: int = 30
#: Largest month count worded as months.
_MAX_MONTHS: int = 23


def _utc_now() -> datetime:
    """
    Return the current moment as naive UTC (the models' convention).

    Returns:
        The current naive UTC datetime.

    """
    return datetime.now(UTC).replace(tzinfo=None)


def _local(moment: datetime) -> datetime:
    """
    Convert a naive UTC moment to naive local time.

    Args:
        moment: A naive UTC datetime.

    Returns:
        The same instant in local time, still naive.

    """
    return moment.replace(tzinfo=UTC).astimezone().replace(tzinfo=None)


def _plural(count: int, unit: str) -> str:
    """
    Word a count with a singular or plural unit.

    Args:
        count: The number of units.
        unit: The singular unit name.

    Returns:
        For example ``"1 minute ago"`` or ``"5 minutes ago"``.

    """
    return f"{count} {unit}{'' if count == 1 else 's'} ago"


class DateHumanizer:
    """
    Words naive-UTC moments as "3 days ago" plus a local calendar date.

    Pure and clock-injected; no Qt.

    Args:
        now: Returns the current naive UTC moment.

    """

    def __init__(self, now: Callable[[], datetime] = _utc_now) -> None:
        """
        Store the clock.

        Args:
            now: Returns the current naive UTC moment.

        """
        #: The injected clock.
        self._now = now

    def relative(self, moment: datetime) -> str:
        """
        Word how long ago a moment was.

        Args:
            moment: A naive UTC datetime.

        Returns:
            For example ``"just now"``, ``"5 minutes ago"``, ``"yesterday"``.

        """
        seconds = (self._now() - moment).total_seconds()
        if seconds < _MINUTE:
            return "just now"
        if seconds < _HOUR:
            return _plural(int(seconds // _MINUTE), "minute")
        days = (_local(self._now()).date() - _local(moment).date()).days
        if days == 0:
            return _plural(int(seconds // _HOUR), "hour")
        return self._days_or_more(days)

    def _days_or_more(self, days: int) -> str:
        """
        Word a gap of at least one local calendar day.

        Args:
            days: Local calendar days between the moment and now.

        Returns:
            The relative wording.

        """
        if days == 1:
            return "yesterday"
        if days <= _MAX_DAYS:
            return _plural(days, "day")
        if days <= _MAX_WEEKS_DAYS:
            return _plural(days // 7, "week")
        months = days // _DAYS_PER_MONTH
        if months <= _MAX_MONTHS:
            return _plural(months, "month")
        return _plural(months // 12, "year")

    def phrase(self, moment: datetime | None) -> str:
        """
        Word a moment with its relative and calendar forms, without a label.

        Args:
            moment: A naive UTC datetime, or None when unknown. A timezone-aware
                moment raises ``TypeError`` (the models store naive UTC).

        Returns:
            ``"3 days ago · Dec 7, 2026"`` or ``"unknown"``.

        Raises:
            TypeError: If ``moment`` is timezone-aware.

        """
        if moment is None:
            return "unknown"
        local = _local(moment)
        date = f"{local.strftime('%b')} {local.day}, {local.year}"
        return f"{self.relative(moment)} · {date}"

    def describe(self, label: str, moment: datetime | None) -> str:
        """
        Word a labelled moment with its relative and calendar forms.

        Args:
            label: The leading label, such as ``"Created"``.
            moment: A naive UTC datetime, or None when unknown.

        Returns:
            ``"Created 3 days ago · Dec 7, 2026"`` or ``"Created: unknown"``.

        """
        if moment is None:
            return f"{label}: unknown"
        return f"{label} {self.phrase(moment)}"

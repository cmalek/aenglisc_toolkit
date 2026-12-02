from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


class SessionMixin:
    """Mixin for models that need a session."""

    @classmethod
    def _get_session(cls) -> "Session":
        """
        Get the session from the application state.

        Returns:
            SQLAlchemy session

        """
        from oeapp.db import get_runtime_session  # noqa: PLC0415

        return get_runtime_session()


class SaveDeleteMixin(SessionMixin):
    """Mixin for models that need to save and delete."""

    def save(self, commit: bool = False) -> None:
        """
        Add the model to the session and flush it.

        The instance is expired after the flush, so its next read loads
        column values and collections from the database (ADR 0023 D3).
        The caller that owns the unit of work commits.

        Side Effects:
            Flushes the session and expires this instance; commits only when
            ``commit`` is true.

        Keyword Args:
            commit: Also commit the session after the flush.

        """
        session = self._get_session()
        session.add(self)
        session.flush()
        session.expire(self)
        if commit:
            session.commit()

    def delete(self, commit: bool = False) -> None:
        """
        Delete the model from the session and flush.

        The caller that owns the unit of work commits.

        Side Effects:
            Flushes the deletion; commits only when ``commit`` is true.

        Keyword Args:
            commit: Also commit the session after the flush.

        Raises:
            DoesNotExist: If model does not exist

        """
        session = self._get_session()
        session.delete(self)
        session.flush()
        if commit:
            session.commit()

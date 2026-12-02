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

    def save(self) -> None:
        """
        Add the model to the session and flush it. The caller commits.

        Adds and flushes. The instance is expired after the flush, so its
        columns reload on next access (ADR 0023 D3).

        Side Effects:
            Flushes the session and expires this instance.

        """
        session = self._get_session()
        session.add(self)
        session.flush()
        session.expire(self)

    def delete(self) -> None:
        """
        Delete the model from the session and flush. The caller commits.

        Deletes the model and flushes (ADR 0023 D2).

        Side Effects:
            Flushes the deletion.

        Raises:
            DoesNotExist: If model does not exist

        """
        session = self._get_session()
        session.delete(self)
        session.flush()

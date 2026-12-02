"""Command pattern for undo/redo functionality."""

import functools
import logging
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from oeapp.models.mixins import SessionMixin

if TYPE_CHECKING:
    from sqlalchemy.orm import Session, SessionTransaction

#: ``Session.info`` key holding how many wrapped command steps are running.
_DEPTH_KEY = "command_unit_of_work_depth"

#: Logger for unit-of-work failures that cannot be raised.
_LOGGER = logging.getLogger(__name__)


def _unit_of_work(method: Callable[..., bool]) -> Callable[..., bool]:
    """
    Wrap a command's ``execute`` or ``undo`` so it runs as one unit of work.

    The outermost wrapped call opens a savepoint, keeps the method's writes
    only when it returns a truthy result, and then commits the session. A
    wrapped call made while another is running joins the outer unit of work.

    Args:
        method: The ``execute`` or ``undo`` function to wrap.

    Returns:
        The wrapping function, with ``__wrapped__`` set to ``method``.

    """

    @functools.wraps(method)
    def wrapper(self: "Command", *args: Any, **kwargs: Any) -> bool:
        if not isinstance(self, SessionMixin):
            return method(self, *args, **kwargs)
        session = self._get_session()
        depth = session.info.get(_DEPTH_KEY, 0)
        try:
            session.info[_DEPTH_KEY] = depth + 1
            if depth > 0:
                return method(self, *args, **kwargs)
            savepoint = _open_savepoint(session)
            try:
                ok = method(self, *args, **kwargs)
                _resolve_savepoint(session, savepoint, ok=ok)
            except BaseException:
                _abandon_unit_of_work(session, savepoint)
                raise
            _commit_unit_of_work(session)
            return ok
        finally:
            session.info[_DEPTH_KEY] = depth

    return wrapper


def _open_savepoint(session: "Session") -> "SessionTransaction":
    """
    Open the savepoint a command's writes go into.

    ``begin_nested()`` flushes pending edits first. When that flush fails,
    the session is rolled back so it stays usable; the pending edits are
    lost.

    Args:
        session: The session the command runs on.

    Raises:
        sqlalchemy.exc.SQLAlchemyError: Flushing the pending edits failed.

    Returns:
        The new savepoint.

    """
    try:
        return session.begin_nested()
    except BaseException:
        _roll_back_quietly(session)
        raise


def _resolve_savepoint(
    session: "Session", savepoint: "SessionTransaction", *, ok: bool
) -> None:
    """
    Keep or discard a finished command's writes.

    Args:
        session: The session the command ran on.
        savepoint: The savepoint opened for the command.

    Keyword Args:
        ok: The command's result; a falsy result discards its writes.

    Raises:
        sqlalchemy.exc.SQLAlchemyError: Committing the savepoint flushed
            unflushed writes and that flush failed.

    Side Effects:
        Commits or rolls back ``savepoint`` when it is still the open nested
        transaction. A command that committed or rolled back the session
        itself has already closed it.

    """
    if session.get_nested_transaction() is savepoint:
        if ok:
            savepoint.commit()
        else:
            savepoint.rollback()


def _abandon_unit_of_work(session: "Session", savepoint: "SessionTransaction") -> None:
    """
    Discard a failed command's writes and commit the edits made before it.

    Nothing is raised, so the caller re-raises the command's own exception.
    A secondary failure is logged and the session is rolled back.

    Args:
        session: The session the command ran on.
        savepoint: The savepoint opened for the command.

    Side Effects:
        Rolls back ``savepoint`` when it is still the open nested
        transaction, then commits the session, or rolls the session back if
        either step fails.

    """
    try:
        if session.get_nested_transaction() is savepoint:
            savepoint.rollback()
        session.commit()
    except Exception:
        _LOGGER.exception("Could not close a failed command's unit of work")
        _roll_back_quietly(session)


def _commit_unit_of_work(session: "Session") -> None:
    """
    Commit the session after a command's savepoint is resolved.

    Args:
        session: The session the command ran on.

    Raises:
        sqlalchemy.exc.SQLAlchemyError: The commit failed; the session has
            been rolled back.

    Side Effects:
        Commits the session, or rolls it back if the commit fails.

    """
    try:
        session.commit()
    except Exception:
        _roll_back_quietly(session)
        raise


def _roll_back_quietly(session: "Session") -> None:
    """
    Roll the session back without letting a failure mask the caller's error.

    Args:
        session: The session to roll back.

    Side Effects:
        Rolls back the session; a failure is logged, not raised.

    """
    try:
        session.rollback()
    except Exception:
        _LOGGER.exception("Could not roll back the session")


@dataclass
class CommandLocators:
    """
    The database rows a command acts on, by id.

    Locators say where a command's work lives *now*. They are not the
    command's undo snapshot: a command's ``before`` state and
    ``display_order_changes`` are never read from here.

    Args:
        sentence_ids: Sentences the command edits, removes, or restores.
        token_ids: Tokens the command annotates.
        idiom_ids: Idioms the command annotates.

    """

    #: Sentences the command edits, removes, or restores.
    sentence_ids: set[int] = field(default_factory=set)
    #: Tokens the command annotates.
    token_ids: set[int] = field(default_factory=set)
    #: Idioms the command annotates.
    idiom_ids: set[int] = field(default_factory=set)


@dataclass
class StackAdjustment:
    """
    What one ``execute`` or ``undo`` did to the rows other commands locate.

    Args:
        obsolete_sentence_ids: Sentences that no longer exist.
        token_sentence: Tokens that moved, mapped to the sentence they now
            belong to. Token ids themselves never change.
        obsolete_token_ids: Tokens that no longer exist.
        obsolete_idiom_ids: Idioms that no longer exist.

    """

    #: Sentences that no longer exist.
    obsolete_sentence_ids: set[int] = field(default_factory=set)
    #: Tokens that moved, mapped to the sentence they now belong to.
    token_sentence: dict[int, int] = field(default_factory=dict)
    #: Tokens that no longer exist.
    obsolete_token_ids: set[int] = field(default_factory=set)
    #: Idioms that no longer exist.
    obsolete_idiom_ids: set[int] = field(default_factory=set)

    def is_empty(self) -> bool:
        """
        Whether this adjustment changes nothing for other commands.

        Returns:
            ``True`` when no row was removed or moved.

        """
        return not (
            self.obsolete_sentence_ids
            or self.token_sentence
            or self.obsolete_token_ids
            or self.obsolete_idiom_ids
        )


class Command(ABC):
    """
    Base class for undoable commands.

    Besides ``execute`` and ``undo``, a command reports where its work lives
    (:meth:`locators`), what its last step removed or moved
    (:attr:`last_adjustment`), and follows rows that another command moved
    (:meth:`relocate`). Subclasses that keep the defaults are never dropped
    from the stack by :func:`~oeapp.commands.stack_maintenance.maintain_stack`.
    """

    #: Adjustment recorded by the most recent ``execute`` or ``undo``; ``None``
    #: until one is recorded.
    _last_adjustment: StackAdjustment | None = None
    #: Exception raised by the last failed ``execute`` or ``undo`` on the undo
    #: stack; ``None`` when it returned ``False`` or once the failure is reported.
    last_error: BaseException | None = None

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """
        Run each subclass's own ``execute`` and ``undo`` as a unit of work.

        Keyword Args:
            kwargs: Passed on to the parent ``__init_subclass__``.

        Side Effects:
            Replaces ``execute`` and ``undo`` defined on ``cls`` itself with
            wrappers from :func:`_unit_of_work`.

        """
        super().__init_subclass__(**kwargs)
        for name in ("execute", "undo"):
            method = cls.__dict__.get(name)
            if method is not None:
                setattr(cls, name, _unit_of_work(method))

    @abstractmethod
    def execute(self) -> bool:
        """
        Execute the command.

        Returns:
            True if successful, False otherwise

        """

    @abstractmethod
    def undo(self) -> bool:
        """
        Undo the command.

        Returns:
            True if successful, False otherwise

        """

    @abstractmethod
    def menu_text(self) -> str:
        """
        Get the plain-language name of the command.

        Returns:
            Short action name with no database ids, such as ``Add note``

        """

    def get_description(self) -> str:
        """
        Get human-readable description of the command, for logs.

        Returns:
            The same text as :meth:`menu_text`

        """
        return self.menu_text()

    @property
    def needs_full_reload(self) -> bool:
        """
        Whether the command needs a full reload of the project structure.

        Returns:
            True if the command needs a full reload, False otherwise

        """
        return False

    def locators(self) -> CommandLocators:
        """
        Get the rows this command acts on.

        Returns:
            Empty locators; a command with no locators is never dropped.

        """
        return CommandLocators()

    @property
    def last_adjustment(self) -> StackAdjustment:
        """
        Get what the most recent ``execute`` or ``undo`` removed or moved.

        Returns:
            The recorded adjustment, or an empty one when nothing was recorded.

        """
        if self._last_adjustment is None:
            self._last_adjustment = StackAdjustment()
        return self._last_adjustment

    @last_adjustment.setter
    def last_adjustment(self, adjustment: StackAdjustment) -> None:
        """
        Record what the step that just ran removed or moved.

        Args:
            adjustment: The adjustment for the step that just ran.

        """
        self._last_adjustment = adjustment

    def is_removal_of(self, sentence_id: int) -> bool:  # noqa: ARG002
        """
        Whether this command is the one that removes ``sentence_id``.

        A removal names the sentence it removes, so it must not be dropped
        when that sentence becomes obsolete.

        Args:
            sentence_id: Sentence to check.

        Returns:
            ``False``; only sentence removals override this.

        """
        return False

    def relocate(self, adjustment: StackAdjustment) -> None:  # noqa: B027
        """
        Follow rows that another command moved or removed.

        This is an optional hook, not an abstract method: a command with no
        locators has nothing to follow.

        Args:
            adjustment: What that command removed or moved.

        Side Effects:
            Subclasses update their own locator ids. Undo snapshots are left
            alone. The default does nothing.

        """

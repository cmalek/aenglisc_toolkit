"""Shared remembered-annotation actions for token menus."""

from collections.abc import Callable
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QMenu

    from oeapp.models.token import Token
    from oeapp.ui.main_window import MainWindowActions


class TokenActionMenu:
    """
    Adds the remember/propagate token actions to any :class:`QMenu`.

    Shared by the sentence right-click menu and the details-dock menu so both
    show the same labels, order and enable rules.

    Args:
        action_service: Service that performs the annotation actions.
        project_id: Callable returning the current project id, or ``None``.

    """

    #: Action labels, in the order they are added to a menu.
    LABELS: Final[tuple[str, ...]] = (
        "Remember globally",
        "Remember for project",
        "Propagate annotation",
        "Force propagate meaning",
    )

    def __init__(
        self,
        action_service: "MainWindowActions",
        project_id: Callable[[], int | None],
    ) -> None:
        """
        Store collaborators.

        Args:
            action_service: Service that performs the annotation actions.
            project_id: Callable returning the current project id, or ``None``.

        """
        #: Service that performs the annotation actions.
        self._actions = action_service
        #: Returns the current project id, or ``None``.
        self._project_id = project_id
        #: Edit-mode guard set by the main window; ``True`` blocks an action.
        self.blocked: Callable[[str], bool] = lambda _what: False

    def populate(
        self, menu: "QMenu", token: "Token | None", *, range_blocks: bool = False
    ) -> None:
        """
        Add the four token actions to ``menu``, enabled per the token state.

        Side Effects:
            Adds actions to ``menu`` and connects their ``triggered`` signals.

        Args:
            menu: Menu to add the actions to.
            token: Token the actions apply to, or ``None`` to disable them.

        Keyword Args:
            range_blocks: Whether a multi-token range selection blocks them.

        """
        can_remember = (
            token is not None
            and not range_blocks
            and token.annotation is not None
            and not token.annotation.is_safe_to_auto_fill()
        )
        can_force = (
            can_remember
            and token is not None
            and token.annotation is not None
            and bool(token.annotation.root_normalized)
            and bool(token.annotation.modern_english_meaning)
        )
        project_id = self._project_id()
        remember_global = menu.addAction(self.LABELS[0])
        remember_project = menu.addAction(self.LABELS[1])
        propagate = menu.addAction(self.LABELS[2])
        force = menu.addAction(self.LABELS[3])
        remember_global.setEnabled(can_remember)
        remember_project.setEnabled(can_remember and isinstance(project_id, int))
        propagate.setEnabled(can_remember)
        force.setEnabled(can_force)
        if token is None:
            return
        actions = self._actions
        if can_remember:
            self._bind(
                remember_global, lambda: actions.remember_token_annotation(token, None)
            )
            if isinstance(project_id, int):
                self._bind(
                    remember_project,
                    lambda: actions.remember_token_annotation(token, project_id),
                )
            self._bind(propagate, lambda: actions.propagate_token_annotation(token))
        if can_force:
            self._bind(force, lambda: actions.force_propagate_token_meaning(token))

    def _bind(self, action: "QAction", call: Callable[[], object]) -> None:
        """
        Run ``call`` when ``action`` is triggered, unless an edit blocks it.

        Args:
            action: Menu action to connect.
            call: The token action to perform.

        """
        action.triggered.connect(lambda: self._run(call))

    def _run(self, action: Callable[[], object]) -> None:
        """
        Run a token action unless an edit in progress blocks it.

        Args:
            action: The action to perform.

        """
        if not self.blocked("token action"):
            action()

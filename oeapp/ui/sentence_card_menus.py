"""Menu builders and labels for the sentence card header (ADR 0027 D2)."""

from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QPushButton, QWidgetAction

from oeapp.models.headings import HeadingRole, allowed_role
from oeapp.ui.sentence_actions import SentenceAction
from oeapp.ui.theming import set_style_property

if TYPE_CHECKING:
    from oeapp.models.sentence import Sentence
    from oeapp.ui.sentence_card_controller import (
        HierarchyPosition,
        SentenceCardController,
    )


def structure_pill_label(
    heading_role: str | None, position: "HierarchyPosition"
) -> str | None:
    """
    Return the structure pill text for a sentence.

    Precedence is heading role, then Chapter start, Section start and
    Paragraph start.

    Args:
        heading_role: The sentence's heading role value, or ``None``.
        position: The sentence's hierarchy position.

    Returns:
        The pill label, or ``None`` when the sentence has no structural role.

    """
    if heading_role is not None:
        return f"{heading_role.capitalize()} heading"
    if position.is_chapter_start:
        return "Chapter start"
    if position.is_section_start:
        return "Section start"
    if position.is_paragraph_start:
        return "Paragraph start"
    return None


class MarkAsMenuBuilder:
    """
    Populate the card header's "Mark as" menu.

    Args:
        sentence: The sentence the menu acts on.
        controller: The card controller providing hierarchy actions.
        run_action: Runs a controller action that returns whether it changed
            the hierarchy.
        clear_heading: Callback that clears the sentence's heading role.

    The injected ``run_action`` and ``clear_heading`` callbacks are
    responsible for ending the Typed Run: Mark as ends a run (CONTEXT.md).

    """

    def __init__(
        self,
        sentence: "Sentence",
        controller: "SentenceCardController",
        run_action: Callable[[Callable[[], bool]], None],
        clear_heading: Callable[[], None],
    ) -> None:
        """
        Initialize the builder.

        Args:
            sentence: The sentence the menu acts on.
            controller: The card controller providing hierarchy actions.
            run_action: Runs a controller action.
            clear_heading: Callback that clears the sentence's heading role.

        """
        #: The sentence the menu acts on.
        self.sentence = sentence
        #: The card controller providing hierarchy actions.
        self.controller = controller
        #: Runs a controller action.
        self.run_action = run_action
        #: Clears the sentence's heading role.
        self.clear_heading = clear_heading

    def populate(self, menu: QMenu) -> bool:
        """
        Clear and rebuild ``menu`` for the current sentence state.

        Args:
            menu: The menu to rebuild.

        Side Effects:
            Removes all actions from ``menu`` and adds the current ones.

        Returns:
            ``True`` when the menu has at least one action.

        """
        menu.clear()
        if not self.sentence.paragraph:
            return False
        offered = allowed_role(self.sentence)
        is_first = self.sentence.display_order == 1
        if is_first and offered is None and self.sentence.heading_role is None:
            return False
        if not is_first:
            position = self.controller.get_hierarchy_position(self.sentence)
            self._paragraph_items(menu, position)
        self._heading_items(menu, offered)
        return bool(menu.actions())

    def _add(self, menu: QMenu, text: str, method: str) -> None:
        """
        Add a menu item that runs a controller method by name.

        Args:
            menu: The menu to add to.
            text: The item text.
            method: Name of the controller method to run.

        """
        action = menu.addAction(text)
        action.triggered.connect(
            lambda *_: self.run_action(getattr(self.controller, method))
        )

    def _paragraph_items(self, menu: QMenu, position: "HierarchyPosition") -> None:
        """
        Add the split/merge items for a hierarchy position.

        Args:
            menu: The menu to add to.
            position: Hierarchy position of the sentence.

        """
        if not position.is_paragraph_start:
            self._add(menu, "Paragraph Start", "on_split_paragraph_clicked")
            return
        self._add(menu, "Not Paragraph Start", "on_merge_paragraph_clicked")
        if not position.is_section_start:
            self._add(menu, "Section Start", "on_split_section_clicked")
            return
        self._add(menu, "Not Section Start", "on_merge_section_clicked")
        if not position.is_chapter_start:
            self._add(menu, "Chapter Start", "on_split_chapter_clicked")
        else:
            self._add(menu, "Not Chapter Start", "on_merge_chapter_clicked")

    def _heading_items(self, menu: QMenu, offered: HeadingRole | None) -> None:
        """
        Add the heading items.

        Args:
            menu: The menu to add to.
            offered: The role this sentence's slot allows, or ``None``.

        """
        if offered is not None and self.sentence.heading_role != offered.value:
            role = offered.value
            action = menu.addAction(f"{role.capitalize()} heading")
            action.triggered.connect(
                lambda *_: self.run_action(
                    lambda: self.controller.on_set_heading_clicked(role)
                )
            )
        if self.sentence.heading_role is not None:
            action = menu.addAction("Not a heading")
            action.triggered.connect(lambda *_: self.clear_heading())


class MoreMenuBuilder:
    """
    Populate the card header's overflow (more) menu.

    Delete is a ``QWidgetAction`` hosting a flat ``QPushButton`` with
    ``variant="danger-text"`` (ADR 0027 D5), because QSS cannot color a single
    ``QAction``. Spike (offscreen): Down arrows reach it, Return triggers it
    once and closes the menu. Hover parity with neighbours is unverified.

    Args:
        emit: Called with the ``SentenceAction`` of each triggered item.

    """

    def __init__(self, emit: Callable[[SentenceAction], None]) -> None:
        """
        Initialize the builder.

        Args:
            emit: Called with the action of each triggered item.

        """
        #: Receives the action of each triggered item.
        self.emit = emit
        #: The built actions keyed by their ``SentenceAction``.
        self.actions: dict[SentenceAction, QAction] = {}
        #: Last enabled states given to :meth:`sync`, applied on populate.
        self._enabled: dict[SentenceAction, bool] = {}
        #: Last table-open state given to :meth:`sync`.
        self._table_open = False

    def populate(self, menu: QMenu) -> None:
        """
        Build the menu items.

        Args:
            menu: The menu to fill.

        Side Effects:
            Adds actions and a submenu to ``menu`` and fills ``actions``.

        """
        sub = menu.addMenu("Add Sentence")
        self._add(sub, "Before", SentenceAction.ADD_BEFORE)
        self._add(sub, "After", SentenceAction.ADD_AFTER)
        self._add(menu, "Merge with next", SentenceAction.MERGE_NEXT)
        toggle = self._add(menu, "Token table", SentenceAction.TOGGLE_TABLE)
        toggle.setCheckable(True)
        menu.addSeparator()
        self._add_delete(menu)
        self._apply()

    def _add(self, menu: QMenu, text: str, action: SentenceAction) -> QAction:
        """
        Add an item that emits ``action`` when triggered.

        Args:
            menu: The menu to add to.
            text: The item text.
            action: The action the item emits.

        Returns:
            The created ``QAction``.

        """
        item = menu.addAction(text)
        item.triggered.connect(lambda *_: self.emit(action))
        self.actions[action] = item
        return item

    def _add_delete(self, menu: QMenu) -> None:
        """
        Add the danger-colored Delete item.

        Args:
            menu: The menu to add to.

        Side Effects:
            Adds a ``QWidgetAction`` to ``menu`` and registers it.

        """
        item = QWidgetAction(menu)
        item.setText("Delete")
        button = QPushButton("Delete")
        button.setFlat(True)
        set_style_property(button, "variant", "danger-text")
        item.setDefaultWidget(button)
        button.clicked.connect(lambda *_: item.trigger())
        item.triggered.connect(lambda *_: self.emit(SentenceAction.DELETE))
        menu.addAction(item)
        self.actions[SentenceAction.DELETE] = item

    def sync(self, enabled: Mapping[SentenceAction, bool], *, table_open: bool) -> None:
        """
        Remember and apply enabled states and the Token table check mark.

        States given before the menu is populated are applied when it is.

        Args:
            enabled: Enabled state per action; absent actions are unchanged.

        Keyword Args:
            table_open: Whether the token table is currently shown.

        Side Effects:
            Updates the built actions.

        """
        self._enabled.update(enabled)
        self._table_open = table_open
        self._apply()

    def _apply(self) -> None:
        """Apply the remembered enabled states and check mark to built items."""
        for action, state in self._enabled.items():
            if action in self.actions:
                self._set_enabled(self.actions[action], state)
        toggle = self.actions.get(SentenceAction.TOGGLE_TABLE)
        if toggle is not None:
            toggle.setChecked(self._table_open)

    @staticmethod
    def _set_enabled(item: QAction, state: bool) -> None:
        """
        Enable or disable an item and its hosted widget.

        Args:
            item: The action to update.
            state: The enabled state.

        """
        item.setEnabled(state)
        if isinstance(item, QWidgetAction):
            widget = item.defaultWidget()
            if widget is not None:
                widget.setEnabled(state)

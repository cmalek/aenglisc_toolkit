"""Search UI state, navigation, and highlight coordination."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtWidgets import QApplication

from oeapp.db import get_runtime_session
from oeapp.models.project import Project
from oeapp.models.search_result import ProjectSearchMatches, SearchResult
from oeapp.ui.match_scroller import MatchScroller
from oeapp.ui.mixins import ThemeMixin
from oeapp.utils import normalize_old_english

if TYPE_CHECKING:
    from oeapp.state import AppContext
    from oeapp.ui.main_window import MainWindow
    from oeapp.ui.sentence_card import SentenceCard


def normalized_oe_query(pattern: str, scope: str) -> str | None:
    """
    Return the normalized OE search query for OE-aware scopes.

    Args:
        pattern: Raw search pattern.
        scope: Search scope.

    Returns:
        Normalized OE query, or None when the scope disables OE matching.

    """
    if scope not in {"OE Text", "Notes", "All"}:
        return None
    return normalize_old_english(pattern) or None


class SearchController(ThemeMixin):
    """
    Manage project search UI state and navigation.

    Args:
        main_window: Main window hosting search widgets and sentence cards.
        app_context: Shared application context for project state.

    """

    #: Delay between scroll retries while the scroll area has not laid out.
    SCROLL_RETRY_MS: Final[int] = 10
    #: Maximum scroll retries; bounds the wait for a short section (ADR 0022 D4).
    SCROLL_RETRIES: Final[int] = 20
    #: Typing pause before the first match is revealed (ADR 0022 D3).
    REVEAL_DELAY_MS: Final[int] = 200
    #: How long the wrap-around status message stays visible (ADR 0025 D4).
    WRAP_MESSAGE_MS: Final[int] = 2000

    def __init__(self, main_window: MainWindow, app_context: AppContext) -> None:
        """
        Initialize search controller state.

        Args:
            main_window: Main window hosting search widgets.
            app_context: Shared application context.

        """
        #: Main window hosting search widgets and sentence cards.
        self.main_window = main_window
        #: Shared application context for project state.
        self.app_context = app_context

        #: Ordered search results across the entire project.
        self.search_results: list[SearchResult] = []
        #: Total number of matched occurrences across all results.
        self.search_total_matches: int = 0
        #: Current match index in search_results.
        self.current_match_index: int = -1
        #: Pattern, scope and project id of the previous search, if any.
        self._last_search_key: tuple[str, str, int | None] | None = None
        #: Sentence-to-token map for OE normalized matches.
        self._search_token_map: dict[int, set[int]] = {}
        #: Starting location when search mode first becomes active.
        self._search_origin: tuple[int, int, int] | None = None
        #: Sentence at the top of the view when search mode started; leaving the
        #: search scrolls back to it (not to the focused or selected card, which
        #: need not be on screen).
        self._origin_view_sentence_id: int | None = None
        #: Section a reveal moved the view into, away from the origin's section.
        self._revealed_section_id: int | None = None
        #: Section id current when the pending reveal was scheduled.
        self._reveal_section_id: int | None = None
        #: Single-shot debounce timer for revealing the first match.
        self._reveal_timer = QTimer(main_window)
        self._reveal_timer.setSingleShot(True)
        self._reveal_timer.timeout.connect(self._on_reveal_timeout)
        #: Brings the Current Match into view once layout settles (ADR 0025 D2).
        self.match_scroller = MatchScroller(main_window)

    @property
    def sentence_cards(self) -> list[SentenceCard]:
        """
        Get the current sentence cards from the main window.

        Returns:
            Sentence cards currently loaded in the workspace.

        """
        return self.main_window.sentence_cards

    def perform_search(
        self,
        pattern: str,
        scope: str,
        *,
        keep_current: bool = False,
        project_id: int | None = None,
    ) -> None:
        """
        Perform project-wide search and update visible highlights.

        Args:
            pattern: Search pattern.
            scope: Search scope ("OE Text", "ModE text", "Notes", "All").

        Keyword Args:
            keep_current: Keep the Current Match across a reload; honoured only
                when the pattern, scope and project are unchanged.
            project_id: Project the search belongs to; defaults to the
                current project (pass it while a project is still loading).

        """
        self.cancel_reveal()
        self.match_scroller.cancel()
        if not pattern.strip():
            self._last_search_key = None
            self._restore_origin_view()
            self._revealed_section_id = None
            self._reset_search_matches()
            self._search_origin = None
            self._apply_visible_highlights("", scope, None, {})
            self._update_search_ui()
            return

        if project_id is None:
            project_id = self.app_context.current_project_id
        key = (pattern, scope, project_id)
        same_search = keep_current and key == self._last_search_key
        self._last_search_key = key
        previous = self.current_result() if same_search else None
        previous_ordinal = (
            self.current_note_ordinal(previous)
            if previous is not None and previous.match_kind == "note_text"
            else 0
        )
        previous_index = self.current_match_index
        self._capture_search_origin()
        matches = self._project_search_matches(pattern, scope)
        self.search_results = matches.results
        self.search_total_matches = matches.total_match_count
        self._search_token_map = matches.token_map
        self.current_match_index = self._kept_index(
            same_search, previous, previous_ordinal, previous_index
        )
        normalized_oe = self._normalized_oe_query(pattern, scope)
        self._apply_visible_highlights(pattern, scope, normalized_oe, matches.token_map)
        self._update_search_ui()

    def _kept_index(
        self,
        same_search: bool,
        previous: SearchResult | None,
        previous_ordinal: int,
        previous_index: int,
    ) -> int:
        """
        Choose the Current Match index after a search.

        Args:
            same_search: Whether the Current Match should be carried over.
            previous: The Current Match before the search, if any.
            previous_ordinal: Note ordinal of ``previous``.
            previous_index: Current Match index before the search.

        Returns:
            Index of the same-identity result, else the old index clamped to
            the last result, else 0; -1 when there are no results.

        """
        results = self.search_results
        if not results:
            return -1
        if not same_search or previous_index < 0:
            return 0
        if previous is not None:
            wanted = self._identity(previous, previous_ordinal)
            for index, result in enumerate(results):
                ordinal = (
                    self.current_note_ordinal(result)
                    if result.match_kind == "note_text"
                    else 0
                )
                if self._identity(result, ordinal) == wanted:
                    return index
        return min(previous_index, len(results) - 1)

    @staticmethod
    def _identity(
        result: SearchResult, ordinal: int
    ) -> tuple[int, str, int | None, int]:
        """
        Build the stable identity of a result across reloads.

        Args:
            result: The search result.
            ordinal: Note ordinal of ``result`` (0 for non-note results).

        Returns:
            ``(sentence_id, match_kind, token_id, ordinal)``.

        """
        return (result.sentence_id, result.match_kind, result.token_id, ordinal)

    def next_match(self) -> None:
        """Navigate to the next matching search result."""
        if not self.search_results:
            return

        wrapped = (
            len(self.search_results) > 1
            and self.current_match_index == len(self.search_results) - 1
        )
        self.current_match_index = (self.current_match_index + 1) % len(
            self.search_results
        )
        self._announce_wrap(wrapped, "Wrapped to first match")

    def prev_match(self) -> None:
        """Navigate to the previous matching search result."""
        if not self.search_results:
            return

        wrapped = len(self.search_results) > 1 and self.current_match_index == 0
        self.current_match_index = (self.current_match_index - 1) % len(
            self.search_results
        )
        self._announce_wrap(wrapped, "Wrapped to last match")

    def _announce_wrap(self, wrapped: bool, message: str) -> None:
        """
        Focus the current match and announce a wrap once its card is shown.

        Args:
            wrapped: Whether the navigation wrapped around the result list.
            message: Status-bar text to show when the wrap is announced.

        Side Effects:
            Focuses the current result and may show a status-bar message.

        """
        shown = self.focus_current_match()
        if wrapped and shown:
            self.main_window.statusBar().showMessage(message, self.WRAP_MESSAGE_MS)

    def focus_first_match(self) -> None:
        """Focus the first match in search results."""
        if self.search_results:
            self.current_match_index = 0
            self.focus_current_match()

    def clear_search(self, restore_origin_focus: bool = False) -> None:
        """
        Clear search state, highlights, and optionally restore origin focus.

        Keyword Args:
            restore_origin_focus: Whether to restore focus to search origin ModE field.

        """
        self.cancel_reveal()
        self.match_scroller.cancel()
        self._revealed_section_id = None
        scope = self.main_window.search_scope_combo.currentText()
        self.main_window.search_input.blockSignals(True)  # noqa: FBT003
        self.main_window.search_input.clear()
        self.main_window.search_input.blockSignals(False)  # noqa: FBT003
        self._reset_search_matches()
        self._apply_visible_highlights("", scope, None, {})
        self._update_search_ui()
        self.main_window.search_input.setStyleSheet("")
        if restore_origin_focus:
            self._restore_origin_focus()
        else:
            self._search_origin = None

    def schedule_reveal(self) -> None:
        """
        Reveal the current match after a typing pause, without taking focus.

        Side Effects:
            Records the current section id and (re)starts the reveal timer.
        """
        self._reveal_section_id = self.app_context.current_section_id
        self._reveal_timer.start(self.REVEAL_DELAY_MS)

    def cancel_reveal(self) -> None:
        """Stop a pending reveal."""
        self._reveal_timer.stop()

    def reveal_current_match(self) -> None:
        """
        Show the current match, if any, without moving focus.

        Side Effects:
            Remembers the section shown when it differs from the search origin's.
        """
        if not 0 <= self.current_match_index < len(self.search_results):
            return
        if self._show_result(self.search_results[self.current_match_index]) is None:
            return
        origin = self._search_origin
        section_id = self.app_context.current_section_id
        away = origin is not None and section_id != origin[1]
        self._revealed_section_id = section_id if away else None

    def current_result(self) -> SearchResult | None:
        """
        Get the Current Match.

        Returns:
            The result at ``current_match_index``, or ``None`` when out of range.

        """
        if 0 <= self.current_match_index < len(self.search_results):
            return self.search_results[self.current_match_index]
        return None

    def current_note_ordinal(self, result: SearchResult) -> int:
        """
        Count the note results before ``result`` in the same sentence.

        Args:
            result: A ``note_text`` result.

        Returns:
            Zero-based position of ``result`` among its sentence's note results.

        """
        count = 0
        for other in self.search_results:
            if other is result:
                break
            if (
                other.sentence_id == result.sentence_id
                and other.match_kind == "note_text"
            ):
                count += 1
        return count

    def _restore_origin_view(self) -> None:
        """
        Return the view to the search origin after a reveal moved it away.

        Does nothing if the user has since chosen another section, and never
        moves focus (ADR 0022 D6).
        """
        origin = self._search_origin
        if origin is None or self._revealed_section_id != (
            self.app_context.current_section_id
        ):
            return
        self._revealed_section_id = None
        if self.main_window.project_ui.navigate_to_sentence(*origin) is not None:
            self.match_scroller.reveal_sentence(self._origin_view_target(origin[2]))

    def _on_reveal_timeout(self) -> None:
        """Reveal the current match unless the world changed since scheduling."""
        window = self.main_window
        if (
            getattr(window, "project_ui", None) is None
            or self.app_context.current_section_id != self._reveal_section_id
            or QApplication.activeModalWidget() is not None
            or not window.isActiveWindow()
            or not window.search_input.isEnabled()
        ):
            return
        self.reveal_current_match()

    def _project_search_matches(self, pattern: str, scope: str) -> ProjectSearchMatches:
        """
        Load current project matches via fat-ORM search helpers.

        Args:
            pattern: Raw search pattern.
            scope: Search scope.

        Returns:
            Ordered project matches and highlight metadata.

        """
        session = get_runtime_session()
        project_id = self.app_context.current_project_id
        if project_id is None:
            return ProjectSearchMatches()
        project = Project.get(project_id, session=session)
        if project is None:
            return ProjectSearchMatches()
        return project.search_matches(pattern, scope)

    def _update_search_ui(self) -> None:
        """Update the counter and input style from the current search results."""
        total = len(self.search_results)
        current = self.current_match_index + 1 if self.current_match_index >= 0 else 0
        self.main_window.search_counter_label.setText(f"{current} / {total}")

        if self.main_window.search_input.text():
            if total == 0:
                self.main_window.search_input.setStyleSheet(
                    f"background-color: {self.reddish.name()};"
                )
            else:
                self.main_window.search_input.setStyleSheet("")
        else:
            self.main_window.search_input.setStyleSheet("")

    def focus_current_match(self) -> bool:
        """
        Focus the current search result and update the search counter.

        Returns:
            True if the result's card was shown, False otherwise.

        """
        self.cancel_reveal()
        self._revealed_section_id = None  # the user's own move; never undone
        if not 0 <= self.current_match_index < len(self.search_results):
            return False
        result = self.search_results[self.current_match_index]
        shown = self._focus_result(result)
        self._update_search_ui()
        return shown

    def _reset_search_matches(self) -> None:
        """Reset in-memory search results and counters."""
        self.search_results = []
        self.search_total_matches = 0
        self.current_match_index = -1
        self._search_token_map = {}

    def _capture_search_origin(self) -> None:
        """Capture the sentence location where search mode started."""
        if self._search_origin is not None:
            return
        card = self._focused_or_selected_card()
        if card is None:
            return
        sentence = card.sentence
        if not sentence.paragraph:
            return
        section = sentence.paragraph.section
        chapter = section.chapter
        self._search_origin = (chapter.id, section.id, sentence.id)
        self._origin_view_sentence_id = self._top_visible_sentence_id()

    def _top_visible_sentence_id(self) -> int | None:
        """
        Find the sentence whose card is first fully on screen in the main column.

        A card cut off at the top edge is skipped, so restoring it later does
        not push the sentences the user was reading off the bottom. When no
        card fits (all taller than the view) the first partly visible one is used.

        Returns:
            Id of the first fully visible card, else the first partly visible
            one, or ``None``.

        """
        content = self.main_window.main_column.widget()
        if content is None:
            return None
        top = self.main_window.main_column.verticalScrollBar().value()
        partly: int | None = None
        for card in self.sentence_cards:
            card_top = card.mapTo(content, QPoint(0, 0)).y()
            if card_top >= top:
                return card.sentence.id
            if partly is None and card_top + card.height() > top:
                partly = card.sentence.id
        return partly

    def _origin_view_target(self, default: int) -> int:
        """
        Choose the sentence to scroll back to when a search ends.

        Args:
            default: Sentence to use when no view anchor was captured.

        Returns:
            The sentence that was at the top of the view, else ``default``.

        """
        return self._origin_view_sentence_id or default

    def _focused_or_selected_card(self) -> SentenceCard | None:
        """
        Find the best sentence card candidate for focus restoration.

        Returns:
            Focused, selected, or first visible sentence card, if any.

        """
        for card in self.sentence_cards:
            if card.has_focus:
                return card
        project_ui = getattr(self.main_window, "project_ui", None)
        selected = (
            project_ui.get_selected_sentence_card() if project_ui is not None else None
        )
        if selected is not None:
            return selected
        return self.sentence_cards[0] if self.sentence_cards else None

    def _normalized_oe_query(self, pattern: str, scope: str) -> str | None:
        """
        Return normalized OE search query for OE-aware scopes.

        Args:
            pattern: Raw search pattern.
            scope: Search scope.

        Returns:
            Normalized OE query, or None when scope disables OE matching.

        """
        return normalized_oe_query(pattern, scope)

    def _apply_visible_highlights(
        self,
        pattern: str,
        scope: str,
        normalized_oe: str | None,
        token_map: dict[int, set[int]],
    ) -> None:
        """
        Apply search highlights on currently loaded sentence cards.

        Args:
            pattern: Raw search pattern.
            scope: Search scope.
            normalized_oe: Normalized OE query, if enabled.
            token_map: Sentence id to matched token ids.

        """
        current = self.current_result()
        ordinal = (
            self.current_note_ordinal(current)
            if current is not None and current.match_kind == "note_text"
            else None
        )
        for card in self.sentence_cards:
            token_ids = token_map.get(card.sentence.id, set())
            card.highlight_search(
                pattern, scope, normalized_oe, token_ids, current, ordinal
            )

    def _scroll_to_sentence_later(
        self, sentence_id: int, attempts_left: int = SCROLL_RETRIES
    ) -> None:
        """
        Scroll a sentence card into view once layout has settled.

        A freshly loaded section has a zero scrollbar maximum until Qt lays it
        out, so this retries every ``SCROLL_RETRY_MS`` while that holds. The
        card is looked up when the timer fires because the card shown now may
        be deleted by a section reload first (ADR 0022 D4).

        Args:
            sentence_id: Sentence whose card should become visible.
            attempts_left: Remaining retries while the scrollbar maximum is 0.

        """

        def scroll() -> None:
            card = self.main_window.project_ui.find_sentence_card(sentence_id)
            if card is None:
                return
            bar = self.main_window.main_column.verticalScrollBar()
            if bar.maximum() == 0 and attempts_left > 0:
                QTimer.singleShot(
                    self.SCROLL_RETRY_MS,
                    self.main_window,
                    lambda: self._scroll_to_sentence_later(
                        sentence_id, attempts_left - 1
                    ),
                )
                return
            self.main_window.ensure_visible(card)

        QTimer.singleShot(0, self.main_window, scroll)

    def _show_result(self, result: SearchResult) -> SentenceCard | None:
        """
        Navigate to a search result and scroll it into view without focusing it.

        The scroll goes through ``match_scroller``, which waits for the layout
        to settle and verifies the match ends inside the viewport (ADR 0025 D2).
        Any pending reveal is cancelled first, even when navigation fails.

        Args:
            result: Search result to show.

        Returns:
            The result's sentence card, or None if it cannot be found.

        """
        self.match_scroller.cancel()  # a failed navigation must not leave it running
        card = self.main_window.project_ui.navigate_to_sentence(
            result.chapter_id, result.section_id, result.sentence_id
        )
        if card is None:
            return None
        query = self.main_window.search_input.text()
        scope = self.main_window.search_scope_combo.currentText()
        normalized_oe = self._normalized_oe_query(query, scope)
        self._apply_visible_highlights(
            query, scope, normalized_oe, self._search_token_map
        )
        ordinal = (
            self.current_note_ordinal(result) if result.match_kind == "note_text" else 0
        )
        self.match_scroller.reveal(result, query, ordinal)
        return card

    def _focus_result(self, result: SearchResult) -> bool:
        """
        Navigate to, scroll to, and focus a specific search result.

        Args:
            result: Search result to focus.

        Returns:
            True if the result's card was shown, False if it was not found.

        """
        card = self._show_result(result)
        if card is None:
            return False
        if result.match_kind in {"oe_surface", "oe_root"}:
            card.focus_token_by_id(result.token_id)
        elif result.match_kind == "mode_text":
            card.focus_translation()
        else:
            card.setFocus(Qt.FocusReason.OtherFocusReason)
        return True

    def _restore_origin_focus(self) -> None:
        """Restore focus to the ModE field where search mode began."""
        if self._search_origin is not None:
            chapter_id, section_id, sentence_id = self._search_origin
            card = self.main_window.project_ui.navigate_to_sentence(
                chapter_id, section_id, sentence_id
            )
            if card is not None:
                card.focus_translation()
                self.match_scroller.reveal_sentence(
                    self._origin_view_target(sentence_id)
                )
                self._search_origin = None
                return
        if self.sentence_cards:
            first = self.sentence_cards[0]
            first.focus_translation()
            self.match_scroller.reveal_sentence(first.sentence.id)
        self._search_origin = None

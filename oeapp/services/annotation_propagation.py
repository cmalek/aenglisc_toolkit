"""Project-wide token annotation propagation workflows."""

from __future__ import annotations

from dataclasses import dataclass, field
from html import escape

from sqlalchemy import select

from oeapp.commands import ApplyAnnotationPropagationCommand
from oeapp.db import get_runtime_session
from oeapp.models import Annotation
from oeapp.ui.token_details_sidebar import BaseTokenDetailsSidebar
from oeapp.utils import partially_normalize_old_english


@dataclass
class AnnotationPropagationPlan:
    """Prepared propagation result for one user action."""

    #: Undoable command for propagation.
    command: ApplyAnnotationPropagationCommand
    #: Number of tokens that will be updated.
    updated_count: int
    #: Token IDs affected by propagation.
    affected_token_ids: list[int] = field(default_factory=list)
    #: User-facing rich-text dialog message.
    dialog_message: str = "No matching words found"
    #: Rich-text source token summary used in the dialog.
    rich_text_summary: str = ""


class AnnotationPropagationService:
    """Build undoable annotation propagation plans."""

    def plan_surface_propagation(
        self, project_id: int, source_token
    ) -> AnnotationPropagationPlan:
        """
        Build plan for partially normalized surface propagation.

        Args:
            project_id: Project to search.
            source_token: Token whose annotation should be propagated.

        Returns:
            Prepared propagation plan.

        """
        session = get_runtime_session()
        source_annotation = source_token.annotation or Annotation.get_by_token(
            source_token.id, session=session
        )
        source_key = partially_normalize_old_english(source_token.surface)
        summary = self._build_summary_html(
            source_token, source_key or source_token.surface
        )
        if source_token.id is None or not source_key or source_annotation is None:
            return self._empty_plan(summary)

        source_payload = {
            key: value
            for key, value in source_annotation.to_json().items()
            if key != "sense"
        }
        targets = self._surface_targets(project_id, source_key)
        return self._build_plan(
            source_token=source_token,
            targets=targets,
            summary=summary,
            build_after=lambda target_annotation: (
                source_payload if target_annotation.is_safe_to_auto_fill() else None
            ),
        )

    def plan_meaning_propagation(
        self, project_id: int, source_token
    ) -> AnnotationPropagationPlan:
        """
        Build plan for partially normalized root meaning propagation.

        Args:
            project_id: Project to search.
            source_token: Token whose meaning should be propagated.

        Returns:
            Prepared propagation plan.

        """
        session = get_runtime_session()
        source_annotation = source_token.annotation or Annotation.get_by_token(
            source_token.id, session=session
        )
        if source_token.id is None or source_annotation is None:
            return self._empty_plan(
                self._build_summary_html(source_token, source_token.surface or "")
            )
        root_key = partially_normalize_old_english(source_annotation.root)
        summary = self._build_summary_html(
            source_token, root_key or source_token.surface or ""
        )
        if not root_key or not source_annotation.modern_english_meaning:
            return self._empty_plan(summary)

        targets = self._meaning_targets(project_id, root_key)
        return self._build_plan(
            source_token=source_token,
            targets=targets,
            summary=summary,
            build_after=lambda target_annotation: (
                {
                    **target_annotation.to_json(),
                    "modern_english_meaning": source_annotation.modern_english_meaning,
                }
            ),
        )

    def _build_plan(
        self,
        source_token,
        targets: list,
        summary: str,
        build_after,
    ) -> AnnotationPropagationPlan:
        """
        Build one propagation plan from resolved targets and payload mapper.

        Args:
            source_token: Token that initiated propagation.
            targets: Candidate target tokens.
            summary: Rich-text source summary for dialogs.
            build_after: Callable returning post-update payload or ``None``.

        Returns:
            Prepared propagation plan.

        """
        session = get_runtime_session()
        before: dict[int, dict] = {}
        after: dict[int, dict] = {}
        affected_token_ids: list[int] = []

        for target in targets:
            if target.id is None or target.id == source_token.id:
                continue
            target_annotation = target.annotation or Annotation.get_by_token(
                target.id, session=session
            )
            if target_annotation is None:
                target_annotation = Annotation(token_id=target.id)
            payload = build_after(target_annotation)
            if payload is None:
                continue
            before[target.id] = target_annotation.to_json()
            after[target.id] = payload
            affected_token_ids.append(target.id)

        if not affected_token_ids:
            return self._empty_plan(summary)

        updated_count = len(affected_token_ids)
        return AnnotationPropagationPlan(
            command=ApplyAnnotationPropagationCommand(
                token_ids=affected_token_ids,
                before=before,
                after=after,
            ),
            updated_count=updated_count,
            affected_token_ids=affected_token_ids,
            dialog_message=f"{updated_count} words updated to match {summary}",
            rich_text_summary=summary,
        )

    def _surface_targets(self, project_id: int, partial_spelling: str) -> list:
        """
        Return project tokens matching one partially normalized spelling.

        Args:
            project_id: Project to search.
            partial_spelling: Partially normalized surface to match.

        Returns:
            Matching tokens in display order.

        """
        return [
            token
            for token in self._project_tokens(project_id)
            if partially_normalize_old_english(token.surface) == partial_spelling
        ]

    def _meaning_targets(self, project_id: int, partial_root: str) -> list:
        """
        Return project tokens whose root has one partially normalized spelling.

        Args:
            project_id: Project to search.
            partial_root: Partially normalized root to match.

        Returns:
            Matching tokens in display order.

        """
        from oeapp.models.sentence import Sentence  # noqa: PLC0415
        from oeapp.models.token import Token  # noqa: PLC0415

        session = Annotation._get_session()
        stmt = (
            select(Token)
            .join(Sentence)
            .join(Annotation, Annotation.token_id == Token.id)
            .where(Sentence.project_id == project_id)
            .order_by(Sentence.display_order, Token.order_index)
        )
        return [
            token
            for token in session.scalars(stmt).all()
            if token.annotation is not None
            and partially_normalize_old_english(token.annotation.root) == partial_root
        ]

    def _project_tokens(self, project_id: int) -> list:
        """
        Return project tokens in display order.

        Args:
            project_id: Project to search.

        Returns:
            Tokens in display order.

        """
        from oeapp.models.sentence import Sentence  # noqa: PLC0415
        from oeapp.models.token import Token  # noqa: PLC0415

        session = Annotation._get_session()
        stmt = (
            select(Token)
            .join(Sentence)
            .where(Sentence.project_id == project_id)
            .order_by(Sentence.display_order, Token.order_index)
        )
        return list(session.scalars(stmt).all())

    def _empty_plan(self, summary: str) -> AnnotationPropagationPlan:
        """
        Return zero-update plan with standard dialog text.

        Args:
            summary: Rich-text source summary for dialogs.

        Returns:
            Empty propagation plan.

        """
        return AnnotationPropagationPlan(
            command=ApplyAnnotationPropagationCommand(),
            updated_count=0,
            affected_token_ids=[],
            dialog_message="No matching words found",
            rich_text_summary=summary,
        )

    def _build_summary_html(self, source_token, spelling: str) -> str:
        """
        Build rich-text token summary for a propagation dialog.

        Grammatical marks follow the sidebar. The word is the partially
        normalized spelling that was matched, so length marks stay visible.

        Args:
            source_token: Token to summarize.
            spelling: Spelling to show for the matched word.

        Returns:
            HTML summary string for dialogs.

        """
        session = get_runtime_session()
        annotation = source_token.annotation or (
            Annotation.get_by_token(source_token.id, session=session)
            if source_token.id
            else None
        )
        pos_str = ""
        gender_str = ""
        context_str = ""
        if annotation is not None:
            pos_str = annotation.format_pos(annotation)
            gender_str = annotation.format_gender(annotation)
            context_str = annotation.format_context(annotation)

        summary = ""
        if pos_str:
            summary += (
                f"<sup style='{BaseTokenDetailsSidebar.script_style()}'>"
                f"{escape(pos_str)}</sup>"
            )
        if gender_str:
            summary += (
                f"<sub style='{BaseTokenDetailsSidebar.script_style()}'>"
                f"{escape(gender_str)}</sub>"
            )
        summary += escape(spelling)
        if context_str:
            summary += (
                f"<sub style='{BaseTokenDetailsSidebar.script_style()}'>"
                f"{escape(context_str)}</sub>"
            )
        return summary

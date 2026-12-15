"""Tests for the qtscreenshotter scene context and runner (ADR 0036, D1/D3)."""
# ruff: noqa: S101, ARG001, ARG005, PLR0913, PLR0917

from __future__ import annotations

import time
from types import SimpleNamespace

import pytest
from oeapp.state import AppContext
from oeapp.ui.main_window import MainWindow
from PySide6.QtCore import QEventLoop, QPoint, QRect, QSize, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QWidget,
)
from qtscreenshotter.shotlist import Locator, Shot
from qtscreenshotter.worker.context import SceneContext, SceneTimeout
from qtscreenshotter.worker.grab import ScreenGrabber
from qtscreenshotter.worker.locator import LocatorResolver, ResolvedLocation
from qtscreenshotter.worker.pump import ModalGuard, PopupCloser
from qtscreenshotter.worker.runner import SceneRunner, ShotError, WindowSizeError

from tests.conftest import create_test_project, create_test_sentence
from tests.test_qtscreenshotter_grab import FakeScreen, gradient_image, noisy_image


@pytest.fixture
def isolated_env(tmp_path, monkeypatch):
    """Point every data env var at ``tmp_path``; never the real data."""
    monkeypatch.setenv("AENGLISC_TOOLKIT_DATA_PATH", str(tmp_path / "data"))
    monkeypatch.setenv("AENGLISC_TOOLKIT_DB_PATH", str(tmp_path / "capture.db"))
    monkeypatch.setenv("AENGLISC_TOOLKIT_CACHE_PATH", str(tmp_path / "cache"))
    return tmp_path


@pytest.fixture
def grabber():
    """A grabber on a fake 2x screen returning a noisy image."""
    return ScreenGrabber(
        FakeScreen(available=QRect(-5000, -5000, 20000, 20000)), source=gradient_image
    )


@pytest.fixture
def widgets(qapp):
    """Collect widgets to close and delete after the test."""
    made: list[QWidget] = []
    yield made
    for widget in made:
        widget.close()
        widget.deleteLater()
    qapp.processEvents()


def make_context(window, grabber, shot=None, location=None):
    """Build a SceneContext with defaults suitable for tests."""
    shot = shot or Shot(id="s", file="s.png", scene="test")
    return SceneContext(window, location, shot, dict(shot.text), grabber)


class FakeMainWindow(QMainWindow):
    """A main window that records project loading without a database."""

    def __init__(self) -> None:
        super().__init__()
        self.loaded: list[object] = []

    def load_project(self, project) -> None:
        self.loaded.append(project)


def project_only(name="P"):
    """Return a location with a project and no sentence."""
    return ResolvedLocation(name, None, None, None, None)  # type: ignore[arg-type]


def test_capture_while_open_grabs_popup_then_closes_it(qapp, grabber, widgets):
    """rect_fn runs while the menu is visible; the menu is closed afterwards."""
    window = QWidget()
    widgets.append(window)
    menu = QMenu(window)
    menu.addAction("One")
    menu.addAction("Two")
    seen: list[bool] = []

    def rect_fn() -> QRect:
        seen.append(menu.isVisible())
        return QRect(0, 0, 20, 10)

    ctx = make_context(window, grabber)
    image = ctx.capture_while_open(
        lambda: menu.exec(QPoint(20, 20)), rect_fn, timeout_ms=3000
    )
    assert seen == [True]
    assert not menu.isVisible()
    assert (image.width(), image.height()) == (40, 20)
    assert ctx.captured is image
    assert QApplication.activePopupWidget() is None


def test_capture_while_open_times_out_when_nothing_opens(qapp, grabber, widgets):
    """With no popup, SceneTimeout is raised only after opener() returns."""
    window = QWidget()
    widgets.append(window)
    events: list[str] = []

    def opener() -> None:
        loop = QEventLoop()
        QTimer.singleShot(400, loop.quit)
        loop.exec()
        events.append("opener returned")

    ctx = make_context(window, grabber)
    with pytest.raises(SceneTimeout):
        ctx.capture_while_open(opener, lambda: QRect(0, 0, 5, 5), timeout_ms=150)
    assert events == ["opener returned"]
    assert QApplication.activePopupWidget() is None
    assert ctx.captured is None


def test_capture_while_open_records_rect_fn_error(qapp, grabber, widgets):
    """An exception in rect_fn closes the menu and is raised after exec returns."""
    window = QWidget()
    widgets.append(window)
    menu = QMenu(window)
    menu.addAction("One")

    def rect_fn() -> QRect:
        msg = "boom"
        raise ValueError(msg)

    ctx = make_context(window, grabber)
    with pytest.raises(ValueError, match="boom"):
        ctx.capture_while_open(lambda: menu.exec(QPoint(5, 5)), rect_fn)
    assert not menu.isVisible()


def test_region_and_with_popup_use_global_coordinates(qapp, grabber, widgets):
    """Region maps to global coordinates; with_popup unions the popup geometry."""
    window = QWidget()
    widgets.append(window)
    window.setGeometry(100, 120, 300, 200)
    child = QWidget(window)
    child.setGeometry(10, 20, 50, 40)
    window.show()
    qapp.processEvents()
    ctx = make_context(window, grabber)
    origin = child.mapToGlobal(QPoint(0, 0))
    assert ctx.region(child) == QRect(origin, QSize(50, 40))
    assert ctx.region(child, margin=4) == QRect(origin, QSize(50, 40)).adjusted(
        -4, -4, 4, 4
    )
    popup = QWidget()
    widgets.append(popup)
    popup.setGeometry(500, 500, 30, 30)
    assert ctx.with_popup(child, popup) == ctx.region(child).united(
        QRect(500, 500, 30, 30)
    )
    inner = QWidget(window)
    inner.setGeometry(200, 150, 20, 10)
    inner_origin = inner.mapToGlobal(QPoint(0, 0))
    assert ctx.with_popup(child, inner) == ctx.region(child).united(
        QRect(inner_origin, QSize(20, 10))
    )


def test_capture_visible_for_non_modal_window(qapp, grabber, widgets):
    """The window is shown, grabbed while visible, then closed."""
    window = QWidget()
    widgets.append(window)
    shown = QWidget()
    shown.resize(200, 100)
    widgets.append(shown)
    seen: list[bool] = []

    def show() -> QWidget:
        shown.show()
        return shown

    def rect_fn() -> QRect:
        seen.append(shown.isVisible())
        return QRect(0, 0, 25, 15)

    ctx = make_context(window, grabber)
    image = ctx.capture_visible(show, rect_fn)
    assert seen == [True]
    assert not shown.isVisible()
    assert (image.width(), image.height()) == (50, 30)
    assert ctx.captured is image


def fitting_size(window: QWidget) -> tuple[int, int]:
    """Return a size the window accepts: its minimum, at least 560pt tall."""
    hint = window.minimumSizeHint().expandedTo(window.minimumSize())
    available = window.screen().availableGeometry()
    assert hint.width() <= available.width()
    return hint.width(), min(max(hint.height(), 560), available.height())


def test_prepare_window_sizes_and_positions(
    qapp, isolated_env, db_session, mock_services, grabber, widgets
):
    """The window takes the Shot's size and sits at the available top-left."""
    window = MainWindow(app_context=AppContext(session=db_session))
    widgets.append(window)
    window.show()
    size = fitting_size(window)
    shot = Shot(id="s", file="s.png", scene="test", window_size=size)
    runner = SceneRunner(make_context(window, grabber, shot=shot))
    runner.prepare_window()
    available = window.screen().availableGeometry()
    assert window.size() == QSize(*size)
    assert window.frameGeometry().topLeft() == available.topLeft()


def test_prepare_window_uses_list_default_without_shot_size(qapp, grabber, widgets):
    """A Shot without window_size gets the Shot List default, not its capture size."""
    window = FakeMainWindow()
    widgets.append(window)
    shot = Shot(id="s", file="s.png", scene="test", width=300, height=200)
    runner = SceneRunner(
        make_context(window, grabber, shot=shot), default_window=(640, 480)
    )
    runner.prepare_window()
    assert window.size() == QSize(640, 480)


def test_prepare_window_rejects_size_below_minimum(qapp, grabber, widgets):
    """A window_size under the window's minimum fails instead of drifting."""
    window = FakeMainWindow()
    window.setMinimumSize(500, 400)
    widgets.append(window)
    shot = Shot(id="s", file="s.png", scene="test", window_size=(300, 200))
    runner = SceneRunner(make_context(window, grabber, shot=shot))
    with pytest.raises(WindowSizeError, match="300x200pt"):
        runner.prepare_window()


def test_runner_returns_image_captured_by_scene(qapp, grabber, widgets):
    """A scene that captures itself and returns None yields that image."""
    window = FakeMainWindow()
    widgets.append(window)
    shown = QWidget()
    widgets.append(shown)

    def show() -> QWidget:
        shown.show()
        return shown

    def scene(ctx: SceneContext) -> QRect | None:
        ctx.capture_visible(show, lambda: QRect(0, 0, 10, 10))
        return None

    shot = Shot(id="s", file="s.png", scene="self", window_size=(400, 300))
    ctx = make_context(window, grabber, shot=shot, location=project_only())
    image = SceneRunner(ctx, scenes={"self": scene}.__getitem__).run()
    assert image is ctx.captured


def test_scene_watchdog_fails_only_that_shot(qapp, grabber, widgets):
    """A scene stuck in a menu's exec() fails; the next Shot still captures."""
    window = FakeMainWindow()
    widgets.append(window)
    menu = QMenu(window)
    menu.addAction("Stuck")

    def stuck(ctx: SceneContext) -> QRect | None:
        menu.exec(QPoint(10, 10))
        return None

    def good(ctx: SceneContext) -> QRect | None:
        return QRect(0, 0, 30, 20)

    scenes = {"stuck": stuck, "good": good}
    first = Shot(id="first", file="a.png", scene="stuck", window_size=(400, 300))
    second = Shot(id="second", file="b.png", scene="good", window_size=(400, 300))
    bad_ctx = make_context(window, grabber, shot=first, location=project_only())
    with pytest.raises(ShotError, match="first") as exc:
        SceneRunner(bad_ctx, scene_timeout_s=0.3, scenes=scenes.__getitem__).run()
    assert isinstance(exc.value.__cause__, SceneTimeout)
    assert not menu.isVisible()
    good_ctx = make_context(window, grabber, shot=second, location=project_only())
    image = SceneRunner(good_ctx, scenes=scenes.__getitem__).run()
    assert (image.width(), image.height()) == (60, 40)


def test_runner_reports_grab_error_as_shot_failure(qapp, widgets):
    """A GrabError becomes that Shot's failure rather than escaping raw."""
    window = FakeMainWindow()
    widgets.append(window)
    grabber = ScreenGrabber(FakeScreen(dpr=1.0), source=noisy_image)
    shot = Shot(id="onex", file="a.png", scene="good", window_size=(400, 300))
    ctx = make_context(window, grabber, shot=shot, location=project_only())
    runner = SceneRunner(ctx, scenes={"good": lambda c: QRect(0, 0, 5, 5)}.__getitem__)
    with pytest.raises(ShotError, match="2x screen"):
        runner.run()


@pytest.fixture
def beowulf(db_session):
    """A project with three sentences in chapter 1, section 1."""
    project = create_test_project(db_session, name="Beowulf")
    paragraph = project.chapters[0].sections[0].paragraphs[0]
    for order, text in enumerate(["Hwaet we Gardena", "in geardagum", "þeod"], 1):
        create_test_sentence(db_session, project.id, text, order, paragraph.id)
    db_session.commit()
    return project


def test_runner_loads_project_and_navigates_to_sentence(
    qapp,
    isolated_env,
    db_session,
    mock_services,
    beowulf,
    grabber,
    widgets,
    monkeypatch,
):
    """The runner loads the located project and navigates to its sentence."""
    window = MainWindow(app_context=AppContext(session=db_session))
    widgets.append(window)
    window.app_context.current_project_id = beowulf.id
    window.show()
    # Loading raises the minimum size, so measure the size with it loaded.
    window.load_project(beowulf)
    qapp.processEvents()
    size = fitting_size(window)
    location = LocatorResolver(db_session).resolve("Beowulf", Locator(sentence=2))
    calls: list[tuple] = []
    real_load = window.load_project
    real_navigate = window.project_ui.navigate_to_sentence
    monkeypatch.setattr(
        window,
        "load_project",
        lambda p: calls.append(("load", p.id)) or real_load(p),
    )
    monkeypatch.setattr(
        window.project_ui,
        "navigate_to_sentence",
        lambda *ids: calls.append(("navigate", *ids)) or real_navigate(*ids),
    )
    shot = Shot(id="s", file="s.png", scene="card", window_size=size)
    ctx = make_context(window, grabber, shot=shot, location=location)
    scenes = {"card": lambda c: c.region(c.window.centralWidget())}
    image = SceneRunner(ctx, scenes=scenes.__getitem__).run()
    assert calls == [
        ("load", beowulf.id),
        (
            "navigate",
            location.chapter_id,
            location.section_id,
            location.sentence_id,
        ),
    ]
    assert window.project_ui.find_sentence_card(location.sentence_id) is not None
    assert not image.isNull()


def test_runner_skips_navigation_without_sentence(qapp, grabber, widgets):
    """A location without a sentence loads the project only."""
    window = FakeMainWindow()
    widgets.append(window)
    shot = Shot(id="s", file="s.png", scene="good", window_size=(400, 300))
    ctx = make_context(window, grabber, shot=shot, location=project_only("Proj"))
    runner = SceneRunner(ctx, scenes={"good": lambda c: QRect(0, 0, 5, 5)}.__getitem__)
    runner.run()
    assert window.loaded == ["Proj"]


#: Seconds within which an unexpected dialog must fail its Shot.
FAST_FAIL_S = 2


@pytest.fixture
def guard(qapp):
    """A started modal guard, stopped after the test."""
    started = ModalGuard(PopupCloser())
    started.start()
    yield started
    started.stop()


def test_unexpected_dialog_fails_shot_fast_and_next_shot_runs(
    qapp, grabber, widgets, guard
):
    """An unasked-for QMessageBox is closed and fails that Shot within ~1 s."""
    window = FakeMainWindow()
    widgets.append(window)

    def rude(ctx: SceneContext) -> QRect | None:
        QMessageBox.warning(ctx.window, "Warning", "No project open")
        return QRect(0, 0, 5, 5)

    scenes = {"rude": rude, "good": lambda c: QRect(0, 0, 30, 20)}
    first = Shot(id="first", file="a.png", scene="rude", window_size=(400, 300))
    ctx = SceneContext(window, project_only(), first, {}, grabber, guard=guard)
    started = time.monotonic()
    with pytest.raises(ShotError, match=r"unexpected dialog '.*': No project open"):
        SceneRunner(ctx, scenes=scenes.__getitem__).run()
    assert time.monotonic() - started < FAST_FAIL_S
    assert QApplication.activeModalWidget() is None
    second = Shot(id="second", file="b.png", scene="good", window_size=(400, 300))
    ctx2 = SceneContext(window, project_only(), second, {}, grabber, guard=guard)
    image = SceneRunner(ctx2, scenes=scenes.__getitem__).run()
    assert (image.width(), image.height()) == (60, 40)


def test_expected_dialog_inside_capture_while_open_is_left_alone(
    qapp, grabber, widgets, guard
):
    """A dialog the scene opens through capture_while_open is captured, not failed."""
    window = FakeMainWindow()
    widgets.append(window)

    def scene(ctx: SceneContext) -> QRect | None:
        def opener() -> None:
            QMessageBox.warning(ctx.window, "T", "expected")

        ctx.capture_while_open(opener, lambda: QRect(0, 0, 10, 10))
        return None

    shot = Shot(id="s", file="s.png", scene="dlg", window_size=(400, 300))
    ctx = SceneContext(window, project_only(), shot, {}, grabber, guard=guard)
    image = SceneRunner(ctx, scenes={"dlg": scene}.__getitem__).run()
    assert image is ctx.captured
    assert guard.tripped is None
    assert QApplication.activeModalWidget() is None


def test_runner_fails_when_project_is_not_open(qapp, grabber, widgets):
    """If loading leaves another project open, the Shot fails before the scene."""
    window = FakeMainWindow()
    widgets.append(window)
    window.app_context = SimpleNamespace(current_project_id=None)
    project = SimpleNamespace(id=7, name="Beowulf")
    location = ResolvedLocation(project, None, None, None, None)  # type: ignore[arg-type]
    shot = Shot(id="s", file="s.png", scene="good", window_size=(400, 300))
    ran: list[bool] = []
    scenes = {"good": lambda c: ran.append(True) or QRect(0, 0, 5, 5)}
    ctx = make_context(window, grabber, shot=shot, location=location)
    with pytest.raises(ShotError, match="'Beowulf' \\(id 7\\) is not open"):
        SceneRunner(ctx, scenes=scenes.__getitem__).run()
    assert ran == []


def test_runner_waits_for_late_status_message_before_grabbing(qapp, widgets):
    """A status message shown during the scene has cleared when the rect is grabbed."""
    window = FakeMainWindow()
    widgets.append(window)
    seen: list[str] = []

    def source(rect: QRect):
        seen.append(window.statusBar().currentMessage())
        return gradient_image(rect)

    grabber = ScreenGrabber(
        FakeScreen(available=QRect(-5000, -5000, 20000, 20000)), source=source
    )

    def scene(ctx: SceneContext) -> QRect | None:
        window.statusBar().showMessage("Saved", 300)
        return QRect(0, 0, 5, 5)

    shot = Shot(id="s", file="s.png", scene="late", window_size=(400, 300))
    ctx = make_context(window, grabber, shot=shot, location=project_only())
    SceneRunner(ctx, scenes={"late": scene}.__getitem__).run()
    assert seen == [""]


def test_expecting_popup_nests_and_restores(qapp, grabber, widgets, guard):
    """An inner expecting_popup block leaves the outer one still expecting."""
    window = QWidget()
    widgets.append(window)
    ctx = SceneContext(window, project_only(), Shot(id="s", file="s.png"), {}, grabber)
    ctx.guard = guard
    with ctx.expecting_popup():
        with ctx.expecting_popup():
            assert guard.expected
        assert guard.expected
    assert not guard.expected


def test_runner_reports_stages_in_order(qapp, grabber, widgets):
    """on_stage hears project-loaded, scene-started and grab-done."""
    window = FakeMainWindow()
    widgets.append(window)
    stages: list[str] = []
    shot = Shot(id="s", file="s.png", scene="good", window_size=(400, 300))
    ctx = make_context(window, grabber, shot=shot, location=project_only())
    SceneRunner(
        ctx,
        scenes={"good": lambda c: QRect(0, 0, 5, 5)}.__getitem__,
        on_stage=stages.append,
    ).run()
    assert stages == ["project-loaded", "scene-started", "grab-done"]


def test_mark_as_menu_fails_when_pill_is_hidden(qapp, grabber, widgets, monkeypatch):
    """mark_as_menu refuses to open anything when the card shows no pill."""
    from qtscreenshotter.scenes import _cards, menus  # noqa: PLC0415

    host = QWidget()
    widgets.append(host)
    pill = QPushButton("Mark as", host)
    pill.hide()
    card = SimpleNamespace(header=SimpleNamespace(pill_button=pill))
    monkeypatch.setattr(menus, "focus_card", lambda _ctx: card)
    ctx = make_context(host, grabber)
    with pytest.raises(_cards.CardSceneError, match="no Mark as pill"):
        menus.mark_as_menu(ctx)

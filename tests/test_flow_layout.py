from oeapp.ui.flow_layout import FlowLayout
from PySide6.QtWidgets import QLabel, QWidget


def build(qtbot, n=6):
    host = QWidget()
    qtbot.addWidget(host)
    layout = FlowLayout(host, spacing=4)
    labels = [QLabel(f"chip number {i}") for i in range(n)]
    for label in labels:
        layout.addWidget(label)
    return host, layout, labels


def test_wraps_into_more_rows_when_narrow(qtbot):
    host, layout, _ = build(qtbot)
    assert layout.heightForWidth(150) > layout.heightForWidth(2000)


def test_set_geometry_places_items_on_rows(qtbot):
    host, layout, labels = build(qtbot)
    host.resize(200, layout.heightForWidth(200))
    host.show()
    qtbot.waitExposed(host)
    assert len({label.y() for label in labels}) > 1
    assert all(label.geometry().right() <= 200 for label in labels)


def test_wide_single_item_does_not_loop_forever(qtbot):
    host, layout, _ = build(qtbot, n=1)
    assert layout.heightForWidth(5) > 0


def test_clear_removes_widgets(qtbot):
    host, layout, _ = build(qtbot)
    layout.clear()
    assert layout.count() == 0

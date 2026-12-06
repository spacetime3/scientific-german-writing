"""Smoke test of the Qt GUI (runs headless with the offscreen platform)."""

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from beamcaustic.gui import MainWindow  # noqa: E402
from beamcaustic.io import load_setup  # noqa: E402

EXAMPLE = Path(__file__).parent.parent / "examples" / "pm_faser_setup.json"


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_slider_preview_and_commit(app):
    w = MainWindow(load_setup(EXAMPLE), str(EXAMPLE))
    w.table.selectRow(2)
    assert w.caustic.comp_box.currentIndex() == 2
    w.caustic.spin.setValue(700.0)
    assert w.setup.components[2].distance == 675  # only preview so far
    assert w.info.item(4, 1).text() == "700"
    w.caustic.keep_btn.click()
    assert w.setup.components[2].distance == 700
    w.dirty = False


def test_table_edit_and_invalid_input(app):
    w = MainWindow(load_setup(EXAMPLE), str(EXAMPLE))
    w.table.item(0, 4).setText("200")
    assert w.setup.components[0].element.values[0] == 200
    w.table.item(0, 4).setText("abc")
    assert w.setup.components[0].element.values[0] == 200
    w.add_component("mirror")
    w.table.item(4, 4).setText("500 / 20")
    assert w.setup.components[4].element.values == [500, 20]
    w.dirty = False

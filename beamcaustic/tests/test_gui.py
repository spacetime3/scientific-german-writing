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


FIBER_EXAMPLE = Path(__file__).parent.parent / "examples" / "pm_faser_kopplung.json"


def test_fiber_coupling_display(app):
    w = MainWindow(load_setup(FIBER_EXAMPLE), str(FIBER_EXAMPLE))
    assert "η =" in w.coupling_label.text() and "Obergrenze" in w.coupling_label.text()
    assert "η =" in w.caustic.ax.get_title()
    assert w.caustic.zoom_ax is not None
    assert not w.coupling.isHidden()
    eta = w.setup.propagate().coupling.eta
    assert w.coupling.table.item(0, 2).text() == f"{eta * 100:.2f}".replace(".", ",")
    # a setup without fiber hides the coupling display
    w.table.cellWidget(5, 1).setCurrentText("Linse")
    assert w.coupling.isHidden() and w.coupling_label.text() == ""
    w.dirty = False


def test_optimize_dialog_preview_and_apply(app):
    from beamcaustic.gui import OptimizeDialog

    w = MainWindow(load_setup(FIBER_EXAMPLE), str(FIBER_EXAMPLE))
    eta0 = w.setup.propagate().coupling.eta
    dlg = OptimizeDialog(w)
    dlg.set_free(2, "distance", lo=610, hi=800)   # L3
    dlg.set_free(5, "distance", lo=5, hi=20)      # fiber, relative to FK
    dlg.run()
    assert dlg.result.eta > eta0
    assert w.caustic.preview is not None              # preview only
    assert w.setup.components[2].distance == 675
    assert "(Vorschau)" in w.caustic.ax.get_title()
    new_l3, eta_opt = dlg.result.values[0], dlg.result.eta
    dlg.apply_btn.click()
    assert w.setup.components[2].distance == pytest.approx(new_l3)
    assert w.caustic.preview is None
    assert w.setup.propagate().coupling.eta == pytest.approx(eta_opt)
    assert eta_opt > 0.999
    dlg.reject()
    w.dirty = False

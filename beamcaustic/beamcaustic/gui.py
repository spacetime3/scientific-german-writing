"""Qt user interface: component table, caustic plot and beam info table."""

from __future__ import annotations

import copy
import math
import sys
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog,
    QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout,
    QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow,
    QMessageBox, QPushButton, QSlider, QSpinBox, QSplitter, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from .beam import Beam, BeamAxis
from .coupling import UPPER_BOUND_NOTE, Coupling
from .elements import ELEMENT_TYPES, LABEL_TO_KIND, Fiber, Lens, Mirror, make_element
from .formatting import fmt_fixed, fmt_number, parse_number, parse_params
from .io import coupling_table, export_csv, load_setup, save_setup
from .optimize import (OptimizationResult, Variable, get_value, optimize_coupling,
                       set_value)
from .plotting import (FIBER_COLOR, coupling_title, draw_fiber, label_offsets,
                       setup_axes)
from .system import Component, Result, Setup

APP_NAME = "BeamCaustic"
ERROR_BG = QColor(255, 200, 200)


def default_setup() -> Setup:
    return Setup(
        Beam(1064.0, BeamAxis(0.15, 0.0, 1.0)),
        [Component("L1", Lens([100.0]), 200.0)],
    )


# =================================================================== dialogs
class BeamDialog(QDialog):
    """Initial beam settings (wavelength, w0, waist position, M^2)."""

    def __init__(self, beam: Beam, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Strahl-Einstellungen")
        self._fields: dict[str, QLineEdit] = {}

        box = QGroupBox("Startstrahl")
        grid = QGridLayout(box)
        grid.addWidget(QLabel("Wellenlänge [nm] ="), 0, 0)
        self.wl = QLineEdit(fmt_number(beam.wavelength_nm, 9))
        grid.addWidget(self.wl, 0, 1)
        self.astig = QCheckBox("Astigmatisch")
        self.astig.setChecked(beam.astigmatic)
        grid.addWidget(self.astig, 0, 3)
        grid.addWidget(QLabel("<b>X</b>"), 1, 1, Qt.AlignCenter)
        grid.addWidget(QLabel("<b>Y</b>"), 1, 3, Qt.AlignCenter)
        rows = [("w0 [mm] =", "w0"), ("z [mm] =", "z0"), ("M² =", "m2")]
        for r, (label, attr) in enumerate(rows, start=2):
            grid.addWidget(QLabel(label), r, 0)
            grid.addWidget(QLabel(label), r, 2)
            for col, axis_name in ((1, "x"), (3, "y")):
                axis = getattr(beam, axis_name)
                edit = QLineEdit(fmt_number(getattr(axis, attr), 9))
                grid.addWidget(edit, r, col)
                self._fields[f"{axis_name}.{attr}"] = edit

        self.astig.toggled.connect(self._toggle_y)
        self._toggle_y(beam.astigmatic)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(box)
        lay.addWidget(buttons)
        self.result_beam: Beam | None = None

    def _toggle_y(self, on: bool) -> None:
        for key, edit in self._fields.items():
            if key.startswith("y."):
                edit.setEnabled(on)
                if not on:
                    edit.setText(self._fields["x." + key[2:]].text())

    def _accept(self) -> None:
        try:
            vals = {k: parse_number(e.text()) for k, e in self._fields.items()}
            wl = parse_number(self.wl.text())
            astig = self.astig.isChecked()
            if not astig:
                for a in ("w0", "z0", "m2"):
                    vals[f"y.{a}"] = vals[f"x.{a}"]
            if wl <= 0 or vals["x.w0"] <= 0 or vals["y.w0"] <= 0:
                raise ValueError("Wellenlänge und w0 müssen > 0 sein")
            if vals["x.m2"] < 1 or vals["y.m2"] < 1:
                raise ValueError("M² muss >= 1 sein")
        except ValueError as exc:
            QMessageBox.warning(self, "Ungültige Eingabe", str(exc))
            return
        self.result_beam = Beam(
            wl,
            BeamAxis(vals["x.w0"], vals["x.z0"], vals["x.m2"]),
            BeamAxis(vals["y.w0"], vals["y.z0"], vals["y.m2"]),
            astig,
        )
        self.accept()


# ========================================================= component table
class ComponentTable(QTableWidget):
    """Editable list of components."""

    COLS = ["Name", "Typ", "Position [mm]", "Ref.", "Parameter", "Parameter-Typ"]
    changed = Signal()
    message = Signal(str)

    def __init__(self, setup: Setup, parent=None):
        super().__init__(0, len(self.COLS), parent)
        self.setup = setup
        self._updating = False
        self.setHorizontalHeaderLabels(self.COLS)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        hdr = self.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.Interactive)
        hdr.setStretchLastSection(True)
        for col, width in enumerate((80, 90, 100, 45, 130)):
            self.setColumnWidth(col, width)
        self.itemChanged.connect(self._on_item_changed)

    def set_setup(self, setup: Setup) -> None:
        self.setup = setup
        self.refresh()

    def refresh(self) -> None:
        self._updating = True
        sel = self.current_index()
        self.setRowCount(len(self.setup.components))
        for r, comp in enumerate(self.setup.components):
            self._fill_row(r, comp)
        if sel is not None and sel < self.rowCount():
            self.selectRow(sel)
        self._updating = False

    def _fill_row(self, r: int, comp: Component) -> None:
        def item(text: str, editable: bool = True, bold: bool = False) -> QTableWidgetItem:
            it = QTableWidgetItem(text)
            it.setTextAlignment(Qt.AlignCenter)
            if not editable:
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            if bold:
                f = it.font()
                f.setBold(True)
                it.setFont(f)
            return it

        self.setItem(r, 0, item(comp.name, bold=True))
        combo = self.cellWidget(r, 1)
        if not isinstance(combo, QComboBox):
            combo = QComboBox()
            for cls in ELEMENT_TYPES.values():
                combo.addItem(cls.label)
            combo.currentTextChanged.connect(
                lambda text, row=r: self._on_type_changed(row, text))
            self.setCellWidget(r, 1, combo)
        combo.blockSignals(True)
        combo.setCurrentText(comp.element.label)
        combo.blockSignals(False)
        self.setItem(r, 2, item(fmt_number(comp.distance, 9), bold=True))
        self.setItem(r, 3, item(str(comp.ref)))
        self.setItem(r, 4, item(comp.element.param_text(), bold=True))
        desc = item(comp.element.param_description(), editable=False)
        f = desc.font()
        f.setItalic(True)
        desc.setFont(f)
        self.setItem(r, 5, desc)

    def current_index(self) -> int | None:
        rows = self.selectionModel().selectedRows() if self.selectionModel() else []
        return rows[0].row() if rows else None

    def _on_type_changed(self, row: int, label: str) -> None:
        if self._updating:
            return
        comp = self.setup.components[row]
        kind = LABEL_TO_KIND[label]
        if kind == comp.element.kind:
            return
        comp.element = make_element(kind, [])
        self.refresh()
        self.changed.emit()

    def _on_item_changed(self, it: QTableWidgetItem) -> None:
        if self._updating:
            return
        r, c = it.row(), it.column()
        comp = self.setup.components[r]
        text = it.text()
        try:
            if c == 0:
                if not text.strip():
                    raise ValueError("Name darf nicht leer sein")
                comp.name = text.strip()
            elif c == 2:
                comp.distance = parse_number(text)
            elif c == 3:
                ref = int(text.strip() or 0)
                old = comp.ref
                comp.ref = ref
                try:
                    self.setup.positions()
                except ValueError:
                    comp.ref = old
                    raise
            elif c == 4:
                if not text.strip():
                    raise ValueError("Parameter fehlen")
                comp.element = make_element(comp.element.kind, parse_params(text))
        except ValueError as exc:
            self.message.emit(f"Ungültige Eingabe in {self.COLS[c]}: {exc}")
            self._updating = True
            it.setBackground(ERROR_BG)
            self._updating = False
            return
        self.refresh()
        self.changed.emit()


# ============================================================ caustic plot
class CausticPanel(QWidget):
    """Caustic plot with a slider to vary one component quantity."""

    preview_changed = Signal()
    commit = Signal(int, str, float)
    hover = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setup: Setup | None = None
        self.preview: Setup | None = None
        self._busy = False
        self._scale = 10.0  # slider steps per unit

        self.keep_btn = QPushButton("Übernehmen")
        self.keep_btn.setToolTip("Den mit dem Schieberegler eingestellten Wert in die Tabelle übernehmen")
        self.reset_btn = QPushButton("Verwerfen")
        self.comp_box = QComboBox()
        self.qty_box = QComboBox()
        self.slider = QSlider(Qt.Horizontal)
        self.spin = QDoubleSpinBox()
        self.spin.setDecimals(2)
        self.spin.setKeyboardTracking(False)
        self.min_label, self.max_label = QLabel(), QLabel()
        self.show_waists = QCheckBox("Taillen")
        self.show_waists.setChecked(True)

        top = QGridLayout()
        top.addWidget(self.keep_btn, 0, 0, 2, 1)
        top.addWidget(self.comp_box, 0, 1)
        top.addWidget(self.qty_box, 1, 1)
        top.addWidget(self.reset_btn, 0, 2, 2, 1)
        top.addWidget(self.min_label, 1, 3)
        top.addWidget(self.slider, 0, 3, 1, 3)
        top.addWidget(self.max_label, 1, 5, Qt.AlignRight)
        top.addWidget(self.spin, 0, 6)
        top.addWidget(self.show_waists, 1, 6)
        top.setColumnStretch(4, 1)

        self.fig = Figure(figsize=(7, 4), dpi=90, layout="constrained")
        self.ax = self.fig.add_subplot(111)
        self.zoom_ax = None
        self.canvas = FigureCanvasQTAgg(self.fig)
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(self.canvas, 1)

        self.comp_box.currentIndexChanged.connect(self._on_selection)
        self.qty_box.currentIndexChanged.connect(self._on_selection)
        self.slider.valueChanged.connect(self._on_slider)
        self.spin.valueChanged.connect(self._on_spin)
        self.keep_btn.clicked.connect(self._on_keep)
        self.reset_btn.clicked.connect(self.discard)
        self.show_waists.toggled.connect(lambda _: self.redraw())
        self.canvas.mpl_connect("motion_notify_event", self._on_motion)

    # ---------------------------------------------------------------- data
    def set_setup(self, setup: Setup, keep_selection: bool = True) -> None:
        self.setup = setup
        self.preview = None
        self._busy = True
        old = self.comp_box.currentIndex() if keep_selection else -1
        self.comp_box.clear()
        for i, c in enumerate(setup.components, start=1):
            self.comp_box.addItem(f"({i}) {c.name}")
        if 0 <= old < self.comp_box.count():
            self.comp_box.setCurrentIndex(old)
        self._busy = False
        self._on_selection()

    def select_component(self, index: int) -> None:
        if 0 <= index < self.comp_box.count():
            self.comp_box.setCurrentIndex(index)

    def active_setup(self) -> Setup | None:
        return self.preview or self.setup

    def _quantity(self) -> tuple[int, str] | None:
        i = self.comp_box.currentIndex()
        if self.setup is None or i < 0 or i >= len(self.setup.components):
            return None
        return i, self.qty_box.currentData() or "distance"

    def _current_value(self, setup: Setup, i: int, qty: str) -> float:
        comp = setup.components[i]
        if qty == "distance":
            return comp.distance
        return comp.element.values[int(qty[1:])]

    @staticmethod
    def _set_value(setup: Setup, i: int, qty: str, value: float) -> None:
        set_value(setup, i, qty, value)

    def set_preview(self, setup: Setup | None) -> None:
        """Show an externally computed setup (e.g. optimiser result) as preview."""
        self.preview = setup
        self.redraw()
        self.preview_changed.emit()

    def _on_selection(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.preview = None
        i = self.comp_box.currentIndex()
        prev_qty = self.qty_box.currentData()
        self.qty_box.clear()
        if self.setup is not None and 0 <= i < len(self.setup.components):
            el = self.setup.components[i].element
            self.qty_box.addItem("Position", "distance")
            for k, (name, _) in enumerate(el.param_spec):
                if k < max(el.min_params, el._given) or not math.isnan(el.values[k]):
                    self.qty_box.addItem(name, f"p{k}")
            idx = self.qty_box.findData(prev_qty)
            self.qty_box.setCurrentIndex(max(idx, 0))
        self._busy = False
        self._configure_slider()
        self.redraw()
        self.preview_changed.emit()

    def _configure_slider(self) -> None:
        q = self._quantity()
        enabled = q is not None
        for w in (self.slider, self.spin, self.keep_btn, self.reset_btn):
            w.setEnabled(enabled)
        if not enabled:
            return
        i, qty = q
        v = self._current_value(self.setup, i, qty)
        if qty == "distance":
            z0, z1 = self.setup.z_extent()
            lo, hi = min(0.0, v), max(z1 * 1.3, v + 100)
            if self.setup.components[i].ref:
                lo, hi = v - (z1 - z0), v + (z1 - z0)
        else:
            span = max(abs(v), 10.0)
            lo, hi = v - span, v + span
            name = self.qty_box.currentText()
            if "AOI" in name:
                lo, hi = 0.0, 89.0
            elif "Brechzahl" in name:
                lo, hi = 1.0, max(4.0, v)
            elif "Länge" in name:
                lo = 0.0
            elif "MFD" in name:
                lo, hi = 0.1, max(2 * v, 20.0)
        self._busy = True
        self.slider.setRange(int(round(lo * self._scale)), int(round(hi * self._scale)))
        self.slider.setValue(int(round(v * self._scale)))
        self.spin.setRange(-1e9, 1e9)
        self.spin.setValue(v)
        self.min_label.setText(fmt_number(lo, 5))
        self.max_label.setText(fmt_number(hi, 5))
        self._busy = False

    def _apply_preview(self, value: float) -> None:
        q = self._quantity()
        if q is None or self.setup is None:
            return
        i, qty = q
        trial = copy.deepcopy(self.setup)
        try:
            self._set_value(trial, i, qty, value)
            trial.positions()
        except ValueError as exc:
            self.hover.emit(str(exc))
            return
        self.preview = trial
        self.redraw()
        self.preview_changed.emit()

    def _on_slider(self, ival: int) -> None:
        if self._busy:
            return
        value = ival / self._scale
        self._busy = True
        self.spin.setValue(value)
        self._busy = False
        self._apply_preview(value)

    def _on_spin(self, value: float) -> None:
        if self._busy:
            return
        self._busy = True
        if value * self._scale < self.slider.minimum() or value * self._scale > self.slider.maximum():
            lo = min(self.slider.minimum(), int(value * self._scale))
            hi = max(self.slider.maximum(), int(value * self._scale))
            self.slider.setRange(lo, hi)
        self.slider.setValue(int(round(value * self._scale)))
        self._busy = False
        self._apply_preview(value)

    def _on_keep(self) -> None:
        q = self._quantity()
        if q is None or self.preview is None:
            return
        i, qty = q
        self.commit.emit(i, qty, self._current_value(self.preview, i, qty))

    def discard(self) -> None:
        self.preview = None
        self._configure_slider()
        self.redraw()
        self.preview_changed.emit()

    # ---------------------------------------------------------------- plot
    def redraw(self) -> None:
        setup = self.active_setup()
        try:
            res = setup.propagate() if setup is not None else None
        except ValueError as exc:
            self.ax, self.zoom_ax = setup_axes(self.fig, False)
            self.ax.text(0.5, 0.5, str(exc), ha="center", transform=self.ax.transAxes)
            self.canvas.draw_idle()
            return
        self.ax, self.zoom_ax = setup_axes(self.fig, res is not None and res.coupling is not None)
        ax = self.ax
        if res is None:
            self.canvas.draw_idle()
            return
        z0, z1 = setup.z_extent(res)
        z = np.linspace(z0, z1, 1500)
        z = np.unique(np.concatenate([z, [r.z for r in res.rows]]))
        wx, wy = setup.caustic(z, res)
        self._last = (setup, res)

        ax.plot(z, wx, color="#1a9e1a", lw=1.6, label="x")
        ax.plot(z, -wx, color="#1a9e1a", lw=1.6)
        if setup.beam.astigmatic or setup.components and not np.allclose(wx, wy, equal_nan=True):
            ax.plot(z, wy, color="#1f5fbf", lw=1.4, ls="--", label="y")
            ax.plot(z, -wy, color="#1f5fbf", lw=1.4, ls="--")
            ax.legend(loc="upper left", fontsize=8)
        ax.axhline(0, color="k", lw=0.8, ls="-.")

        wmax = float(np.nanmax(np.maximum(wx, wy))) if len(z) else 1.0
        sel = self.comp_box.currentIndex()
        levels = label_offsets(res.positions, z1 - z0)
        for i, comp in enumerate(setup.components):
            p = res.positions[i]
            length = comp.element.length()
            lw = 2.6 if i == sel else 1.6
            base = FIBER_COLOR if isinstance(comp.element, Fiber) else "k"
            if isinstance(comp.element, Fiber):
                lw += 1.0
            color = "#d02020" if (i == sel and self.preview is not None) else base
            if length > 0:
                ax.axvspan(p, p + length, color="#9ecae1", alpha=0.5)
            ax.axvline(p, color=color, lw=lw)
            if length > 0:
                ax.axvline(p + length, color=color, lw=lw)
            ax.annotate(comp.name, (p, -wmax * (0.82 - 0.12 * levels[i])), xytext=(2, 0),
                        textcoords="offset points", fontsize=8)

        if self.show_waists.isChecked():
            self._draw_waists(ax, res, z0, z1)

        ax.set_xlim(z0, z1)
        ax.set_ylim(-wmax * 1.15, wmax * 1.15)
        draw_fiber(ax, setup, res, z0, self.zoom_ax)
        ax.set_xlabel("z [mm]", fontsize=9)
        ax.set_ylabel("w [mm]", fontsize=9)
        ax.tick_params(labelsize=8)
        ax.grid(True, color="#dddddd", lw=0.6)
        title = "   ".join(t for t in (setup.title, coupling_title(res)) if t)
        if self.preview is not None:
            title = (title + "  " if title else "") + "(Vorschau)"
        ax.set_title(title, fontsize=9)
        self.canvas.draw_idle()

    @staticmethod
    def _draw_waists(ax, res: Result, z0: float, z1: float) -> None:
        # waist of each free-space region that actually lies inside it
        bounds = [(z0, res.rows[0].z if res.rows else z1, res.rows[0] if res.rows else None, "in")]
        outs = [r for r in res.rows if r.side == "out"]
        ins = [r for r in res.rows if r.side == "in"]
        for k, out in enumerate(outs):
            end = ins[k + 1].z if k + 1 < len(ins) else z1
            bounds.append((out.z, end, out, "out"))
        for start, end, row, _ in bounds:
            if row is None:
                continue
            st = row.x
            zw = st.waist_position
            if start - 1e-9 <= zw <= end + 1e-9:
                ax.plot([zw, zw], [st.waist_radius, -st.waist_radius], color="#e08000", lw=1)
                ax.annotate(f"w0={st.waist_radius * 1e3:.1f} µm", (zw, st.waist_radius),
                            xytext=(3, 4), textcoords="offset points", fontsize=7,
                            color="#b06000")

    def _on_motion(self, event) -> None:
        if event.inaxes is not self.ax or event.xdata is None or not hasattr(self, "_last"):
            return
        setup, res = self._last
        wx, wy = setup.caustic(np.array([event.xdata]), res)
        if not np.isfinite(wx[0]):
            self.hover.emit(f"z = {fmt_fixed(event.xdata, 2)} mm   (hinter der Faser)")
            return
        txt = f"z = {fmt_fixed(event.xdata, 2)} mm   w_x = {fmt_fixed(wx[0], 4)} mm"
        if setup.beam.astigmatic or abs(wx[0] - wy[0]) > 1e-12:
            txt += f"   w_y = {fmt_fixed(wy[0], 4)} mm"
        self.hover.emit(txt)


# ========================================================= beam info table
class BeamInfoTable(QTableWidget):
    HEAD = [
        ("Name", None, None), ("Position [mm]", "z", "z"),
        ("Strahlradius [mm]", "x", "radius"), ("", "y", "radius"),
        ("Lok. Divergenz (halber Winkel) [mrad]", "x", "divergence"), ("", "y", "divergence"),
        ("ROC [mm]", "x", "roc"), ("", "y", "roc"),
        ("Taillenposition [mm]", "x", "waist_position"), ("", "y", "waist_position"),
        ("Taillenradius [mm]", "x", "waist_radius"), ("", "y", "waist_radius"),
        ("Rayleighlänge [mm]", "x", "rayleigh_length"), ("", "y", "rayleigh_length"),
    ]
    DECIMALS = {"radius": 6, "divergence": 3, "roc": 2, "waist_position": 3,
                "waist_radius": 4, "rayleigh_length": 3}

    def __init__(self, parent=None):
        super().__init__(0, len(self.HEAD), parent)
        labels = []
        for title, axis, _ in self.HEAD:
            if axis in ("x", "y"):
                labels.append(f"{title}\n{axis.upper()}" if title else f"\n{axis.upper()}")
            else:
                labels.append(f"{title}\n{'z' if axis == 'z' else ''}")
        self.setHorizontalHeaderLabels(labels)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)

    def show_result(self, res: Result | None) -> None:
        if res is None:
            self.setRowCount(0)
            return
        self.setRowCount(len(res.rows))
        for r, row in enumerate(res.rows):
            for c, (_, axis, attr) in enumerate(self.HEAD):
                if attr is None:
                    text = row.name
                elif attr == "z":
                    text = fmt_number(row.z, 9)
                else:
                    v = getattr(getattr(row, axis), attr)
                    if attr == "divergence":
                        v *= 1e3
                    text = fmt_fixed(v, self.DECIMALS[attr])
                it = QTableWidgetItem(text)
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if c == 0:
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                    it.setTextAlignment(Qt.AlignCenter)
                self.setItem(r, c, it)


# ========================================================== coupling table
class CouplingPanel(QWidget):
    """Fiber coupling efficiency (shown next to the beam info table)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.title = QLabel()
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["X", "Y", "Gesamt"])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: #a05000;")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.title)
        lay.addWidget(self.table, 1)
        lay.addWidget(self.note)

    def show_coupling(self, c: Coupling | None) -> None:
        self.setVisible(c is not None)
        if c is None:
            self.table.setRowCount(0)
            return
        self.title.setText(f"<b>Faserkopplung {c.name}</b> (z = {fmt_number(c.z, 9)} mm)")
        rows = coupling_table(c)
        self.table.setRowCount(len(rows))
        self.table.setVerticalHeaderLabels([r[0] for r in rows])
        for r, (label, *vals) in enumerate(rows):
            digits = 2 if label.startswith(("ROC", "η")) else 3
            for col, v in enumerate(vals):
                text = v if isinstance(v, str) else fmt_fixed(v, digits)
                it = QTableWidgetItem(text)
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if r == 0:
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                self.table.setItem(r, col, it)
        self.note.setText(UPPER_BOUND_NOTE if c.upper_bound else "")
        self.note.setVisible(c.upper_bound)


# ======================================================= optimiser dialog
class OptimizeDialog(QDialog):
    """Free positions (and optionally focal lengths) to maximise the coupling.

    The result is shown as preview in the caustic plot; "Übernehmen" writes
    it into the component table."""

    COLS = ["Frei", "Komponente", "Größe", "Aktuell", "Min", "Max", "Ergebnis"]

    def __init__(self, window: "MainWindow"):
        super().__init__(window)
        self.setWindowTitle("Kopplung optimieren")
        self.window_ = window
        self.setup = window.setup
        self.result: OptimizationResult | None = None
        self._rows: list[tuple[int, str]] = []

        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self._fill()

        self.grid = QSpinBox()
        self.grid.setRange(10, 200000)
        self.grid.setSingleStep(500)
        self.grid.setValue(3000)
        self.grid.setToolTip("Gesamtzahl der Punkte der groben Rastersuche")
        self.info = QLabel()
        self.info.setWordWrap(True)
        self._show_start()

        self.run_btn = QPushButton("Optimieren")
        self.apply_btn = QPushButton("Übernehmen")
        self.apply_btn.setToolTip("Ergebnis in die Komponententabelle schreiben")
        self.apply_btn.setEnabled(False)
        self.discard_btn = QPushButton("Verwerfen")
        close_btn = QPushButton("Schließen")
        self.run_btn.clicked.connect(self.run)
        self.apply_btn.clicked.connect(self.apply)
        self.discard_btn.clicked.connect(self.discard)
        close_btn.clicked.connect(self.reject)

        form = QFormLayout()
        form.addRow("Rasterpunkte (grob):", self.grid)
        buttons = QHBoxLayout()
        for b in (self.run_btn, self.apply_btn, self.discard_btn):
            buttons.addWidget(b)
        buttons.addStretch(1)
        buttons.addWidget(close_btn)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(
            "Gewählte Größen werden innerhalb der Grenzen frei gegeben. Ablauf: "
            "grobe Rastersuche, dann lokale Optimierung (scipy)."))
        lay.addWidget(self.table, 1)
        lay.addLayout(form)
        lay.addWidget(self.info)
        lay.addLayout(buttons)
        self.resize(700, 420)

    # ---------------------------------------------------------------- table
    def _fill(self) -> None:
        setup = self.setup
        positions = setup.positions()
        res = setup.propagate()
        fiber = res.coupling.index if res.coupling else None
        ordered = sorted(positions)
        for i, comp in enumerate(setup.components):
            if fiber is not None and positions[i] > positions[fiber]:
                continue  # behind the fiber: no influence
            entries = [("distance", "Position [mm]" if comp.ref == 0
                        else f"Abstand zu ({comp.ref}) [mm]")]
            if isinstance(comp.element, Lens):
                entries.append(("p0", "Brennweite [mm]"))
            elif isinstance(comp.element, Mirror) and comp.element.values[0] not in (0,):
                entries.append(("p0", "ROC [mm]"))
            for qty, label in entries:
                v = get_value(setup, i, qty)
                if qty == "distance":
                    lo, hi = v - 50.0, v + 50.0
                    if comp.ref == 0:
                        k = ordered.index(positions[i])
                        prev = ordered[k - 1] if k > 0 else -math.inf
                        nxt = ordered[k + 1] if k + 1 < len(ordered) else math.inf
                        lo, hi = max(lo, prev), min(hi, nxt)
                else:
                    lo, hi = sorted((v / 2.0, v * 2.0))
                self._add_row(i, qty, f"({i + 1}) {comp.name}", label, v, lo, hi)

    def _add_row(self, i, qty, name, label, v, lo, hi) -> None:
        r = self.table.rowCount()
        self.table.insertRow(r)
        chk = QTableWidgetItem()
        chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
        chk.setCheckState(Qt.Unchecked)
        self.table.setItem(r, 0, chk)
        for col, text, editable in ((1, name, False), (2, label, False),
                                    (3, fmt_number(v, 9), False),
                                    (4, fmt_number(lo, 9), True),
                                    (5, fmt_number(hi, 9), True), (6, "", False)):
            it = QTableWidgetItem(text)
            if not editable:
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(r, col, it)
        self._rows.append((i, qty))

    def set_free(self, index: int, qty: str, free: bool = True,
                 lo: float | None = None, hi: float | None = None) -> None:
        """Select a variable programmatically (used by tests and scripts)."""
        r = self._rows.index((index, qty))
        self.table.item(r, 0).setCheckState(Qt.Checked if free else Qt.Unchecked)
        if lo is not None:
            self.table.item(r, 4).setText(fmt_number(lo, 9))
        if hi is not None:
            self.table.item(r, 5).setText(fmt_number(hi, 9))

    def variables(self) -> list[Variable]:
        out = []
        for r, (i, qty) in enumerate(self._rows):
            if self.table.item(r, 0).checkState() != Qt.Checked:
                continue
            lo = parse_number(self.table.item(r, 4).text())
            hi = parse_number(self.table.item(r, 5).text())
            out.append(Variable(i, qty, lo, hi))
        return out

    # -------------------------------------------------------------- actions
    def _show_start(self) -> None:
        c = self.setup.propagate().coupling
        self.info.setText(f"Aktuell: {c.summary()}" if c else "Keine Faser im Aufbau.")

    def run(self) -> None:
        try:
            variables = self.variables()
            if not variables:
                raise ValueError("Bitte mindestens eine Größe als frei markieren.")
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                self.result = optimize_coupling(self.setup, variables, self.grid.value())
            finally:
                QApplication.restoreOverrideCursor()
        except ValueError as exc:
            QMessageBox.warning(self, "Optimierung nicht möglich", str(exc))
            return
        res = self.result
        for r, (i, qty) in enumerate(self._rows):
            self.table.item(r, 6).setText("")
        for var, val in zip(res.variables, res.values):
            r = self._rows.index((var.index, var.qty))
            self.table.item(r, 6).setText(fmt_number(val, 7))
        c = res.setup.propagate().coupling
        text = (f"η: {fmt_fixed(res.eta_start * 100, 2)} % → "
                f"<b>{fmt_fixed(res.eta * 100, 2)} %</b>  "
                f"({res.grid_points} Rasterpunkte, {res.evaluations} Auswertungen)")
        if c is not None:
            text += (f"<br>Taillengröße {fmt_fixed(c.eta_size * 100, 2)} %, "
                     f"Taillenlage {fmt_fixed(c.eta_pos * 100, 2)} %")
            if c.upper_bound:
                text += "<br>Obergrenze, da M² > 1."
        if res.notes:
            text += "<br>Achtung: " + "; ".join(res.notes)
        self.info.setText(text)
        self.apply_btn.setEnabled(True)
        self.window_.caustic.set_preview(copy.deepcopy(res.setup))

    def apply(self) -> None:
        if self.result is None:
            return
        self.window_.apply_values(
            [(v.index, v.qty, val) for v, val in zip(self.result.variables, self.result.values)])
        self.result = None
        self.apply_btn.setEnabled(False)
        for r in range(self.table.rowCount()):
            i, qty = self._rows[r]
            self.table.item(r, 3).setText(fmt_number(get_value(self.setup, i, qty), 9))
        self._show_start()

    def discard(self) -> None:
        self.result = None
        self.apply_btn.setEnabled(False)
        for r in range(self.table.rowCount()):
            self.table.item(r, 6).setText("")
        self.window_.caustic.discard()
        self._show_start()

    def reject(self) -> None:
        if self.result is not None:
            self.window_.caustic.discard()
        super().reject()


# ============================================================= main window
class MainWindow(QMainWindow):
    def __init__(self, setup: Setup | None = None, path: str | None = None):
        super().__init__()
        self.setup = setup or default_setup()
        self.path: Path | None = Path(path) if path else None
        self.dirty = False

        self.table = ComponentTable(self.setup)
        self.caustic = CausticPanel()
        self.info = BeamInfoTable()
        self.coupling = CouplingPanel()
        self.coupling_label = QLabel()

        top = QSplitter(Qt.Horizontal)
        top.addWidget(self.table)
        top.addWidget(self.caustic)
        top.setSizes([620, 780])
        main = QSplitter(Qt.Vertical)
        main.addWidget(top)
        bottom = QSplitter(Qt.Horizontal)
        bottom.addWidget(self.info)
        bottom.addWidget(self.coupling)
        bottom.setSizes([1050, 400])
        main.addWidget(bottom)
        main.setSizes([480, 260])
        self.setCentralWidget(main)

        self.table.changed.connect(self._on_model_changed)
        self.table.message.connect(lambda m: self.statusBar().showMessage(m, 8000))
        self.table.itemSelectionChanged.connect(self._on_table_selection)
        self.caustic.preview_changed.connect(self._update_info)
        self.caustic.commit.connect(self._on_commit)
        self.caustic.hover.connect(lambda m: self.statusBar().showMessage(m))

        self.statusBar().addPermanentWidget(self.coupling_label)
        self._build_menu()
        self.resize(1450, 800)
        self._reload_all()

    # ---------------------------------------------------------------- menu
    def _build_menu(self) -> None:
        def act(menu, text, slot, shortcut=None):
            a = QAction(text, self)
            if shortcut:
                a.setShortcut(QKeySequence(shortcut))
            a.triggered.connect(slot)
            menu.addAction(a)
            return a

        m = self.menuBar().addMenu("&Datei")
        act(m, "Neu", self.new_file, QKeySequence.New)
        act(m, "Öffnen…", self.open_file, QKeySequence.Open)
        act(m, "Speichern", self.save_file, QKeySequence.Save)
        act(m, "Speichern unter…", self.save_file_as, QKeySequence.SaveAs)
        m.addSeparator()
        act(m, "Beam-Info als CSV exportieren…", self.export_info)
        act(m, "Kaustik als Bild speichern…", self.export_plot)
        m.addSeparator()
        act(m, "Beenden", self.close, QKeySequence.Quit)

        m = self.menuBar().addMenu("&Komponenten")
        for cls in ELEMENT_TYPES.values():
            act(m, f"{cls.label} hinzufügen", lambda _=False, k=cls.kind: self.add_component(k))
        m.addSeparator()
        act(m, "Komponente entfernen", self.remove_component, QKeySequence.Delete)
        act(m, "Nach oben", lambda: self.move_component(-1), "Ctrl+Up")
        act(m, "Nach unten", lambda: self.move_component(1), "Ctrl+Down")

        m = self.menuBar().addMenu("&Analyse")
        act(m, "Strahl-Einstellungen…", self.edit_beam, "Ctrl+B")
        act(m, "Titel des Setups…", self.edit_title)
        m.addSeparator()
        act(m, "Kopplung optimieren…", self.optimize_coupling, "Ctrl+K")

        m = self.menuBar().addMenu("&Hilfe")
        act(m, "Über", self.about)

    # -------------------------------------------------------------- update
    def _reload_all(self) -> None:
        self.table.set_setup(self.setup)
        self.caustic.set_setup(self.setup)
        self._update_info()
        self._update_title()

    def _on_model_changed(self) -> None:
        self.dirty = True
        self.caustic.set_setup(self.setup)
        self._update_info()
        self._update_title()

    def _update_info(self) -> None:
        setup = self.caustic.active_setup() or self.setup
        try:
            res = setup.propagate()
        except ValueError as exc:
            self.statusBar().showMessage(str(exc), 8000)
            self.info.show_result(None)
            self.coupling.show_coupling(None)
            self.coupling_label.setText("")
            return
        self.info.show_result(res)
        c = res.coupling
        self.coupling.show_coupling(c)
        self.coupling_label.setText(
            "" if c is None else
            ("Vorschau – " if self.caustic.preview is not None else "") + c.summary())
        if res.warnings:
            self.statusBar().showMessage("Warnung: " + "; ".join(res.warnings), 8000)

    def _update_title(self) -> None:
        name = self.path.name if self.path else "unbenannt"
        title = f" // {self.setup.title}" if self.setup.title else ""
        self.setWindowTitle(f"{APP_NAME} – {name}{title}{' *' if self.dirty else ''}")

    def _on_table_selection(self) -> None:
        idx = self.table.current_index()
        if idx is not None:
            self.caustic.select_component(idx)

    def _on_commit(self, i: int, qty: str, value: float) -> None:
        self.apply_values([(i, qty, value)])

    def apply_values(self, changes: list[tuple[int, str, float]]) -> None:
        """Write (component index, quantity, value) into the setup."""
        for i, qty, value in changes:
            set_value(self.setup, i, qty, value)
        self.table.refresh()
        self._on_model_changed()
        self.statusBar().showMessage(
            "Wert übernommen" if len(changes) == 1 else "Werte übernommen", 3000)

    def optimize_coupling(self) -> None:
        try:
            has_fiber = self.setup.propagate().coupling is not None
        except ValueError as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))
            return
        if not has_fiber:
            QMessageBox.information(
                self, "Kopplung optimieren",
                "Der Aufbau enthält keine Faser. Bitte zuerst eine Faser hinzufügen "
                "(Komponenten → Faser hinzufügen).")
            return
        OptimizeDialog(self).exec()

    # ------------------------------------------------------------- actions
    def add_component(self, kind: str) -> None:
        res = self.setup.propagate() if self.setup.components else None
        z = (res.rows[-1].z + 100.0) if res and res.rows else 100.0
        cls = ELEMENT_TYPES[kind]
        prefix = {"lens": "L", "mirror": "M", "plate": "P", "fiber": "F"}[kind]
        n = sum(1 for c in self.setup.components if c.element.kind == kind) + 1
        self.setup.components.append(Component(f"{prefix}{n}", cls([]), z))
        self.table.refresh()
        self.table.selectRow(len(self.setup.components) - 1)
        self._on_model_changed()

    def remove_component(self) -> None:
        i = self.table.current_index()
        if i is None:
            return
        removed = i + 1
        for c in self.setup.components:
            if c.ref == removed:
                QMessageBox.warning(self, "Entfernen nicht möglich",
                                    f"{c.name} verwendet diese Komponente als Referenz.")
                return
        del self.setup.components[i]
        for c in self.setup.components:
            if c.ref > removed:
                c.ref -= 1
        self.table.refresh()
        self._on_model_changed()

    def move_component(self, step: int) -> None:
        i = self.table.current_index()
        if i is None:
            return
        j = i + step
        comps = self.setup.components
        if not 0 <= j < len(comps):
            return
        comps[i], comps[j] = comps[j], comps[i]
        for c in comps:  # keep references pointing at the same components
            if c.ref == i + 1:
                c.ref = j + 1
            elif c.ref == j + 1:
                c.ref = i + 1
        self.table.refresh()
        self.table.selectRow(j)
        self._on_model_changed()

    def edit_beam(self) -> None:
        dlg = BeamDialog(self.setup.beam, self)
        if dlg.exec() and dlg.result_beam is not None:
            self.setup.beam = dlg.result_beam
            self._on_model_changed()

    def edit_title(self) -> None:
        from PySide6.QtWidgets import QInputDialog

        text, ok = QInputDialog.getText(self, "Titel", "Titel des Setups:", text=self.setup.title)
        if ok:
            self.setup.title = text
            self._on_model_changed()

    # ----------------------------------------------------------------- files
    def _confirm_discard(self) -> bool:
        if not self.dirty:
            return True
        ans = QMessageBox.question(
            self, APP_NAME, "Ungespeicherte Änderungen verwerfen?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
        )
        if ans == QMessageBox.Save:
            return self.save_file()
        return ans == QMessageBox.Discard

    def new_file(self) -> None:
        if self._confirm_discard():
            self.setup, self.path, self.dirty = default_setup(), None, False
            self._reload_all()

    def open_file(self) -> None:
        if not self._confirm_discard():
            return
        fn, _ = QFileDialog.getOpenFileName(self, "Setup öffnen", "", "Setup (*.json)")
        if fn:
            self.load(fn)

    def load(self, fn: str) -> None:
        try:
            self.setup = load_setup(fn)
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.critical(self, "Fehler beim Öffnen", str(exc))
            return
        self.path, self.dirty = Path(fn), False
        self._reload_all()

    def save_file(self) -> bool:
        if self.path is None:
            return self.save_file_as()
        save_setup(self.setup, self.path)
        self.dirty = False
        self._update_title()
        self.statusBar().showMessage(f"Gespeichert: {self.path}", 4000)
        return True

    def save_file_as(self) -> bool:
        fn, _ = QFileDialog.getSaveFileName(self, "Setup speichern", "", "Setup (*.json)")
        if not fn:
            return False
        if not fn.endswith(".json"):
            fn += ".json"
        self.path = Path(fn)
        return self.save_file()

    def export_info(self) -> None:
        fn, _ = QFileDialog.getSaveFileName(self, "Beam-Info exportieren", "", "CSV (*.csv)")
        if fn:
            export_csv((self.caustic.active_setup() or self.setup).propagate(), fn)

    def export_plot(self) -> None:
        fn, _ = QFileDialog.getSaveFileName(
            self, "Kaustik speichern", "", "PNG (*.png);;PDF (*.pdf);;SVG (*.svg)")
        if fn:
            self.caustic.fig.savefig(fn, dpi=200)

    def about(self) -> None:
        QMessageBox.about(
            self, APP_NAME,
            f"<b>{APP_NAME}</b><br>Gaußsche Strahlausbreitung (ABCD-Matrizen, M²)"
            "<br>Linsen, Spiegel (mit AOI), planparallele Platten und"
            " Faserkopplung mit Optimierer.",
        )

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._confirm_discard():
            event.accept()
        else:
            event.ignore()


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    app = QApplication.instance() or QApplication(argv)
    path = argv[1] if len(argv) > 1 else None
    setup = load_setup(path) if path else None
    win = MainWindow(setup, path)
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

"""Save and load setups as JSON, export beam info as CSV."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

from .beam import Beam, BeamAxis
from .coupling import UPPER_BOUND_NOTE, Coupling
from .elements import make_element
from .system import Component, Result, Setup

FORMAT_VERSION = 1


def _num(v: float) -> float | str | None:
    if isinstance(v, float) and math.isnan(v):
        return None
    if isinstance(v, float) and math.isinf(v):
        return "inf" if v > 0 else "-inf"
    return v


def _unnum(v) -> float:
    if v is None:
        return math.nan
    if isinstance(v, str):
        return float(v)
    return float(v)


def setup_to_dict(setup: Setup) -> dict:
    b = setup.beam
    return {
        "format": "beamcaustic",
        "version": FORMAT_VERSION,
        "title": setup.title,
        "beam": {
            "wavelength_nm": b.wavelength_nm,
            "astigmatic": b.astigmatic,
            "x": {"w0": b.x.w0, "z0": b.x.z0, "m2": b.x.m2},
            "y": {"w0": b.y.w0, "z0": b.y.z0, "m2": b.y.m2},
        },
        "components": [
            {
                "name": c.name,
                "type": c.element.kind,
                "distance": c.distance,
                "ref": c.ref,
                "params": [_num(v) for v in c.element.values[: max(
                    c.element.min_params, c.element._given)]],
            }
            for c in setup.components
        ],
    }


def setup_from_dict(data: dict) -> Setup:
    b = data.get("beam", {})
    bx = b.get("x", {})
    by = b.get("y", bx)
    beam = Beam(
        wavelength_nm=float(b.get("wavelength_nm", 1064.0)),
        x=BeamAxis(float(bx.get("w0", 0.15)), float(bx.get("z0", 0.0)), float(bx.get("m2", 1.0))),
        y=BeamAxis(float(by.get("w0", 0.15)), float(by.get("z0", 0.0)), float(by.get("m2", 1.0))),
        astigmatic=bool(b.get("astigmatic", False)),
    )
    comps = []
    for c in data.get("components", []):
        params = [_unnum(v) for v in c.get("params", [])]
        while params and math.isnan(params[-1]):
            params.pop()
        comps.append(
            Component(
                name=str(c["name"]),
                element=make_element(c["type"], params),
                distance=float(c.get("distance", 0.0)),
                ref=int(c.get("ref", 0)),
            )
        )
    return Setup(beam=beam, components=comps, title=str(data.get("title", "")))


def save_setup(setup: Setup, path: str | Path) -> None:
    Path(path).write_text(
        json.dumps(setup_to_dict(setup), indent=2, ensure_ascii=False), encoding="utf-8"
    )


def load_setup(path: str | Path) -> Setup:
    return setup_from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


INFO_HEADER = [
    "Name", "Seite", "z [mm]",
    "w_x [mm]", "w_y [mm]",
    "Divergenz_x [mrad]", "Divergenz_y [mrad]",
    "ROC_x [mm]", "ROC_y [mm]",
    "Taillenposition_x [mm]", "Taillenposition_y [mm]",
    "Taillenradius_x [mm]", "Taillenradius_y [mm]",
    "Rayleighlänge_x [mm]", "Rayleighlänge_y [mm]",
]


def info_table(result: Result) -> list[list[float | str]]:
    table = []
    for r in result.rows:
        table.append([
            r.name, "vor" if r.side == "in" else "nach", r.z,
            r.x.radius, r.y.radius,
            r.x.divergence * 1e3, r.y.divergence * 1e3,
            r.x.roc, r.y.roc,
            r.x.waist_position, r.y.waist_position,
            r.x.waist_radius, r.y.waist_radius,
            r.x.rayleigh_length, r.y.rayleigh_length,
        ])
    return table


COUPLING_HEADER = ["Kopplung", "X", "Y", "Gesamt"]


def coupling_table(c: Coupling) -> list[list[float | str]]:
    """Rows (label, x, y, total) describing the fiber coupling.

    Efficiencies in %, lengths in µm or mm as given in the label. Entries
    without a meaningful total are ``""``."""
    return [
        ["η [%]", c.x.eta * 100, c.y.eta * 100, c.eta * 100],
        ["η Taillengröße [%]", c.x.eta_size * 100, c.y.eta_size * 100, c.eta_size * 100],
        ["η Taillenlage [%]", c.x.eta_pos * 100, c.y.eta_pos * 100, c.eta_pos * 100],
        ["Modenfeldradius MFD/2 [µm]", c.x.wf * 1e3, c.y.wf * 1e3, ""],
        ["Strahlradius an Endfläche [µm]", c.x.w * 1e3, c.y.w * 1e3, ""],
        ["ROC an Endfläche [mm]", c.x.roc, c.y.roc, ""],
        ["Taillenradius [µm]", c.x.w0 * 1e3, c.y.w0 * 1e3, ""],
        ["Taillenabstand (+ = vor Endfläche) [µm]", c.x.dz * 1e3, c.y.dz * 1e3, ""],
    ]


def _csv_value(v) -> str:
    if isinstance(v, str):
        return v
    return "inf" if math.isinf(v) else f"{v:.10g}".replace(".", ",")


def export_csv(result: Result, path: str | Path, delimiter: str = ";") -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=delimiter)
        w.writerow(INFO_HEADER)
        for row in info_table(result):
            w.writerow([_csv_value(v) for v in row])
        c = result.coupling
        if c is not None:
            w.writerow([])
            w.writerow([f"{COUPLING_HEADER[0]} in {c.name} (z = {_csv_value(c.z)} mm)",
                        *COUPLING_HEADER[1:]])
            for row in coupling_table(c):
                w.writerow([_csv_value(v) for v in row])
            if c.upper_bound:
                w.writerow([UPPER_BOUND_NOTE])

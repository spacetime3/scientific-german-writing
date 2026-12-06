"""Check against the reference values of the PM-fiber setup screenshot."""

import math
from pathlib import Path

import numpy as np
import pytest

from beamcaustic.beam import Beam, BeamAxis
from beamcaustic.elements import Lens, Mirror, Plate
from beamcaustic.formatting import parse_params
from beamcaustic.io import load_setup, setup_from_dict, setup_to_dict
from beamcaustic.system import Component, Setup

EXAMPLE = Path(__file__).parent.parent / "examples" / "pm_faser_setup.json"

# name, z, w, divergence [mrad], ROC, waist pos, waist radius, z_R
REFERENCE = [
    ("L1", 505, 0.624801, 1.166, 535.89, 0, 0.1500, 124.891),
    ("L1", 505, 0.624801, -1.333, -468.62, 952.68, 0.1321, 96.817),
    ("L2", 600, 0.498892, -1.315, -379.26, 952.68, 0.1321, 96.817),
    ("L2", 600, 0.498892, -3.311, -150.68, 748.905, 0.0541, 16.240),
    ("L3", 675, 0.252026, -3.253, -77.47, 748.905, 0.0541, 16.240),
    ("L3", 675, 0.252026, -1.993, -126.46, 787.046, 0.0851, 40.190),
    ("P", 1500, 1.51188, 2.114, 715.22, 787.046, 0.0851, 40.190),
    ("P", 1501, 1.513994, 2.114, 716.22, 787.046, 0.0851, 40.190),
]


def rel(expected, digits):
    return pytest.approx(expected, abs=0.5 * 10 ** (-digits))


def test_reference_setup():
    res = load_setup(EXAMPLE).propagate()
    assert len(res.rows) == len(REFERENCE)
    for row, (name, z, w, div, roc, zw, w0, zr) in zip(res.rows, REFERENCE):
        for st in (row.x, row.y):
            assert row.name == name
            assert st.z == rel(z, 6)
            assert st.radius == rel(w, 6)
            assert st.divergence * 1e3 == rel(div, 3)
            assert st.roc == rel(roc, 2)
            assert st.waist_position == rel(zw, 2 if zw != 748.905 and zw != 787.046 else 3)
            assert st.waist_radius == rel(w0, 4)
            assert st.rayleigh_length == rel(zr, 3)


def test_caustic_matches_rows():
    setup = load_setup(EXAMPLE)
    res = setup.propagate()
    z = np.array([r.z for r in res.rows])
    wx, wy = setup.caustic(z, res)
    for r, a, b in zip(res.rows, wx, wy):
        assert a == pytest.approx(r.x.radius, rel=1e-9)
        assert b == pytest.approx(r.y.radius, rel=1e-9)


def test_relative_reference_positions():
    setup = load_setup(EXAMPLE)
    # L2 placed 95 mm after L1
    setup.components[1].distance = 95
    setup.components[1].ref = 1
    assert setup.positions()[1] == 600
    setup.components[0].ref = 2
    with pytest.raises(ValueError):
        setup.positions()


def test_json_roundtrip():
    setup = load_setup(EXAMPLE)
    again = setup_from_dict(setup_to_dict(setup))
    assert setup_to_dict(again) == setup_to_dict(setup)


def test_tilted_plate_brewster():
    n = 1.45
    t = 10.0
    plate = Plate([t, n, math.degrees(math.atan(n))])
    (_, dx, _, _), (_, dy, _, _) = plate.matrices()
    assert dy == pytest.approx(t * math.sqrt(n**2 + 1) / n**2)
    assert dx == pytest.approx(t * math.sqrt(n**2 + 1) / n**4)


def test_mirror_astigmatism():
    m = Mirror([100, 10])
    (_, _, cx, _), (_, _, cy, _) = m.matrices()
    c = math.cos(math.radians(10))
    assert -1 / cx == pytest.approx(50 * c)
    assert -1 / cy == pytest.approx(50 / c)


def test_astigmatic_beam_and_cylinder_lens():
    beam = Beam(1064, BeamAxis(0.5, 0, 1.0), BeamAxis(0.3, -50, 1.2), astigmatic=True)
    setup = Setup(beam, [Component("C", Lens([100, math.inf]), 200)])
    row = setup.propagate().rows[1]
    assert row.x.waist_position != pytest.approx(row.y.waist_position)
    assert row.y.roc == pytest.approx(200 + 50 + (math.pi * 0.09 / (1.2 * 1064e-6)) ** 2 / 250)


def test_parse_params_german_comma():
    assert parse_params("1 / 1,45 / 0") == [1.0, 1.45, 0.0]

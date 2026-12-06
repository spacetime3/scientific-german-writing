"""Fiber element, coupling efficiency and coupling optimiser."""

import math
from pathlib import Path

import numpy as np
import pytest

from beamcaustic.beam import NM_TO_MM, Beam, BeamAxis
from beamcaustic.cli import main as cli_main
from beamcaustic.elements import Fiber, Lens
from beamcaustic.io import load_setup, setup_from_dict, setup_to_dict
from beamcaustic.optimize import Variable, optimize_coupling
from beamcaustic.system import Component, Setup

EXAMPLE = Path(__file__).parent.parent / "examples" / "pm_faser_kopplung.json"
LAM = 1064.0
LAM_MM = LAM * NM_TO_MM


def waist_on_fiber(w0_mm: float, mfd_um: float, dz: float = 0.0, m2: float = 1.0) -> Setup:
    """Beam with waist w0 at z = 0, fiber at z = dz (no optics in between)."""
    beam = Beam(LAM, BeamAxis(w0_mm, 0.0, m2))
    return Setup(beam, [Component("F", Fiber([mfd_um]), dz)])


def test_fiber_element():
    f = Fiber([5.0])
    assert f.mode_radii() == (pytest.approx(2.5e-3), pytest.approx(2.5e-3))
    assert Fiber([5.0, 6.0]).mode_radii()[1] == pytest.approx(3e-3)
    assert f.matrices() == ((1, 0, 0, 1), (1, 0, 0, 1))
    with pytest.raises(ValueError):
        Fiber([0.0])
    with pytest.raises(ValueError):
        Fiber([5.0, -1.0])


def test_perfect_match_gives_one():
    c = waist_on_fiber(3.3e-3 / 2, 3.3).propagate().coupling
    assert c.eta == pytest.approx(1.0, abs=1e-12)
    assert c.eta_size == pytest.approx(1.0, abs=1e-12)
    assert c.eta_pos == pytest.approx(1.0, abs=1e-12)
    assert not c.upper_bound


def test_perfect_match_behind_lens():
    """Lens focus exactly on the fiber face with the right waist size."""
    setup = Setup(Beam(LAM, BeamAxis(0.5, 0.0)), [Component("L", Lens([100]), 150)])
    out = setup.propagate().rows[-1].x
    setup.components.append(
        Component("F", Fiber([2e3 * out.waist_radius]), out.waist_position))
    assert setup.propagate().coupling.eta == pytest.approx(1.0, abs=1e-10)


@pytest.mark.parametrize("ratio", [0.5, 0.8, 1.25, 3.0])
def test_waist_size_mismatch(ratio):
    wf = 2.5e-3
    c = waist_on_fiber(ratio * wf, 2e3 * wf).propagate().coupling
    expected = (2.0 / (ratio + 1.0 / ratio)) ** 2  # both axes
    assert c.eta == pytest.approx(expected, rel=1e-12)
    assert c.eta_size == pytest.approx(expected, rel=1e-12)
    assert c.eta_pos == pytest.approx(1.0, rel=1e-12)


@pytest.mark.parametrize("dz", [-0.05, 0.01, 0.02, 0.2])
def test_waist_position_mismatch(dz):
    wf = 2.5e-3
    c = waist_on_fiber(wf, 2e3 * wf, dz=dz).propagate().coupling
    zr = math.pi * wf**2 / LAM_MM
    expected = 1.0 / (1.0 + (dz / (2 * zr)) ** 2)  # 4/(4 + (lam dz / (pi wf^2))^2)
    assert c.eta == pytest.approx(expected, rel=1e-10)
    assert c.eta_pos == pytest.approx(expected, rel=1e-10)
    assert c.eta_size == pytest.approx(1.0, rel=1e-12)


def test_size_and_position_factors_multiply():
    """General case: overlap formula (w, R) equals eta_size * eta_pos."""
    beam = Beam(LAM, BeamAxis(0.4, -30.0, 1.0), BeamAxis(0.3, 10.0, 1.3), astigmatic=True)
    setup = Setup(beam, [Component("L", Lens([60, 80]), 100),
                         Component("F", Fiber([6.0, 7.5]), 175)])
    c = setup.propagate().coupling
    for a in (c.x, c.y):
        assert a.eta == pytest.approx(a.eta_size * a.eta_pos, rel=1e-10)
        assert 0 < a.eta < 1
    assert c.eta == pytest.approx(c.x.eta * c.y.eta)
    assert c.upper_bound  # M^2_y = 1.3


def test_fiber_ends_beam_path():
    setup = Setup(Beam(LAM, BeamAxis(0.5, 0.0)),
                  [Component("F", Fiber([5.0]), 100), Component("L", Lens([50]), 200)])
    res = setup.propagate()
    assert [r.name for r in res.rows] == ["F"]
    assert res.end_z == 100
    assert any("hinter der Faser" in w for w in res.warnings)
    wx, wy = setup.caustic(np.array([50.0, 100.0, 150.0]), res)
    assert np.isfinite(wx[:2]).all() and np.isnan(wx[2])


def test_upper_bound_flag_for_m2():
    c = waist_on_fiber(2.5e-3, 5.0, m2=1.2).propagate().coupling
    assert c.upper_bound
    assert c.eta == pytest.approx(1.0)  # matched embedded Gaussian: best case
    assert "Obergrenze" in c.summary()


def test_optimizer_recovers_known_solution():
    """Lens at 150 mm with f = 100 mm images the waist onto the fiber exactly."""
    setup = Setup(Beam(LAM, BeamAxis(0.5, 0.0)), [Component("L", Lens([100]), 150)])
    out = setup.propagate().rows[-1].x
    setup.components.append(
        Component("F", Fiber([2e3 * out.waist_radius]), out.waist_position))
    setup.components[0].distance = 120.0  # detune
    setup.components[0].element = Lens([80.0])
    assert setup.propagate().coupling.eta < 0.5

    res = optimize_coupling(setup, [Variable(0, "distance", 50, 300),
                                    Variable(0, "p0", 50, 200)])
    assert res.eta == pytest.approx(1.0, abs=1e-8)
    assert res.values[0] == pytest.approx(150.0, abs=1e-3)
    assert res.values[1] == pytest.approx(100.0, abs=1e-3)
    assert res.eta_start < 0.5
    # the original setup is untouched, the result is a separate copy
    assert setup.components[0].distance == 120.0
    assert res.setup.components[0].distance == pytest.approx(150.0, abs=1e-3)


def test_optimizer_fiber_position_only():
    setup = waist_on_fiber(2.5e-3, 5.0, dz=0.3)
    res = optimize_coupling(setup, [Variable(0, "distance", -1.0, 1.0)])
    assert res.values[0] == pytest.approx(0.0, abs=1e-6)
    assert res.eta == pytest.approx(1.0, abs=1e-10)


def test_optimizer_errors():
    with pytest.raises(ValueError):
        Variable(0, "distance", 5, 1)
    no_fiber = Setup(Beam(LAM, BeamAxis(0.5, 0.0)), [Component("L", Lens([100]), 150)])
    with pytest.raises(ValueError):
        optimize_coupling(no_fiber, [Variable(0, "distance", 100, 200)])
    with pytest.raises(ValueError):
        optimize_coupling(waist_on_fiber(2.5e-3, 5.0), [])


def test_json_roundtrip_with_fiber(tmp_path):
    setup = load_setup(EXAMPLE)
    assert isinstance(setup.components[-1].element, Fiber)
    setup.components[-1].element = Fiber([3.3, 4.1])
    again = setup_from_dict(setup_to_dict(setup))
    assert setup_to_dict(again) == setup_to_dict(setup)
    assert again.components[-1].element.values == [3.3, 4.1]
    assert again.propagate().coupling.eta == pytest.approx(setup.propagate().coupling.eta)


def test_example_and_cli(tmp_path, capsys):
    res = load_setup(EXAMPLE).propagate()
    assert res.coupling is not None and res.coupling.name == "Faser"
    assert 0.5 < res.coupling.eta < 1.0
    assert cli_main(["table", str(EXAMPLE)]) == 0
    out = capsys.readouterr().out
    assert "Faserkopplung in Faser" in out and "Obergrenze" in out
    csv_path = tmp_path / "info.csv"
    assert cli_main(["csv", str(EXAMPLE), "-o", str(csv_path)]) == 0
    assert "Taillengröße" in csv_path.read_text(encoding="utf-8")
    png = tmp_path / "k.png"
    assert cli_main(["plot", str(EXAMPLE), "-o", str(png)]) == 0
    assert png.stat().st_size > 10000

"""Plot helpers shared by the GUI and the command line: fiber marker,
target mode field and a zoom on the fiber end face."""

from __future__ import annotations

import math

import numpy as np

from .coupling import target_radius
from .formatting import fmt_fixed
from .system import Result, Setup

FIBER_COLOR = "#8e24aa"
TARGET_COLOR = "#c2185b"


def coupling_title(res: Result) -> str:
    c = res.coupling
    if c is None:
        return ""
    s = f"η = {fmt_fixed(c.eta * 100, 1)} %"
    return s + " (Obergrenze, M² > 1)" if c.upper_bound else s


def _target_curves(setup: Setup, res: Result):
    """Yield (axis, z_face, wf, lam_eff) for the target mode (y only if it differs)."""
    c = res.coupling
    yield "x", c.z, c.x.wf, c.x.lam_eff
    if not (math.isclose(c.x.wf, c.y.wf) and math.isclose(c.x.lam_eff, c.y.lam_eff)):
        yield "y", c.z, c.y.wf, c.y.lam_eff


def setup_axes(fig, with_zoom: bool):
    """Create the main axes and, if requested, a zoom axes to its right."""
    fig.clear()
    if not with_zoom:
        return fig.add_subplot(111), None
    gs = fig.add_gridspec(1, 2, width_ratios=[3.3, 1.0])
    return fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[0, 1])


def label_offsets(positions: list[float], span: float) -> list[int]:
    """Stagger level (0, 1, 2, ...) for component labels that are close together."""
    order = sorted(range(len(positions)), key=lambda i: positions[i])
    result = [0] * len(positions)
    last_z, level = -math.inf, 0
    for i in order:
        level = level + 1 if positions[i] - last_z < 0.04 * span else 0
        result[i] = level
        last_z = positions[i]
    return result


def draw_fiber(ax, setup: Setup, res: Result, z0: float, zoom_ax=None) -> None:
    """Draw the target mode field in front of the fiber and an optional zoom.

    Call after the beam has been plotted and the y limits are set; the target
    curve is clipped to the current limits so it does not rescale the plot."""
    c = res.coupling
    if c is None:
        return
    ylim = ax.get_ylim()
    z_prev = max([r.z for r in res.rows[:-1]] + [z0])
    z = np.linspace(z_prev, c.z, 600)
    for k, (axis, zf, wf, lam) in enumerate(_target_curves(setup, res)):
        wt = target_radius(z, zf, wf, lam)
        label = "Ziel-Modenfeld" + (f" {axis}" if axis == "y" else "")
        ls = "--" if axis == "x" else ":"
        ax.plot(z, wt, color=TARGET_COLOR, lw=1.1, ls=ls, label=label)
        ax.plot(z, -wt, color=TARGET_COLOR, lw=1.1, ls=ls)
    ax.set_ylim(ylim)
    if zoom_ax is not None:
        _draw_zoom(zoom_ax, setup, res, z_prev)


def _draw_zoom(ins, setup: Setup, res: Result, z_prev: float) -> None:
    c = res.coupling
    z_eff = max(math.pi * (a.w0**2 + a.wf**2) / a.lam_eff for a in (c.x, c.y))
    length = max(4.0 * z_eff, 1.6 * max(abs(c.x.dz), abs(c.y.dz)))
    length = min(length, max(c.z - z_prev, 1e-6))
    zz = np.linspace(c.z - length, c.z, 400)
    wx, wy = setup.caustic(zz, res)
    rel = zz - c.z
    ins.plot(rel, wx * 1e3, color="#1a9e1a", lw=1.2)
    ins.plot(rel, -wx * 1e3, color="#1a9e1a", lw=1.2)
    if not np.allclose(wx, wy, equal_nan=True):
        ins.plot(rel, wy * 1e3, color="#1f5fbf", lw=1.0, ls="--")
        ins.plot(rel, -wy * 1e3, color="#1f5fbf", lw=1.0, ls="--")
    wt_max = 0.0
    for axis, zf, wf, lam in _target_curves(setup, res):
        wt = target_radius(zz, zf, wf, lam) * 1e3
        wt_max = max(wt_max, float(wt.max()))
        ls = "--" if axis == "x" else ":"
        ins.plot(rel, wt, color=TARGET_COLOR, lw=1.0, ls=ls)
        ins.plot(rel, -wt, color=TARGET_COLOR, lw=1.0, ls=ls)
    ins.axvline(0.0, color=FIBER_COLOR, lw=2)
    ymax = 1.15 * max(np.nanmax(np.maximum(wx, wy)) * 1e3, wt_max)
    ins.set_xlim(rel[0], length * 0.08)
    ins.set_ylim(-ymax, ymax)
    ins.set_title(f"Endfläche {c.name}", fontsize=8)
    ins.set_xlabel("z − z_Faser [mm]", fontsize=8)
    ins.set_ylabel("w [µm]", fontsize=8, labelpad=0)
    ins.yaxis.set_label_position("right")
    ins.yaxis.tick_right()
    ins.tick_params(labelsize=7)
    ins.grid(True, color="#dddddd", lw=0.6)

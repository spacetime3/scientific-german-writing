"""Command line entry point.

    beamcaustic [setup.json]              start the GUI
    beamcaustic table setup.json          print the beam info table
    beamcaustic plot setup.json -o k.png  save the caustic plot
    beamcaustic csv setup.json -o i.csv   export the beam info as CSV
"""

from __future__ import annotations

import argparse
import sys

from .formatting import fmt_fixed, fmt_number
from .coupling import UPPER_BOUND_NOTE
from .io import coupling_table, export_csv, load_setup


def print_table(path: str) -> None:
    setup = load_setup(path)
    res = setup.propagate()
    head = f"{'Name':<8}{'Seite':<6}{'z [mm]':>10}{'w [mm]':>12}{'Div [mrad]':>12}" \
           f"{'ROC [mm]':>12}{'z0 [mm]':>11}{'w0 [mm]':>10}{'zR [mm]':>10}"
    for axis in ("x", "y") if setup.beam.astigmatic else ("x",):
        if setup.beam.astigmatic:
            print(f"--- Achse {axis.upper()} ---")
        print(head)
        for r in res.rows:
            s = getattr(r, axis)
            print(f"{r.name:<8}{('vor' if r.side == 'in' else 'nach'):<6}"
                  f"{fmt_number(r.z, 9):>10}{fmt_fixed(s.radius, 6):>12}"
                  f"{fmt_fixed(s.divergence * 1e3, 3):>12}{fmt_fixed(s.roc, 2):>12}"
                  f"{fmt_fixed(s.waist_position, 3):>11}{fmt_fixed(s.waist_radius, 4):>10}"
                  f"{fmt_fixed(s.rayleigh_length, 3):>10}")
    c = res.coupling
    if c is not None:
        print(f"\n--- Faserkopplung in {c.name} (z = {fmt_number(c.z, 9)} mm) ---")
        print(f"{'':<40}{'X':>12}{'Y':>12}{'Gesamt':>12}")
        for label, *vals in coupling_table(c):
            digits = 2 if label.startswith("ROC") else 3
            cells = "".join(
                f"{(fmt_fixed(v, digits) if not isinstance(v, str) else v):>12}"
                for v in vals)
            print(f"{label:<40}{cells}")
        if c.upper_bound:
            print(UPPER_BOUND_NOTE)
    for w in res.warnings:
        print("Warnung:", w, file=sys.stderr)


def save_plot(path: str, out: str) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    from .elements import Fiber
    from .plotting import (FIBER_COLOR, coupling_title, draw_fiber,
                           label_offsets, setup_axes)

    setup = load_setup(path)
    res = setup.propagate()
    z0, z1 = setup.z_extent(res)
    z = np.linspace(z0, z1, 2000)
    wx, wy = setup.caustic(z, res)
    fiber = res.coupling is not None
    fig = plt.figure(figsize=(11 if fiber else 9, 4.5), layout="constrained")
    ax, zoom_ax = setup_axes(fig, fiber)
    ax.plot(z, wx, "g", z, -wx, "g")
    if setup.beam.astigmatic or not np.allclose(wx, wy, equal_nan=True):
        ax.plot(z, wy, "b--", z, -wy, "b--")
    ax.axhline(0, color="k", lw=0.8, ls="-.")
    wmax = float(np.nanmax(np.maximum(wx, wy)))
    levels = label_offsets(res.positions, z1 - z0)
    for i, c in enumerate(setup.components):
        p = res.positions[i]
        is_fiber = isinstance(c.element, Fiber)
        ax.axvline(p, color=FIBER_COLOR if is_fiber else "k", lw=2.5 if is_fiber else 1.0)
        ax.annotate(c.name, (p, -wmax * (0.85 - 0.13 * levels[i])), xytext=(2, 0),
                    textcoords="offset points")
    ax.set_ylim(-wmax * 1.15, wmax * 1.15)
    draw_fiber(ax, setup, res, z0, zoom_ax)
    ax.set_xlim(z0, z1)
    ax.set_xlabel("z [mm]")
    ax.set_ylabel("w [mm]")
    ax.set_title("   ".join(t for t in (setup.title, coupling_title(res)) if t))
    ax.grid(True, color="#dddddd")
    fig.savefig(out, dpi=200)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] not in {"table", "plot", "csv", "gui"}:
        from .gui import main as gui_main

        return gui_main(["beamcaustic", *argv])
    p = argparse.ArgumentParser(prog="beamcaustic")
    sub = p.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gui")
    g.add_argument("setup", nargs="?")
    t = sub.add_parser("table")
    t.add_argument("setup")
    for name in ("plot", "csv"):
        s = sub.add_parser(name)
        s.add_argument("setup")
        s.add_argument("-o", "--output", required=True)
    a = p.parse_args(argv)
    if a.cmd == "gui":
        from .gui import main as gui_main

        return gui_main(["beamcaustic", *([a.setup] if a.setup else [])])
    if a.cmd == "table":
        print_table(a.setup)
    elif a.cmd == "plot":
        save_plot(a.setup, a.output)
    else:
        export_csv(load_setup(a.setup).propagate(), a.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

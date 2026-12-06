"""Optical setup: initial beam plus an ordered list of components.

Propagation uses the complex beam parameter q separately for x and y.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .beam import Beam, BeamState, apply_abcd, beam_radius, NM_TO_MM
from .coupling import Coupling, axis_coupling
from .elements import Element, Fiber


@dataclass
class Component:
    name: str
    element: Element
    distance: float  # [mm], absolute if ref == 0
    ref: int = 0  # 1-based index of the reference component, 0 = origin


@dataclass
class InfoRow:
    """Beam data at one plane: in front of (side='in') or behind an element."""

    name: str
    index: int  # 0-based component index
    side: str  # "in" or "out"
    x: BeamState
    y: BeamState

    @property
    def z(self) -> float:
        return self.x.z


@dataclass
class Segment:
    """Part of the beam path used for the caustic plot."""

    z_start: float
    z_end: float
    qx: complex
    qy: complex
    element: Element | None = None  # None = free space


@dataclass
class Result:
    rows: list[InfoRow]
    segments: list[Segment]
    positions: list[float]  # absolute z of each component (table order)
    order: list[int]  # propagation order (component indices)
    warnings: list[str] = field(default_factory=list)
    coupling: Coupling | None = None  # set if the path ends at a fiber
    end_z: float = math.inf  # end of the beam path (fiber end face)


@dataclass
class Setup:
    beam: Beam = field(default_factory=Beam)
    components: list[Component] = field(default_factory=list)
    title: str = ""

    # ------------------------------------------------------------ positions
    def positions(self) -> list[float]:
        pos: list[float | None] = [None] * len(self.components)

        def resolve(i: int, stack: tuple[int, ...]) -> float:
            if pos[i] is not None:
                return pos[i]  # type: ignore[return-value]
            comp = self.components[i]
            if comp.ref == 0:
                value = comp.distance
            else:
                r = comp.ref - 1
                if not 0 <= r < len(self.components) or r == i:
                    raise ValueError(f"{comp.name}: ungültige Referenz {comp.ref}")
                if r in stack:
                    raise ValueError(f"{comp.name}: zirkuläre Referenz")
                value = resolve(r, stack + (i,)) + comp.distance
            pos[i] = value
            return value

        return [resolve(i, ()) for i in range(len(self.components))]

    # ---------------------------------------------------------- propagation
    def propagate(self) -> Result:
        lam = self.beam.wavelength_nm
        bx, by = self.beam.axis("x"), self.beam.axis("y")
        positions = self.positions()
        order = sorted(range(len(self.components)), key=lambda i: positions[i])
        warnings: list[str] = []

        z = min([0.0] + positions)
        qx, qy = bx.q_at(z, lam), by.q_at(z, lam)
        rows: list[InfoRow] = []
        segments: list[Segment] = []
        coupling: Coupling | None = None

        def state(zz: float, q1: complex, q2: complex) -> tuple[BeamState, BeamState]:
            return BeamState(zz, q1, lam, bx.m2), BeamState(zz, q2, lam, by.m2)

        for i in order:
            comp = self.components[i]
            p = positions[i]
            if coupling is not None:
                warnings.append(
                    f"{comp.name} liegt hinter der Faser {coupling.name} und wird ignoriert"
                )
                continue
            if p < z - 1e-9:
                warnings.append(
                    f"{comp.name} (z={p:g} mm) überlappt mit dem vorherigen Element"
                )
            d = p - z
            if d > 0:
                segments.append(Segment(z, p, qx, qy))
                qx, qy = qx + d, qy + d
            z = max(z, p)
            sx, sy = state(z, qx, qy)
            rows.append(InfoRow(comp.name, i, "in", sx, sy))
            if isinstance(comp.element, Fiber):
                wfx, wfy = comp.element.mode_radii()
                coupling = Coupling(comp.name, i, z, axis_coupling(sx, wfx),
                                    axis_coupling(sy, wfy))
                continue

            mx, my = comp.element.matrices()
            length = comp.element.length()
            if length > 0:
                segments.append(Segment(z, z + length, qx, qy, comp.element))
            qx, qy = apply_abcd(qx, mx), apply_abcd(qy, my)
            z += length
            sx, sy = state(z, qx, qy)
            rows.append(InfoRow(comp.name, i, "out", sx, sy))

        if coupling is not None:  # the beam path ends at the fiber face
            return Result(rows, segments, positions, order, warnings, coupling, z)
        # trailing free-space segment, open ended
        segments.append(Segment(z, math.inf, qx, qy))
        return Result(rows, segments, positions, order, warnings)

    # -------------------------------------------------------------- caustic
    def caustic(
        self, z: np.ndarray, result: Result | None = None
    ) -> tuple[np.ndarray, np.ndarray]:
        """Beam radii w_x(z), w_y(z) in mm for an array of z positions."""
        res = result or self.propagate()
        lam = self.beam.wavelength_nm * NM_TO_MM
        lx = lam * self.beam.axis("x").m2
        ly = lam * self.beam.axis("y").m2
        bx, by = self.beam.axis("x"), self.beam.axis("y")
        wx = np.empty_like(z, dtype=float)
        wy = np.empty_like(z, dtype=float)
        z_first = res.segments[0].z_start if res.segments else res.end_z

        for k, zz in enumerate(z):
            if zz > res.end_z + 1e-9:
                wx[k] = wy[k] = math.nan  # behind the fiber face
                continue
            if zz < z_first or not res.segments:  # before the first plane: initial beam
                qx = bx.q_at(zz, self.beam.wavelength_nm)
                qy = by.q_at(zz, self.beam.wavelength_nm)
            else:
                seg = next(
                    (s for s in res.segments if s.z_start <= zz <= s.z_end),
                    res.segments[-1],
                )
                s = zz - seg.z_start
                if seg.element is None:
                    qx, qy = seg.qx + s, seg.qy + s
                else:
                    mx, my = seg.element.matrices_partial(s)
                    qx, qy = apply_abcd(seg.qx, mx), apply_abcd(seg.qy, my)
            wx[k] = beam_radius(qx, lx)
            wy[k] = beam_radius(qy, ly)
        return wx, wy

    def z_extent(self, result: Result | None = None) -> tuple[float, float]:
        res = result or self.propagate()
        if not res.rows:
            return 0.0, 1000.0
        z_end = res.rows[-1].z
        z_start = min(0.0, res.rows[0].z)
        span = z_end - z_start
        return z_start, z_end + max(span * 0.01, 1.0)

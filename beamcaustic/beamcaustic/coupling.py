"""Fiber coupling efficiency from the overlap of the beam with the fiber mode.

At the fiber end face the fiber mode is a Gaussian with radius w_f = MFD/2
and a plane wavefront. For one transverse axis the power overlap with a
Gaussian beam of radius w and wavefront radius R is

    eta = 2 / sqrt((w/w_f + w_f/w)^2 + (pi * w * w_f / (lambda * R))^2)

and eta = eta_x * eta_y. Written with the beam waist w0 and its distance dz
from the end face the same value splits exactly into two factors:

    eta = eta_size * eta_pos
    eta_size = 2 / (w0/w_f + w_f/w0)                       wrong waist size
    eta_pos  = 1 / sqrt(1 + (lambda*dz / (pi*(w0^2 + w_f^2)))^2)   wrong waist position

lambda is the effective wavelength M^2 * lambda of the embedded Gaussian
beam, i.e. the same one used for the propagation. For M^2 = 1 this is the
exact overlap; for M^2 > 1 it is only an upper bound, because the real beam
contains higher-order modes that do not couple into the single-mode fiber.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .beam import BeamState


@dataclass(frozen=True)
class AxisCoupling:
    """Coupling result for one transverse axis."""

    w: float  # beam radius at the end face [mm]
    roc: float  # wavefront radius of curvature at the end face [mm]
    w0: float  # beam waist radius [mm]
    dz: float  # end face minus waist position [mm] (> 0: waist in front of the face)
    wf: float  # fiber mode radius MFD/2 [mm]
    lam_eff: float  # effective wavelength M^2 * lambda [mm]
    m2: float

    @property
    def eta(self) -> float:
        """Overlap formula with w and R at the end face."""
        r = self.w / self.wf + self.wf / self.w
        phase = 0.0 if math.isinf(self.roc) else (
            math.pi * self.w * self.wf / (self.lam_eff * self.roc))
        return 2.0 / math.sqrt(r * r + phase * phase)

    @property
    def eta_size(self) -> float:
        """Factor for the waist size mismatch (waist assumed at the face)."""
        return 2.0 / (self.w0 / self.wf + self.wf / self.w0)

    @property
    def eta_pos(self) -> float:
        """Factor for the waist position mismatch."""
        z_eff = math.pi * (self.w0**2 + self.wf**2) / self.lam_eff
        return 1.0 / math.sqrt(1.0 + (self.dz / z_eff) ** 2)


@dataclass(frozen=True)
class Coupling:
    """Coupling into the fiber at its end face (both axes)."""

    name: str
    index: int  # component index of the fiber
    z: float
    x: AxisCoupling
    y: AxisCoupling

    @property
    def eta(self) -> float:
        return self.x.eta * self.y.eta

    @property
    def eta_size(self) -> float:
        return self.x.eta_size * self.y.eta_size

    @property
    def eta_pos(self) -> float:
        return self.x.eta_pos * self.y.eta_pos

    @property
    def upper_bound(self) -> bool:
        """True if M^2 > 1: the value is only an upper bound."""
        return max(self.x.m2, self.y.m2) > 1.0 + 1e-12

    def summary(self) -> str:
        """Short German one-line summary, e.g. for the status bar."""
        from .formatting import fmt_fixed

        s = (f"Kopplung {self.name}: η = {fmt_fixed(self.eta * 100, 1)} %"
             f"  (Taillengröße {fmt_fixed(self.eta_size * 100, 1)} %,"
             f" Taillenlage {fmt_fixed(self.eta_pos * 100, 1)} %)")
        if self.upper_bound:
            s += "  – Obergrenze, da M² > 1"
        return s


UPPER_BOUND_NOTE = (
    "Hinweis: M² > 1. Der Wert ist eine Obergrenze (Näherung eines "
    "eingebetteten Gaußstrahls mit λ_eff = M²·λ); Anteile höherer Moden "
    "koppeln nicht in die Singlemode-Faser."
)


def axis_coupling(state: BeamState, wf: float) -> AxisCoupling:
    return AxisCoupling(
        w=state.radius,
        roc=state.roc,
        w0=state.waist_radius,
        dz=state.q.real,
        wf=wf,
        lam_eff=state.lam_eff,
        m2=state.m2,
    )


def target_radius(z, z_face: float, wf: float, lam_eff: float):
    """Radius of the perfectly matched fiber mode, propagated from the face."""
    import numpy as np

    zr = math.pi * wf**2 / lam_eff
    return wf * np.sqrt(1.0 + ((np.asarray(z) - z_face) / zr) ** 2)

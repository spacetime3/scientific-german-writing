"""Gaussian beam description with the complex beam parameter q.

Units: lengths in mm, wavelength given in nm and converted internally.
A real beam with beam quality M^2 is treated as an embedded Gaussian beam
whose effective wavelength is M^2 * lambda.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

NM_TO_MM = 1e-6


@dataclass
class BeamAxis:
    """Initial beam in one transverse axis."""

    w0: float = 0.15  # waist radius [mm]
    z0: float = 0.0  # waist position [mm]
    m2: float = 1.0  # beam quality factor

    def q_at(self, z: float, wavelength_nm: float) -> complex:
        zr = rayleigh_length(self.w0, wavelength_nm, self.m2)
        return complex(z - self.z0, zr)


@dataclass
class Beam:
    """Initial beam definition (possibly astigmatic)."""

    wavelength_nm: float = 1064.0
    x: BeamAxis = None  # type: ignore[assignment]
    y: BeamAxis = None  # type: ignore[assignment]
    astigmatic: bool = False

    def __post_init__(self) -> None:
        if self.x is None:
            self.x = BeamAxis()
        if self.y is None:
            self.y = BeamAxis(self.x.w0, self.x.z0, self.x.m2)

    def axis(self, name: str) -> BeamAxis:
        if name == "x" or not self.astigmatic:
            return self.x
        return self.y


def rayleigh_length(w0: float, wavelength_nm: float, m2: float = 1.0) -> float:
    return math.pi * w0**2 / (m2 * wavelength_nm * NM_TO_MM)


@dataclass(frozen=True)
class BeamState:
    """Beam properties derived from q at one plane (one axis)."""

    z: float
    q: complex
    wavelength_nm: float
    m2: float

    @property
    def lam_eff(self) -> float:
        return self.m2 * self.wavelength_nm * NM_TO_MM

    @property
    def radius(self) -> float:
        """1/e^2 beam radius w [mm]."""
        inv = 1.0 / self.q
        return math.sqrt(-self.lam_eff / (math.pi * inv.imag))

    @property
    def roc(self) -> float:
        """Wavefront radius of curvature [mm] (inf at the waist)."""
        inv_r = (1.0 / self.q).real
        return math.inf if abs(inv_r) < 1e-15 else 1.0 / inv_r

    @property
    def divergence(self) -> float:
        """Local divergence half angle dw/dz [rad]; negative = converging."""
        inv_r = (1.0 / self.q).real
        return self.radius * inv_r

    @property
    def rayleigh_length(self) -> float:
        return self.q.imag

    @property
    def waist_position(self) -> float:
        return self.z - self.q.real

    @property
    def waist_radius(self) -> float:
        return math.sqrt(self.lam_eff * self.q.imag / math.pi)

    @property
    def far_field_divergence(self) -> float:
        """Far-field half angle theta = w0 / zR [rad]."""
        return self.waist_radius / self.rayleigh_length


def apply_abcd(q: complex, m: tuple[float, float, float, float]) -> complex:
    a, b, c, d = m
    return (a * q + b) / (c * q + d)


def beam_radius(q: complex, lam_eff_mm: float) -> float:
    return math.sqrt(-lam_eff_mm / (math.pi * (1.0 / q).imag))

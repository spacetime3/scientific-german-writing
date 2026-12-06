"""Optical elements described by ABCD matrices for the x (tangential) and
y (sagittal) axis.

Every element has a list of numeric parameters so that the GUI can show and
edit them as text like ``"250"`` or ``"1 / 1.45 / 0"``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import ClassVar

Matrix = tuple[float, float, float, float]
IDENTITY: Matrix = (1.0, 0.0, 0.0, 1.0)


def thin_lens(f: float) -> Matrix:
    if f == 0 or math.isinf(f):
        return IDENTITY
    return (1.0, 0.0, -1.0 / f, 1.0)


def free_space(d: float) -> Matrix:
    return (1.0, d, 0.0, 1.0)


@dataclass
class Element:
    """Base class. Subclasses define ``kind``, ``param_spec`` and matrices."""

    kind: ClassVar[str] = "element"
    label: ClassVar[str] = "Element"
    param_spec: ClassVar[tuple[tuple[str, float], ...]] = ()
    min_params: ClassVar[int] = 0

    values: list[float] = field(default_factory=list)

    def __post_init__(self) -> None:
        defaults = [d for _, d in self.param_spec]
        vals = list(self.values) or defaults[: self.min_params]
        if len(vals) < self.min_params:
            raise ValueError(
                f"{self.label}: mindestens {self.min_params} Parameter nötig"
            )
        if len(vals) > len(defaults):
            raise ValueError(f"{self.label}: höchstens {len(defaults)} Parameter")
        self.values = vals + defaults[len(vals):]
        self._given = len(vals)
        self.validate()

    def validate(self) -> None:
        pass

    @classmethod
    def param_description(cls) -> str:
        names = [n for n, _ in cls.param_spec]
        req = " / ".join(names[: cls.min_params])
        opt = " / ".join(names[cls.min_params:])
        return f"{req} (/ {opt})" if opt else req

    def param_text(self) -> str:
        from .formatting import fmt_number

        n = max(self.min_params, self._given)
        return " / ".join(fmt_number(v) for v in self.values[:n])

    def length(self) -> float:
        """Extent of the element along z [mm]."""
        return 0.0

    def matrices(self) -> tuple[Matrix, Matrix]:
        raise NotImplementedError

    def matrices_partial(self, s: float) -> tuple[Matrix, Matrix]:
        """Matrices from the entrance to a point ``s`` mm inside the element."""
        return IDENTITY, IDENTITY


@dataclass
class Lens(Element):
    kind: ClassVar[str] = "lens"
    label: ClassVar[str] = "Linse"
    param_spec: ClassVar = (("Brennweite [mm]", 100.0), ("fy [mm]", math.nan))
    min_params: ClassVar[int] = 1

    def validate(self) -> None:
        if self.values[0] == 0:
            raise ValueError("Brennweite darf nicht 0 sein")

    @property
    def fx(self) -> float:
        return self.values[0]

    @property
    def fy(self) -> float:
        fy = self.values[1]
        return self.fx if math.isnan(fy) else fy

    def matrices(self) -> tuple[Matrix, Matrix]:
        return thin_lens(self.fx), thin_lens(self.fy)


@dataclass
class Mirror(Element):
    """Curved mirror, unfolded. x = tangential plane, y = sagittal plane."""

    kind: ClassVar[str] = "mirror"
    label: ClassVar[str] = "Spiegel"
    param_spec: ClassVar = (("ROC [mm]", 0.0), ("AOI [°]", 0.0))
    min_params: ClassVar[int] = 1

    def matrices(self) -> tuple[Matrix, Matrix]:
        roc, aoi = self.values
        if roc == 0 or math.isinf(roc):
            return IDENTITY, IDENTITY
        c = math.cos(math.radians(aoi))
        return thin_lens(roc * c / 2.0), thin_lens(roc / (2.0 * c))


@dataclass
class Plate(Element):
    """Plane-parallel plate of thickness t, index n, tilted by AOI.

    The plate acts as a reduced free-space distance. For a tilted plate the
    reduced distance differs between the tangential (x) and sagittal (y) plane
    (Kogelnik et al., Appl. Opt. 11, 1972)."""

    kind: ClassVar[str] = "plate"
    label: ClassVar[str] = "Platte"
    param_spec: ClassVar = (("Länge [mm]", 1.0), ("Brechzahl", 1.5), ("AOI [°]", 0.0))
    min_params: ClassVar[int] = 1

    def validate(self) -> None:
        t, n, aoi = self.values
        if t < 0:
            raise ValueError("Länge muss >= 0 sein")
        if n < 1:
            raise ValueError("Brechzahl muss >= 1 sein")
        if not 0 <= aoi < 90:
            raise ValueError("AOI muss zwischen 0° und 90° liegen")

    def _geometry(self) -> tuple[float, float, float]:
        """Return (internal path L, reduced distance x, reduced distance y)."""
        t, n, aoi = self.values
        th = math.radians(aoi)
        th_r = math.asin(math.sin(th) / n)
        path = t / math.cos(th_r)
        d_y = path / n
        d_x = d_y * math.cos(th) ** 2 / math.cos(th_r) ** 2
        return path, d_x, d_y

    def length(self) -> float:
        t, n, aoi = self.values
        th = math.radians(aoi)
        th_r = math.asin(math.sin(th) / n)
        path = t / math.cos(th_r)
        return path * math.cos(th - th_r)

    def matrices(self) -> tuple[Matrix, Matrix]:
        _, d_x, d_y = self._geometry()
        return free_space(d_x), free_space(d_y)

    def matrices_partial(self, s: float) -> tuple[Matrix, Matrix]:
        total = self.length()
        frac = 0.0 if total == 0 else min(max(s / total, 0.0), 1.0)
        _, d_x, d_y = self._geometry()
        return free_space(d_x * frac), free_space(d_y * frac)


@dataclass
class Fiber(Element):
    """Single-mode fiber end face: end point of the beam path.

    The fiber mode is a Gaussian with waist radius MFD/2 located at the end
    face, i.e. with a plane wavefront there. Optional MFD_y for an elliptical
    mode. Optically the face does not change q; propagation stops here."""

    kind: ClassVar[str] = "fiber"
    label: ClassVar[str] = "Faser"
    param_spec: ClassVar = (("MFD [µm]", 3.3), ("MFD_y [µm]", math.nan))
    min_params: ClassVar[int] = 1

    def validate(self) -> None:
        if not self.values[0] > 0:
            raise ValueError("MFD muss > 0 sein")
        if not math.isnan(self.values[1]) and not self.values[1] > 0:
            raise ValueError("MFD_y muss > 0 sein")

    @property
    def mfd_x(self) -> float:
        return self.values[0]

    @property
    def mfd_y(self) -> float:
        my = self.values[1]
        return self.mfd_x if math.isnan(my) else my

    def mode_radii(self) -> tuple[float, float]:
        """Mode field radii w_f = MFD/2 in mm for x and y."""
        return self.mfd_x / 2 * 1e-3, self.mfd_y / 2 * 1e-3

    def matrices(self) -> tuple[Matrix, Matrix]:
        return IDENTITY, IDENTITY


ELEMENT_TYPES: dict[str, type[Element]] = {
    cls.kind: cls for cls in (Lens, Mirror, Plate, Fiber)
}
LABEL_TO_KIND = {cls.label: kind for kind, cls in ELEMENT_TYPES.items()}


def make_element(kind: str, values: list[float]) -> Element:
    try:
        cls = ELEMENT_TYPES[kind]
    except KeyError:
        raise ValueError(f"Unbekannter Elementtyp: {kind}") from None
    return cls(list(values))

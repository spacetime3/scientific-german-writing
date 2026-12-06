"""Maximise the fiber coupling efficiency by varying component quantities.

Free variables are component positions (``"distance"``) and element
parameters (``"p0"``, ``"p1"``, ... e.g. a focal length), each within bounds.
The search runs in two stages: a coarse grid over the whole box, then a local
bounded optimisation (scipy) started from the best grid points.
"""

from __future__ import annotations

import copy
import itertools
import math
from dataclasses import dataclass, field

import numpy as np
from scipy import optimize as sopt

from .elements import make_element
from .system import Setup


@dataclass
class Variable:
    index: int  # component index (0-based)
    qty: str  # "distance" or "p<k>"
    lo: float
    hi: float

    def __post_init__(self) -> None:
        if not (math.isfinite(self.lo) and math.isfinite(self.hi)) or self.hi <= self.lo:
            raise ValueError("Grenzen ungültig: Min muss kleiner als Max sein")


@dataclass
class OptimizationResult:
    variables: list[Variable]
    start: list[float]
    values: list[float]
    eta_start: float
    eta: float
    setup: Setup  # copy of the setup with the optimised values
    evaluations: int = 0
    message: str = ""
    grid_points: int = 0
    notes: list[str] = field(default_factory=list)


def get_value(setup: Setup, index: int, qty: str) -> float:
    comp = setup.components[index]
    if qty == "distance":
        return comp.distance
    return comp.element.values[int(qty[1:])]


def set_value(setup: Setup, index: int, qty: str, value: float) -> None:
    """Set a position or element parameter (same rules as the GUI slider)."""
    comp = setup.components[index]
    if qty == "distance":
        comp.distance = value
        return
    k = int(qty[1:])
    vals = list(comp.element.values)
    vals[k] = value
    n = max(comp.element.min_params, comp.element._given, k + 1)
    comp.element = make_element(comp.element.kind, vals[:n])


def coupling_efficiency(setup: Setup) -> float:
    """Total coupling efficiency; 0 for invalid setups or without fiber."""
    try:
        res = setup.propagate()
    except (ValueError, ZeroDivisionError, OverflowError):
        return 0.0
    if res.coupling is None:
        return 0.0
    eta = res.coupling.eta
    return eta if math.isfinite(eta) else 0.0


def optimize_coupling(
    setup: Setup,
    variables: list[Variable],
    grid_points: int = 3000,
    n_starts: int = 4,
) -> OptimizationResult:
    """Coarse grid search followed by a local optimisation.

    ``grid_points`` is the total number of grid evaluations; it is spread
    evenly over the variables (at least 3 points per variable).
    """
    if not variables:
        raise ValueError("Keine freien Variablen gewählt")
    trial = copy.deepcopy(setup)
    if trial.propagate().coupling is None:
        raise ValueError("Der Aufbau enthält keine Faser")
    n = len(variables)
    lo = np.array([v.lo for v in variables], dtype=float)
    hi = np.array([v.hi for v in variables], dtype=float)
    start = [get_value(trial, v.index, v.qty) for v in variables]
    evals = 0

    def eta_at(u: np.ndarray) -> float:
        """u in [0, 1]^n (normalised variables)."""
        nonlocal evals
        evals += 1
        x = lo + np.clip(u, 0.0, 1.0) * (hi - lo)
        try:
            for var, val in zip(variables, x):
                set_value(trial, var.index, var.qty, float(val))
        except ValueError:
            return 0.0
        return coupling_efficiency(trial)

    def restore(values) -> None:
        for var, val in zip(variables, values):
            set_value(trial, var.index, var.qty, float(val))

    eta_start = coupling_efficiency(trial)

    # 1) coarse grid
    per_axis = max(3, int(round(grid_points ** (1.0 / n))))
    while per_axis > 3 and per_axis**n > max(grid_points, 3**n):
        per_axis -= 1
    axes = [np.linspace(0.0, 1.0, per_axis)] * n
    scored: list[tuple[float, np.ndarray]] = []
    for point in itertools.product(*axes):
        u = np.array(point)
        scored.append((eta_at(u), u))
    u0 = np.clip((np.array(start) - lo) / (hi - lo), 0.0, 1.0)
    scored.append((eta_at(u0), u0))  # the current setup is a candidate too
    scored.sort(key=lambda t: -t[0])

    # 2) local optimisation from the best distinct grid points
    starts: list[np.ndarray] = []
    for _, u in scored:
        if all(np.max(np.abs(u - s)) > 1.5 / (per_axis - 1) for s in starts):
            starts.append(u)
        if len(starts) >= n_starts:
            break

    def cost(u: np.ndarray) -> float:
        # -log(eta) is much smoother than -eta far from the optimum
        return -math.log(max(eta_at(u), 1e-300))

    best_eta, best_u = scored[0]
    bounds = [(0.0, 1.0)] * n
    message = ""
    for u_start in starts:
        res = sopt.minimize(
            cost, u_start, method="Nelder-Mead", bounds=bounds,
            options={"xatol": 1e-9, "fatol": 1e-12, "maxiter": 4000 * n,
                     "adaptive": n > 2},
        )
        # polish with a gradient method (smooth objective near the optimum)
        res2 = sopt.minimize(cost, np.clip(res.x, 0, 1),
                             method="L-BFGS-B", bounds=bounds,
                             options={"ftol": 1e-15, "gtol": 1e-12})
        for r in (res, res2):
            if math.exp(-r.fun) > best_eta:
                best_eta, best_u = math.exp(-r.fun), np.clip(r.x, 0.0, 1.0)
                message = str(r.message)

    values = [float(v) for v in lo + best_u * (hi - lo)]
    restore(values)
    best_eta = coupling_efficiency(trial)
    notes = []
    for var, val in zip(variables, values):
        span = var.hi - var.lo
        if min(val - var.lo, var.hi - val) < 1e-6 * span:
            notes.append(f"Komponente {var.index + 1} ({var.qty}) liegt an einer Grenze")
    return OptimizationResult(
        variables=list(variables), start=start, values=values,
        eta_start=eta_start, eta=best_eta, setup=trial, evaluations=evals,
        message=message, grid_points=per_axis**n, notes=notes,
    )

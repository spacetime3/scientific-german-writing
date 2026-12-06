"""BeamCaustic: Gaussian beam propagation through lenses, mirrors and plates, with fiber coupling."""

from .beam import Beam, BeamAxis, BeamState
from .coupling import Coupling
from .elements import Fiber, Lens, Mirror, Plate
from .io import load_setup, save_setup
from .system import Component, Setup

__all__ = [
    "Beam", "BeamAxis", "BeamState", "Coupling", "Fiber", "Lens", "Mirror", "Plate",
    "Component", "Setup", "load_setup", "save_setup",
]
__version__ = "0.1.0"

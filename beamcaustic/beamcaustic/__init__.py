"""BeamCaustic: Gaussian beam propagation through lenses, mirrors and plates."""

from .beam import Beam, BeamAxis, BeamState
from .elements import Lens, Mirror, Plate
from .io import load_setup, save_setup
from .system import Component, Setup

__all__ = [
    "Beam", "BeamAxis", "BeamState", "Lens", "Mirror", "Plate",
    "Component", "Setup", "load_setup", "save_setup",
]
__version__ = "0.1.0"

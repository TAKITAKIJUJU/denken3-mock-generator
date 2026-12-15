"""Static registry for bounded, offline C families. No runtime plugin loading."""
from dataclasses import dataclass
from importlib import import_module
from types import ModuleType

from . import c_mutation_engine


@dataclass(frozen=True)
class Family:
    module: ModuleType
    topics: tuple[str, ...]
    modes: tuple[str, ...]
    protocol: str
    section: str = "A"
    parts: int = 1


def family(name):
    if name == "hydro":
        return Family(c_mutation_engine, ("power:水力発電",),
                      ("numeric", "condition", "inverse"), "hydro-display-v1")
    modules = {"dc": "c_mutation_dc", "line": "c_mutation_line",
               "steam-turbine": "c_mutation_third", "ac": "c_mutation_ac",
               "cap": "c_mutation_cap"}
    if not isinstance(name, str) or name not in modules:
        return None
    module = import_module("." + modules[name], __package__)
    return Family(module, module.TOPICS, module.MODES, name + "-display-v1")

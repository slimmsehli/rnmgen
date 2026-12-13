"""Abstract base classes and registry for pluggable analog/digital simulators."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import importlib
from pathlib import Path
import shutil
from typing import Any, Dict, List, Optional, Type

from ..config import FlowConfig, SimulatorConfig, TestCaseConfig


@dataclass
class SimResult:
    """Standardized output returned by any analog or digital simulator adapter."""

    simulator: str
    test_name: str
    success: bool
    returncode: int
    waveform_csv: Optional[Path]
    log_path: Path
    command: List[str] = field(default_factory=list)
    elapsed_s: float = 0.0
    error_summary: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)


class AnalogSimulator(ABC):
    """Interface for pluggable analog/SPICE reference simulators (default: ngspice)."""

    name: str = "analog_base"
    default_executable: str = ""

    def __init__(self, config: SimulatorConfig) -> None:
        self.config = config
        self.executable = config.executable or self.default_executable

    def is_available(self) -> bool:
        return bool(self.executable and shutil.which(self.executable))

    @abstractmethod
    def run_test(self, flow: FlowConfig, test: TestCaseConfig) -> SimResult:
        """Execute a SPICE testbench and emit canonical CSV waveform output."""


class DigitalSimulator(ABC):
    """Interface for pluggable digital / SV-RNM simulators (default: Verilator)."""

    name: str = "digital_base"
    default_executable: str = ""

    def __init__(self, config: SimulatorConfig) -> None:
        self.config = config
        self.executable = config.executable or self.default_executable

    def is_available(self) -> bool:
        return bool(self.executable and shutil.which(self.executable))

    @abstractmethod
    def run_test(self, flow: FlowConfig, test: TestCaseConfig) -> SimResult:
        """Compile and run an SV-RNM testbench and emit canonical CSV waveform output."""


_ANALOG_REGISTRY: Dict[str, Type[AnalogSimulator]] = {}
_DIGITAL_REGISTRY: Dict[str, Type[DigitalSimulator]] = {}


def register_analog_simulator(cls: Type[AnalogSimulator]) -> Type[AnalogSimulator]:
    _ANALOG_REGISTRY[cls.name.lower()] = cls
    return cls


def register_digital_simulator(cls: Type[DigitalSimulator]) -> Type[DigitalSimulator]:
    _DIGITAL_REGISTRY[cls.name.lower()] = cls
    return cls


def _load_plugin_class(spec: str, base_cls: Type[Any]) -> Type[Any]:
    """Load an external adapter class from 'module.path:ClassName'."""
    if ":" not in spec:
        raise ValueError(f"Plugin backend '{spec}' must use 'module.path:ClassName' syntax.")
    mod_name, cls_name = spec.split(":", 1)
    module = importlib.import_module(mod_name)
    cls = getattr(module, cls_name)
    if not isinstance(cls, type) or not issubclass(cls, base_cls):
        raise TypeError(f"Plugin '{spec}' must subclass {base_cls.__name__}.")
    return cls


def get_analog_simulator(config: SimulatorConfig) -> AnalogSimulator:
    if ":" in config.backend:
        cls = _load_plugin_class(config.backend, AnalogSimulator)
        return cls(config)
    key = config.backend.lower()
    if key not in _ANALOG_REGISTRY:
        raise KeyError(
            f"Unknown analog simulator '{config.backend}'. "
            f"Registered: {sorted(_ANALOG_REGISTRY)} (or use 'module.path:ClassName' plugin syntax)."
        )
    return _ANALOG_REGISTRY[key](config)


def get_digital_simulator(config: SimulatorConfig) -> DigitalSimulator:
    if ":" in config.backend:
        cls = _load_plugin_class(config.backend, DigitalSimulator)
        return cls(config)
    key = config.backend.lower()
    if key not in _DIGITAL_REGISTRY:
        raise KeyError(
            f"Unknown digital simulator '{config.backend}'. "
            f"Registered: {sorted(_DIGITAL_REGISTRY)} (or use 'module.path:ClassName' plugin syntax)."
        )
    return _DIGITAL_REGISTRY[key](config)


def list_simulators() -> Dict[str, List[Dict[str, Any]]]:
    """Return metadata and PATH availability for all built-in backends."""
    analog_list = []
    for name, cls in sorted(_ANALOG_REGISTRY.items()):
        inst = cls(SimulatorConfig(backend=name))
        analog_list.append(
            {
                "name": name,
                "default_executable": cls.default_executable,
                "available": inst.is_available(),
            }
        )
    digital_list = []
    for name, cls in sorted(_DIGITAL_REGISTRY.items()):
        inst = cls(SimulatorConfig(backend=name))
        digital_list.append(
            {
                "name": name,
                "default_executable": cls.default_executable,
                "available": inst.is_available(),
            }
        )
    return {"analog": analog_list, "digital": digital_list}

"""Pluggable analog and digital simulator adapter registry."""

from .base import (
    AnalogSimulator,
    DigitalSimulator,
    SimResult,
    get_analog_simulator,
    get_digital_simulator,
    list_simulators,
    register_analog_simulator,
    register_digital_simulator,
)
from .ngspice import NgspiceAdapter
from .verilator import VerilatorAdapter

__all__ = [
    "AnalogSimulator",
    "DigitalSimulator",
    "SimResult",
    "get_analog_simulator",
    "get_digital_simulator",
    "list_simulators",
    "register_analog_simulator",
    "register_digital_simulator",
    "NgspiceAdapter",
    "VerilatorAdapter",
]

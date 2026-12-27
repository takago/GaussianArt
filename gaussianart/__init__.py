"""CPU Gaussian art compiler. No HTTP, model runtime or GPU required."""
from .schema import DesignError, load_design, validate_design
from .core import compile_design, QUALITY
from .export import write_glb, write_spz

from ._version import __version__
__all__ = ["DesignError", "load_design", "validate_design", "compile_design", "QUALITY", "write_glb", "write_spz"]

from .planner import LLMConfig, OpenAIPlanner, PlannerError, PlanResult, plan_design
__all__ += ['LLMConfig', 'OpenAIPlanner', 'PlannerError', 'PlanResult', 'plan_design']

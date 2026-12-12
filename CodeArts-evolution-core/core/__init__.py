"""yun-evo-core: self-owned self-evolution engine.

Layer order (strict, one-way):
  types <- utils <- config <- [capabilities] <- engine

v1.1.0 adds the two pieces the kernel was advertised as having but did not ship:
COLD memory that is actually searchable (FTS5 shadow index + vector fusion), and
an agent loop with real tool-schema derivation.
"""

__version__ = "1.1.0"

from .config import Config
from .engine import Engine
from .llm import CapabilityReport
from .retriever import VectorIndex
from .tools import ToolRegistry, schema_from_callable

__all__ = [
    "Engine",
    "Config",
    "__version__",
    "CapabilityReport",
    "VectorIndex",
    "ToolRegistry",
    "schema_from_callable",
]

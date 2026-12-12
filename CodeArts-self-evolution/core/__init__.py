"""longer-skill-fusion-engine: one engine, three closed-loop layers (v2.4).

  CAPABILITY  learn->inventory->gap->optimize->integrate  (long-term base)
  DISPATCH    load->compare->fuse->execute->release        (realtime task)
  RELEASE     package->normalize->test->deploy->archive    (version delivery)

Layer order (strict, one-way):
  types <- utils <- state_store <- contract/quota/trace <- loader/.../release <- pipeline <- engine
"""

from .config import Config
from .engine import Engine
from .gate import blocks_promotion
from .gate import evaluate as evaluate_gate
from .types import GateState, GateVerdict, Layer

__version__ = "2.4.0"

__all__ = [
    "Engine",
    "Config",
    "Layer",
    "GateState",
    "GateVerdict",
    "evaluate_gate",
    "blocks_promotion",
    "__version__",
]

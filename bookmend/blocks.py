"""Compatibility import for bookmend.fitting.blocks."""

from .fitting.blocks import *  # noqa: F401,F403
from .fitting.blocks import (  # noqa: F401
    BlockGroup,
    BlockPlan,
    ExcludedPiece,
    Remnant,
    SegmentTarget,
    load_remnants,
    plan_blocks,
    plan_test_blocks,
    target_from_reading,
)

"""Compatibility alias for :mod:`bookmend.fitting.blocks`."""

from .blocks import *  # noqa: F401,F403
from .blocks import (  # noqa: F401
    BlockGroup,
    BlockPlan,
    ExcludedPiece,
    Remnant,
    SegmentTarget,
    load_remnants,
    plan_blocks,
    plan_test_blocks,
    target_from_reading,
    target_at_position,
)

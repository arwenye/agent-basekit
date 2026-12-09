"""Logging primitives for agents.

Currently one module: string fidelity tracing (which hop changed a string).
"""

from .string_chain import (
    DEFAULT_CHAIN,
    ENV_CHAIN_MODE,
    MERGED_CHAIN,
    SPLIT_CHAIN,
    SUSPECT,
    Divergence,
    Hop,
    Resolution,
    locate,
    resolve,
)

__all__ = [
    "DEFAULT_CHAIN",
    "ENV_CHAIN_MODE",
    "MERGED_CHAIN",
    "SPLIT_CHAIN",
    "SUSPECT",
    "Divergence",
    "Hop",
    "Resolution",
    "locate",
    "resolve",
]

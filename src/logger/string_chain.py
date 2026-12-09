"""Locate the first hop that changed a string as it passed through an agent.

A harness records the same logical string at several stages.  This module
answers two questions: which hop first differs from the reference, and what
class of difference it is, so the caller knows which component to inspect.

Only transforms a hop declares (``encoding``) are undone before comparing.
Everything else is reported as divergence, because exact-match tools fail on
exactly those differences: Unicode composition, line endings, one extra
escape layer.

No I/O, no dependency on other modules in this repository.
"""

from __future__ import annotations

import json
import os
import unicodedata
from dataclasses import dataclass
from typing import Sequence

ENV_CHAIN_MODE = "AGENT_BASEKIT_CHAIN_MODE"
MODES = ("auto", "split", "merged")

SPLIT_CHAIN = (
    "source_bytes",
    "read_return",
    "serialized",
    "context",
    "model_output",
    "decoded_string",
    "argument",
    "match_input",
)

MERGED_CHAIN = (
    "source_bytes",
    "read_return",
    "serialized",
    "context",
    "generated",
    "argument",
    "match_input",
)

DEFAULT_CHAIN = SPLIT_CHAIN

SPLIT_REQUIRED = ("model_output", "decoded_string")
MERGED_STAGE = ("generated", "model_output")
MERGED_FOLD = ("model_output", "decoded_string")

SUSPECT: dict[str, str] = {
    "none": "",
    "unicode_form": "编码/序列化层：Unicode 组合形式不一致（NFC/NFD）",
    "line_ending": "读写层：换行约定不一致（CRLF/LF）",
    "over_escaped": "解码层：多一层转义，少解码了一次",
    "over_unescaped": "解码层：多解码了一次",
    "whitespace": "编辑器/后处理层：空白或缩进被改写",
    "content": "模型生成层：内容本身不同",
}

_ESCAPES = {"\\n": "\n", "\\t": "\t", "\\r": "\r", '\\"': '"', "\\\\": "\\"}


@dataclass(frozen=True)
class Hop:
    """One observation of the string at a named stage of the chain.

    ``encoding`` declares an expected transform that ``locate`` undoes before
    comparing: ``"raw"`` (nothing), ``"json"`` (one level of JSON string
    escaping), ``"bytes"`` (UTF-8 decode with surrogateescape).
    """

    name: str
    value: str | bytes
    encoding: str = "raw"


@dataclass(frozen=True)
class Resolution:
    mode: str
    chain: tuple[str, ...]
    degraded: bool
    reason: str | None


@dataclass(frozen=True)
class Divergence:
    first_mismatch: str | None
    last_match: str | None
    kind: str
    offset: int | None
    expected: str
    actual: str
    mode: str = "custom"
    degraded: bool = False
    ambiguous_within: tuple[str, ...] = ()

    @property
    def localized(self) -> bool:
        return self.first_mismatch is not None

    @property
    def suspect(self) -> str:
        return SUSPECT[self.kind]


def resolve(hops: Sequence[Hop], mode: str | None = None) -> Resolution:
    """Pick a chain for the recorded hops.

    Priority: explicit ``mode`` > ``AGENT_BASEKIT_CHAIN_MODE`` > ``"auto"``.

    ``auto`` tries the 8-hop split chain first.  If the recorder never
    produced a ``decoded_string`` hop, token-level output was unavailable, so
    it falls back to the 7-hop merged chain and marks the result degraded.
    """
    chosen = mode or os.environ.get(ENV_CHAIN_MODE) or "auto"
    if chosen not in MODES:
        raise ValueError(f"unknown chain mode {chosen!r}; expected one of {MODES}")

    names = {hop.name for hop in hops}

    if chosen == "split":
        missing = [name for name in SPLIT_REQUIRED if name not in names]
        if missing:
            raise ValueError(f"split mode requires hops {missing}")
        return Resolution("split", SPLIT_CHAIN, False, None)

    if chosen == "merged":
        if "generated" not in names and "model_output" not in names:
            raise ValueError("merged mode requires a 'generated' or 'model_output' hop")
        return Resolution("merged", MERGED_CHAIN, False, None)

    if all(name in names for name in SPLIT_REQUIRED):
        return Resolution("split", SPLIT_CHAIN, False, None)
    if "model_output" in names:
        missing = [name for name in SPLIT_REQUIRED if name not in names]
        return Resolution(
            "merged", MERGED_CHAIN, True, "split hop missing: " + ", ".join(missing)
        )
    if "generated" in names:
        return Resolution("merged", MERGED_CHAIN, False, None)
    return Resolution("custom", tuple(hop.name for hop in hops), False, None)


def locate(
    hops: Sequence[Hop],
    reference: str | None = None,
    mode: str | None = None,
) -> Divergence:
    """Return the first hop whose canonical value differs from the reference.

    ``reference`` defaults to the canonical value of the first hop, which is
    the common case: the chain starts at the source of truth.
    """
    if not hops:
        raise ValueError("hops must not be empty")
    names = [hop.name for hop in hops]
    if len(set(names)) != len(names):
        raise ValueError(f"duplicate hop names: {names}")

    resolution = resolve(hops, mode)
    values = [_canonical(hop) for hop in hops]
    expected = values[0] if reference is None else reference

    last_match: str | None = None
    for hop, value in zip(hops, values):
        if value == expected:
            last_match = hop.name
            continue
        return Divergence(
            first_mismatch=hop.name,
            last_match=last_match,
            kind=_classify(expected, value),
            offset=_first_difference(expected, value),
            expected=expected,
            actual=value,
            mode=resolution.mode,
            degraded=resolution.degraded,
            ambiguous_within=(
                MERGED_FOLD
                if resolution.mode == "merged" and hop.name in MERGED_STAGE
                else ()
            ),
        )
    return Divergence(
        None, last_match, "none", None, expected, expected,
        resolution.mode, resolution.degraded,
    )


def _canonical(hop: Hop) -> str:
    value = hop.value
    if hop.encoding == "bytes":
        if isinstance(value, bytes):
            return value.decode("utf-8", "surrogateescape")
        if isinstance(value, str):
            return value
        raise TypeError(f"hop {hop.name!r}: bytes hop must hold bytes or str")
    if not isinstance(value, str):
        raise TypeError(f"hop {hop.name!r}: {hop.encoding!r} hop must hold str")
    if hop.encoding == "raw":
        return value
    if hop.encoding == "json":
        return _json_unescape(value)
    raise ValueError(f"hop {hop.name!r}: unknown encoding {hop.encoding!r}")


def _json_unescape(text: str) -> str:
    try:
        return json.loads(f'"{text}"')
    except json.JSONDecodeError:
        return _unescape_once(text)


def _unescape_once(text: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(text):
        pair = text[i : i + 2]
        if pair in _ESCAPES:
            out.append(_ESCAPES[pair])
            i += 2
            continue
        out.append(text[i])
        i += 1
    return "".join(out)


def _classify(expected: str, actual: str) -> str:
    if expected == actual:
        return "none"
    if unicodedata.normalize("NFC", expected) == unicodedata.normalize("NFC", actual):
        return "unicode_form"
    if _lf(expected) == _lf(actual):
        return "line_ending"
    if _unescape_once(expected) == actual:
        return "over_unescaped"
    if _unescape_once(actual) == expected:
        return "over_escaped"
    if " ".join(expected.split()) == " ".join(actual.split()):
        return "whitespace"
    return "content"


def _lf(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _first_difference(a: str, b: str) -> int:
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    return min(len(a), len(b))

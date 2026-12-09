import unicodedata

import pytest

from logger.string_chain import (
    ENV_CHAIN_MODE,
    Hop,
    locate,
    resolve,
)


def _split_hops(**overrides):
    values = {
        "source_bytes": "hello",
        "read_return": "hello",
        "serialized": "hello",
        "context": "hello",
        "model_output": "hello",
        "decoded_string": "hello",
        "argument": "hello",
        "match_input": "hello",
    }
    values.update(overrides)
    return [Hop(name, value) for name, value in values.items()]


# --- chain resolution -------------------------------------------------------


def test_auto_uses_split_when_both_hops_present():
    divergence = locate(_split_hops())
    assert divergence.mode == "split"
    assert divergence.degraded is False


def test_auto_falls_back_to_merged_when_decoded_string_absent():
    hops = [
        Hop("source_bytes", "hello"),
        Hop("model_output", "hello"),
        Hop("argument", "hello"),
    ]
    divergence = locate(hops)
    assert divergence.mode == "merged"
    assert divergence.degraded is True


def test_merged_degradation_reason_names_the_missing_hop():
    resolution = resolve([Hop("source_bytes", "x"), Hop("model_output", "x")])
    assert "decoded_string" in resolution.reason


def test_merged_without_degradation_when_caller_already_merged():
    resolution = resolve([Hop("source_bytes", "x"), Hop("generated", "x")])
    assert resolution.mode == "merged"
    assert resolution.degraded is False


def test_custom_chain_when_no_known_names():
    resolution = resolve([Hop("frame", "x"), Hop("asr_text", "x")])
    assert resolution.mode == "custom"
    assert resolution.chain == ("frame", "asr_text")


def test_forced_split_requires_decoded_string():
    with pytest.raises(ValueError):
        resolve([Hop("source_bytes", "x"), Hop("model_output", "x")], mode="split")


def test_forced_merged_requires_a_generated_hop():
    with pytest.raises(ValueError):
        resolve([Hop("source_bytes", "x")], mode="merged")


def test_unknown_mode_rejected():
    with pytest.raises(ValueError):
        resolve([Hop("source_bytes", "x")], mode="bogus")


def test_env_overrides_default(monkeypatch):
    monkeypatch.setenv(ENV_CHAIN_MODE, "merged")
    divergence = locate(_split_hops())
    assert divergence.mode == "merged"


def test_explicit_mode_overrides_env(monkeypatch):
    monkeypatch.setenv(ENV_CHAIN_MODE, "merged")
    divergence = locate(_split_hops(), mode="split")
    assert divergence.mode == "split"


def test_invalid_env_rejected(monkeypatch):
    monkeypatch.setenv(ENV_CHAIN_MODE, "bogus")
    with pytest.raises(ValueError):
        locate(_split_hops())


# --- localization -----------------------------------------------------------


def test_no_divergence_when_all_hops_equal():
    divergence = locate(_split_hops())
    assert divergence.kind == "none"
    assert divergence.first_mismatch is None
    assert divergence.localized is False


def test_first_mismatch_and_last_match():
    divergence = locate(_split_hops(argument="hallo", match_input="hallo"))
    assert divergence.first_mismatch == "argument"
    assert divergence.last_match == "decoded_string"
    assert divergence.kind == "content"


def test_divergence_at_first_hop_against_explicit_reference():
    divergence = locate([Hop("generated", "x")], reference="y")
    assert divergence.first_mismatch == "generated"
    assert divergence.last_match is None


def test_explicit_reference_is_used():
    hops = [Hop("a", "x"), Hop("b", "x")]
    divergence = locate(hops, reference="x")
    assert divergence.kind == "none"


# --- classification ---------------------------------------------------------


def test_unicode_composition_reported_not_normalized():
    nfc = "caf\u00e9"
    nfd = unicodedata.normalize("NFD", nfc)
    divergence = locate([Hop("a", nfc), Hop("b", nfd)])
    assert divergence.first_mismatch == "b"
    assert divergence.kind == "unicode_form"


def test_line_ending_reported_not_normalized():
    divergence = locate([Hop("a", "x\r\ny"), Hop("b", "x\ny")])
    assert divergence.kind == "line_ending"


def test_over_escaped_direction():
    divergence = locate([Hop("a", "x\ny"), Hop("b", "x\\ny")])
    assert divergence.kind == "over_escaped"


def test_over_unescaped_direction():
    divergence = locate([Hop("a", "C:\\new"), Hop("b", "C:\new")])
    assert divergence.kind == "over_unescaped"


def test_whitespace_only():
    divergence = locate([Hop("a", "x = 1"), Hop("b", "x  =  1")])
    assert divergence.kind == "whitespace"


def test_offset_points_at_first_difference():
    divergence = locate([Hop("a", "hello"), Hop("b", "help!")])
    assert divergence.offset == 3


def test_declared_json_encoding_removes_expected_transform():
    hops = [Hop("generated", "x\ny"), Hop("argument", "x\\ny", encoding="json")]
    divergence = locate(hops)
    assert divergence.kind == "none"


def test_extra_unescape_layer_detected_after_declared_encoding():
    hops = [
        Hop("generated", "C:\\\\new", encoding="json"),
        Hop("argument", "C:\new", encoding="json"),
    ]
    divergence = locate(hops)
    assert divergence.first_mismatch == "argument"
    assert divergence.kind == "over_unescaped"


def test_bytes_encoding_decodes():
    divergence = locate([Hop("a", "hello"), Hop("b", b"hello", encoding="bytes")])
    assert divergence.kind == "none"


def test_unknown_encoding_rejected():
    with pytest.raises(ValueError):
        locate([Hop("a", "x"), Hop("b", "x", encoding="rot13")])


# --- merged-mode ambiguity --------------------------------------------------


def test_merged_divergence_at_folded_stage_is_marked_ambiguous():
    hops = [Hop("source_bytes", "x"), Hop("model_output", "y"), Hop("argument", "y")]
    divergence = locate(hops)
    assert divergence.mode == "merged"
    assert divergence.first_mismatch == "model_output"
    assert divergence.ambiguous_within == ("model_output", "decoded_string")


def test_merged_divergence_later_is_not_ambiguous():
    hops = [Hop("source_bytes", "x"), Hop("model_output", "x"), Hop("argument", "y")]
    divergence = locate(hops)
    assert divergence.ambiguous_within == ()


def test_split_divergence_is_never_ambiguous():
    divergence = locate(_split_hops(model_output="X"))
    assert divergence.first_mismatch == "model_output"
    assert divergence.ambiguous_within == ()


# --- input validation -------------------------------------------------------


def test_empty_chain_rejected():
    with pytest.raises(ValueError):
        locate([])


def test_duplicate_hop_names_rejected():
    with pytest.raises(ValueError):
        locate([Hop("a", "x"), Hop("a", "x")])

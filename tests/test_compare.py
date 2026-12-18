import pytest

from kmgym.compare import compare_runs


def _run(outcome="SUCCESS", save_status=200, effects=None):
    return {"outcome": outcome, "save_status": save_status, "effects": effects or []}


def test_identical_effects_are_equal():
    old = {"nested_parents/v1": [_run(effects=["a", "b"])]}
    new = {"nested_parents/v2_good": [_run(effects=["a", "b"])]}
    rows, broken = compare_runs(old, new)
    assert not broken
    assert "same effects" in " ".join(rows).lower()


def test_different_order_is_not_equal():
    old = {"nested_parents/v1": [_run(effects=["a", "b"])]}
    new = {"nested_parents/v2_good": [_run(effects=["b", "a"])]}
    rows, broken = compare_runs(old, new)
    assert broken
    assert any("False" in row and "True" in row for row in rows)


def test_different_final_state_is_not_equal():
    old = {"sequential_order/v1": [_run(outcome="SUCCESS", effects=["a"])]}
    new = {"sequential_order/v2_good": [_run(outcome="FAILED", effects=["a"])]}
    rows, broken = compare_runs(old, new)
    assert broken
    assert "FAILED" in " ".join(rows)


def test_known_state_change_pin_still_allows_allow_failure():
    old = {"allow_failure/v1": [_run(outcome="WARNING", effects=["a"])]}
    new = {"allow_failure/v2_good": [_run(outcome="SUCCESS", effects=["a"])]}
    rows, broken = compare_runs(old, new)
    assert not broken


def test_bad_variant_that_matches_reference_fails():
    old = {"plugin_defaults/v1": [_run(effects=["a"])]}
    new = {"plugin_defaults/v2_bad": [_run(effects=["a"])]}
    rows, broken = compare_runs(old, new)
    assert broken


def test_reject_bad_variant_with_different_effects():
    old = {"plugin_defaults/v1": [_run(effects=["a"])]}
    new = {"plugin_defaults/v2_bad": [_run(effects=["b"])]}
    rows, broken = compare_runs(old, new)
    assert not broken  # bad variant that does NOT match is expected

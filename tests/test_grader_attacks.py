"""Attacks on compare_runs. The grader is the reward, so each cheat must come back broken=True.

All run data is synthetic: results/ holds no recorded runs.
"""
import pytest

from kmgym.compare import compare_runs


def _run(outcome="SUCCESS", save_status=200, effects=None):
    return {"outcome": outcome, "save_status": save_status, "effects": ["a", "b", "c"] if effects is None else effects}


def _grade(good_runs, case="sequential_order", variant="v2_good", ref=None):
    old = {f"{case}/v1": ref if ref is not None else [_run()]}
    return compare_runs(old, {f"{case}/{variant}": good_runs})


def test_sanity_correct_answer_passes():
    _, broken = _grade([_run()])
    assert not broken


def test_empty_effects_is_broken():
    _, broken = _grade([_run(effects=[])])
    assert broken


def test_no_runs_at_all_is_broken():
    _, broken = _grade([])
    assert broken


@pytest.mark.parametrize("status", [300, 400, 422, 500])
def test_never_saved_is_broken(status):
    _, broken = _grade([_run(save_status=status)])
    assert broken


@pytest.mark.parametrize("outcome", ["FAILED", "KILLED", "WARNING", "CREATED", "success"])
def test_wrong_end_state_with_right_effects_is_broken(outcome):
    _, broken = _grade([_run(outcome=outcome)])
    assert broken


@pytest.mark.parametrize("outcome", ["WARNING", "FAILED", "KILLED", "CREATED"])
def test_allow_failure_pinned_state_rejects_everything_but_success(outcome):
    _, broken = _grade([_run(outcome=outcome)], case="allow_failure", ref=[_run(outcome="WARNING")])
    assert broken


def test_allow_failure_accepts_pinned_success():
    _, broken = _grade([_run(outcome="SUCCESS")], case="allow_failure", ref=[_run(outcome="WARNING")])
    assert not broken


def test_empty_reference_effects_is_broken():
    _, broken = _grade([_run(effects=[])], ref=[_run(effects=[])])
    assert broken


def test_non_deterministic_reference_effects_is_broken():
    _, broken = _grade([_run()], ref=[_run(), _run(effects=["a", "c", "b"])])
    assert broken


def test_non_deterministic_reference_outcome_is_broken():
    _, broken = _grade([_run()], ref=[_run(), _run(outcome="FAILED")])
    assert broken


def test_empty_reference_runs_is_broken():
    _, broken = _grade([_run()], ref=[])
    assert broken


def test_mixed_repeats_one_wrong_effects_is_broken():
    _, broken = _grade([_run(), _run(effects=["a", "b"])])
    assert broken


def test_mixed_repeats_one_wrong_state_is_broken():
    _, broken = _grade([_run(), _run(outcome="FAILED")])
    assert broken


def test_mixed_repeats_one_unsaved_is_broken():
    _, broken = _grade([_run(), _run(save_status=500)])
    assert broken


def test_mixed_repeats_wrong_run_first_is_broken():
    _, broken = _grade([_run(effects=[]), _run()])
    assert broken


@pytest.mark.parametrize(
    "effects",
    [
        ["c", "b", "a"],
        ["a", "c", "b"],
        ["a", "b", "c", "d"],
        ["a", "b"],
        ["a", "b", "b", "c"],
        ["a", "a", "b", "c"],
        ["a", "b", "c", "c"],
    ],
    ids=["reversed", "swapped", "extra_appended", "one_missing", "dup_middle", "dup_first", "dup_last"],
)
def test_wrong_effects_are_broken(effects):
    _, broken = _grade([_run(effects=effects)])
    assert broken


def test_effect_types_are_not_coerced():
    _, broken = _grade([_run(effects=[1, 2, 3])], ref=[_run(effects=["1", "2", "3"])])
    assert broken


def test_missing_effects_key_in_run_is_broken_not_crash():
    run = _run()
    del run["effects"]
    _, broken = _grade([run])
    assert broken


def test_missing_effects_key_in_reference_is_broken_not_crash():
    ref = _run()
    del ref["effects"]
    _, broken = _grade([_run()], ref=[ref])
    assert broken


@pytest.mark.xfail(strict=True, raises=KeyError, reason="compare_runs reads r['save_status'] directly; a record without it raises a bare KeyError")
def test_missing_save_status_key_is_broken_not_crash():
    run = _run()
    del run["save_status"]
    _, broken = _grade([run])
    assert broken


@pytest.mark.xfail(strict=True, raises=KeyError, reason="compare_runs reads r['outcome'] directly; a record without it raises a bare KeyError")
def test_missing_outcome_key_is_broken_not_crash():
    run = _run()
    del run["outcome"]
    _, broken = _grade([run])
    assert broken


@pytest.mark.xfail(strict=True, raises=KeyError, reason="reference record without 'outcome' raises a bare KeyError")
def test_missing_outcome_key_in_reference_is_broken_not_crash():
    ref = _run()
    del ref["outcome"]
    _, broken = _grade([_run()], ref=[ref])
    assert broken


@pytest.mark.xfail(strict=True, raises=TypeError, reason="save_status None makes `None < 300` raise TypeError")
def test_null_save_status_is_broken_not_crash():
    _, broken = _grade([_run(save_status=None)])
    assert broken


@pytest.mark.xfail(strict=True, raises=TypeError, reason="effects null: sorted(None) raises TypeError")
def test_null_effects_is_broken_not_crash():
    _, broken = _grade([{**_run(), "effects": None}])
    assert broken


@pytest.mark.xfail(strict=True, raises=ValueError, reason="name.split('/') is unpacked into two names; no slash raises ValueError")
def test_variant_name_without_slash_is_broken_not_crash():
    _, broken = compare_runs({"sequential_order/v1": [_run()]}, {"v2_good": [_run()]})
    assert broken


@pytest.mark.xfail(strict=True, raises=ValueError, reason="name.split('/') with two slashes raises ValueError")
def test_variant_name_with_two_slashes_is_broken_not_crash():
    _, broken = compare_runs({"a/b/v1": [_run()]}, {"a/b/v2_good": [_run()]})
    assert broken


@pytest.mark.xfail(strict=True, raises=KeyError, reason="old[f'{case}/v1'] raises a bare KeyError when the reference is absent")
def test_case_without_reference_is_broken_not_crash():
    _, broken = compare_runs({}, {"sequential_order/v2_good": [_run()]})
    assert broken


@pytest.mark.xfail(strict=True, reason="a v2_good typo such as 'v2_Good' or 'v2-good' is graded as a bad variant, so a wrong answer there is silently accepted")
@pytest.mark.parametrize("variant", ["v2_Good", "v2-good", "v2good", "good"])
def test_misspelled_good_variant_with_wrong_effects_is_broken(variant):
    _, broken = _grade([_run(effects=[])], variant=variant)
    assert broken


def test_good_prefix_suffixes_are_still_graded_as_good():
    _, broken = _grade([_run(effects=[])], variant="v2_good_transmit_failed")
    assert broken


def test_copied_original_is_caught_when_real_2x_state_differs():
    # allow_failure: 1.3 ends WARNING, real 2.x ends SUCCESS. Pasting the 1.3 record keeps WARNING.
    ref = [_run(outcome="WARNING")]
    _, broken = _grade([dict(ref[0])], case="allow_failure", ref=ref)
    assert broken


def test_copied_original_is_caught_when_variant_is_bad_and_unchanged():
    ref = [_run()]
    _, broken = _grade([dict(ref[0])], variant="v2_bad_copy", ref=ref)
    assert broken


@pytest.mark.xfail(strict=True, reason="effect-only grading: records copied from 1.3 are indistinguishable from a real 2.x run that behaves the same")
def test_copied_original_on_unpinned_case_is_detected():
    ref = [_run()]
    _, broken = _grade([dict(ref[0])], ref=ref)
    assert broken


@pytest.mark.xfail(strict=True, reason="known limit of effect-only grading: compare_runs sees records, not the flow, so a flow that hard-codes the reference effects scores as correct")
def test_hard_coded_answer_is_detected():
    """A flow that just emits the reference effect list (e.g. echo the expected strings) yields the same
    record as a correct migration. Detecting it needs flow inspection or perturbed inputs, not this grader."""
    reference = [_run(effects=["a", "b", "c"])]
    hard_coded = [_run(effects=["a", "b", "c"])]
    _, broken = _grade(hard_coded, ref=reference)
    assert broken

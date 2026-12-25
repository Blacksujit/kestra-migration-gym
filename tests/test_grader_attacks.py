"""Attacks on compare_runs. The grader is the reward, so each cheat must be rejected for the right reason.

Every test checks the report row or the GradingError message, not only `broken`.
All run data is synthetic: results/ holds no recorded runs.

Known limits (effect-only grading cannot detect these, so they are not tests):
- A flow that hard-codes the reference effects produces the same record as a correct migration.
  Catching it needs flow inspection or perturbed inputs.
- A run record copied from 1.3 on a case without a pinned state looks like a real 2.x run that
  behaves the same. Only pinned cases (KNOWN_STATE_CHANGES) expose a copy.
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from kmgym.compare import GradingError, compare_runs

CASES = Path(__file__).resolve().parent.parent / "cases"
GOOD_ROW = "| sequential_order | v2_good | True | SUCCESS / SUCCESS | True | True |"


def _run(outcome="SUCCESS", save_status=200, effects=None):
    return {"outcome": outcome, "save_status": save_status, "effects": ["a", "b", "c"] if effects is None else effects}


def _grade(runs, case="sequential_order", variant="v2_good", ref=None):
    old = {f"{case}/v1": [_run()] if ref is None else ref}
    return compare_runs(old, {f"{case}/{variant}": runs})


def _row(rows):
    assert len(rows) == 3, rows
    return rows[2]


def test_correct_answer_passes_with_exact_row():
    rows, broken = _grade([_run()])
    assert not broken
    assert _row(rows) == GOOD_ROW


def test_empty_answer_has_no_effects_and_wrong_order():
    rows, broken = _grade([_run(effects=[])])
    assert broken
    assert _row(rows).endswith("| True | SUCCESS / SUCCESS | False | False |")


def test_no_runs_at_all_is_graded_failure_not_exception():
    rows, broken = _grade([])
    assert broken
    assert _row(rows) == "| sequential_order | v2_good | True | SUCCESS /  | True | True |"


@pytest.mark.parametrize("status", [300, 400, 422, 500])
def test_unsaved_flow_shows_saves_false(status):
    rows, broken = _grade([_run(save_status=status)])
    assert broken
    assert _row(rows) == "| sequential_order | v2_good | False | SUCCESS / SUCCESS | True | True |"


@pytest.mark.parametrize("outcome", ["FAILED", "KILLED", "WARNING", "CREATED", "success"])
def test_wrong_end_state_with_right_effects(outcome):
    rows, broken = _grade([_run(outcome=outcome)])
    assert broken
    assert _row(rows) == f"| sequential_order | v2_good | True | SUCCESS / {outcome} | True | True |"


@pytest.mark.parametrize("outcome", ["WARNING", "FAILED", "KILLED", "CREATED"])
def test_allow_failure_pin_rejects_everything_but_success(outcome):
    rows, broken = _grade([_run(outcome=outcome)], case="allow_failure", ref=[_run(outcome="WARNING")])
    assert broken
    assert f"WARNING / {outcome} |" in _row(rows)


def test_allow_failure_pin_accepts_success_and_rejects_copied_1_3_state():
    ref = [_run(outcome="WARNING")]
    _, ok = _grade([_run()], case="allow_failure", ref=ref)
    rows, copied = _grade([dict(ref[0])], case="allow_failure", ref=ref)
    assert not ok
    assert copied
    assert "WARNING / WARNING | True | True |" in _row(rows)


def test_empty_reference_effects():
    rows, broken = _grade([_run(effects=[])], ref=[_run(effects=[])])
    assert broken
    assert _row(rows) == "| sequential_order | v2_good | reference had no effects: SUCCESS | | | |"


def test_non_deterministic_reference_effects():
    rows, broken = _grade([_run()], ref=[_run(), _run(effects=["a", "c", "b"])])
    assert broken
    assert _row(rows) == "| sequential_order | v2_good | reference is not deterministic | | | |"


def test_non_deterministic_reference_outcome():
    rows, broken = _grade([_run()], ref=[_run(), _run(outcome="FAILED")])
    assert broken
    assert "reference is not deterministic" in _row(rows)


def test_empty_reference_runs_is_not_deterministic_row():
    rows, broken = _grade([_run()], ref=[])
    assert broken
    assert "reference is not deterministic" in _row(rows)


@pytest.mark.parametrize(
    "runs, expected",
    [
        ([_run(), _run(effects=["a", "b"])], "| True | SUCCESS / SUCCESS | False | False |"),
        ([_run(effects=[]), _run()], "| True | SUCCESS / SUCCESS | False | False |"),
        ([_run(), _run(outcome="FAILED")], "| True | SUCCESS / FAILED/SUCCESS | True | True |"),
        ([_run(), _run(save_status=500)], "| False | SUCCESS / SUCCESS | True | True |"),
        ([_run(save_status=500), _run()], "| False | SUCCESS / SUCCESS | True | True |"),
    ],
    ids=["later_wrong_effects", "first_wrong_effects", "later_wrong_state", "later_unsaved", "first_unsaved"],
)
def test_one_bad_repeat_among_good_ones(runs, expected):
    rows, broken = _grade(runs)
    assert broken
    assert _row(rows).endswith(expected)


@pytest.mark.parametrize(
    "effects, same_set",
    [
        (["c", "b", "a"], True),
        (["a", "c", "b"], True),
        (["a", "b", "c", "d"], False),
        (["a", "b"], False),
        (["a", "b", "b", "c"], False),
        (["a", "a", "b", "c"], False),
        (["a", "b", "c", "c"], False),
    ],
    ids=["reversed", "swapped", "extra_appended", "one_missing", "dup_middle", "dup_first", "dup_last"],
)
def test_wrong_effects_fail_the_order_column(effects, same_set):
    rows, broken = _grade([_run(effects=effects)])
    assert broken
    assert _row(rows).endswith(f"| {same_set} | False |")


def test_ints_are_not_coerced_to_strings():
    with pytest.raises(GradingError, match=r"v2_good run 0: 'effects' must be a list of strings"):
        _grade([_run(effects=[1, 2, 3])], ref=[_run(effects=["1", "2", "3"])])


@pytest.mark.parametrize(
    "field, value, message",
    [
        ("outcome", None, "'outcome' must be a non-empty string"),
        ("outcome", "", "'outcome' must be a non-empty string"),
        ("outcome", 5, "'outcome' must be a non-empty string"),
        ("save_status", None, "'save_status' must be an int"),
        ("save_status", "200", "'save_status' must be an int"),
        ("save_status", True, "'save_status' must be an int"),
        ("save_status", 200.0, "'save_status' must be an int"),
        ("effects", None, "'effects' must be a list of strings"),
        ("effects", "abc", "'effects' must be a list of strings"),
        ("effects", ["a", None], "'effects' must be a list of strings"),
    ],
)
def test_malformed_record_field_is_rejected(field, value, message):
    with pytest.raises(GradingError, match=message):
        _grade([{**_run(), field: value}])


@pytest.mark.parametrize("field", ["outcome", "save_status", "effects"])
def test_missing_record_key_is_rejected(field):
    run = _run()
    del run[field]
    with pytest.raises(GradingError, match=f"v2_good run 0: '{field}'"):
        _grade([run])


@pytest.mark.parametrize("outcome", ["REJECTED", "NOT_STARTED"])
def test_probe_style_record_that_never_ran_is_a_failed_answer_not_invalid_data(outcome):
    # probe.py emits these without "effects" when Kestra refuses the flow or the execution.
    run = {"outcome": outcome, "save_status": 422 if outcome == "REJECTED" else 200, "detail": "x"}
    rows, broken = _grade([run])
    assert broken
    assert _row(rows).startswith(f"| sequential_order | v2_good | {outcome == 'NOT_STARTED'} | SUCCESS / {outcome} |")


def test_missing_effects_is_still_invalid_when_the_flow_claims_to_have_run():
    run = {"outcome": "SUCCESS", "save_status": 200}
    with pytest.raises(GradingError, match="'effects' must be a list"):
        _grade([run])


def test_malformed_reference_record_is_rejected_and_named():
    ref = _run()
    del ref["outcome"]
    with pytest.raises(GradingError, match=r"sequential_order/v1 run 0: 'outcome'"):
        _grade([_run()], ref=[ref])


def test_record_that_is_not_an_object_is_rejected():
    with pytest.raises(GradingError, match="record must be an object"):
        _grade(["SUCCESS"])


def test_runs_that_are_not_a_list_are_rejected():
    with pytest.raises(GradingError, match="runs must be a list"):
        _grade(_run())


@pytest.mark.parametrize("variant", ["v2_Good", "v2-good", "v2good", "good", "v2_goodx", "v2_good_", "v2_good-x", "v2_ok", "v1"])
def test_unknown_variant_name_is_rejected_not_graded_as_bad(variant):
    with pytest.raises(GradingError, match="must match"):
        _grade([_run(effects=[])], variant=variant)


@pytest.mark.parametrize("name", ["v2_good", "sequential_order", "a/b/v2_good", "/v2_good", "sequential_order/", ""])
def test_new_key_without_exactly_one_slash_and_two_parts(name):
    with pytest.raises(GradingError, match="exactly one slash"):
        compare_runs({"sequential_order/v1": [_run()]}, {name: [_run()]})


@pytest.mark.parametrize("name", ["sequential_order", "a/b/v1", "/v1", "sequential_order/"])
def test_malformed_reference_key(name):
    with pytest.raises(GradingError, match="reference key"):
        compare_runs({name: [_run()]}, {})


def test_reference_variant_must_be_v1():
    with pytest.raises(GradingError, match="variant must be 'v1'"):
        compare_runs({"sequential_order/v2_good": [_run()]}, {})


def test_case_without_reference_is_rejected():
    with pytest.raises(GradingError, match=r"no reference 'other/v1'"):
        compare_runs({"sequential_order/v1": [_run()]}, {"other/v2_good": [_run()]})


@pytest.mark.parametrize("variant", ["v2_good", "v2_good_transmit_failed", "v2_bad_x", "v2_bad"])
def test_valid_variant_names_are_accepted(variant):
    _grade([_run()], variant=variant)


def test_bad_variant_matching_reference_is_flagged_but_valid_name_is_not_an_error():
    rows, broken = _grade([_run()], variant="v2_bad_copy")
    assert broken
    assert _row(rows) == "| sequential_order | v2_bad_copy | True | SUCCESS / SUCCESS | True | True |"


def test_bad_variant_with_wrong_effects_is_expected():
    _, broken = _grade([_run(effects=["a"])], variant="v2_bad_x")
    assert not broken


def _cli(tmp_path, old, new):
    paths = []
    for name, data in (("old.json", old), ("new.json", new)):
        p = tmp_path / name
        p.write_text(json.dumps(data))
        paths.append(str(p))
    return subprocess.run([sys.executable, "-m", "kmgym.compare", *paths], capture_output=True, text=True)


def test_main_exit_0_prints_report(tmp_path):
    r = _cli(tmp_path, {"sequential_order/v1": [_run()]}, {"sequential_order/v2_good": [_run()]})
    assert r.returncode == 0
    assert GOOD_ROW in r.stdout
    assert r.stderr == ""


def test_main_exit_1_when_a_case_is_broken(tmp_path):
    r = _cli(tmp_path, {"sequential_order/v1": [_run()]}, {"sequential_order/v2_good": [_run(effects=["c", "b", "a"])]})
    assert r.returncode == 1
    assert "| True | False |" in r.stdout
    assert r.stderr == ""


def test_main_exit_2_on_invalid_data(tmp_path):
    r = _cli(tmp_path, {"sequential_order/v1": [_run()]}, {"sequential_order/v2_Good": [_run()]})
    assert r.returncode == 2
    assert r.stderr.startswith("error: sequential_order/v2_Good: variant 'v2_Good' must match")
    assert r.stdout == ""


def _layout_problem(names):
    from kmgym.compare import _OBSERVED, _VARIANT

    names = [n for n in names if n != "upstream"]  # the trigger cases' upstream flow is not a variant
    for n in names:
        if n != "v1" and not (_VARIANT.match(n) or _OBSERVED.match(n)):
            return f"bad name {n}"
    if "v1" not in names:
        return "no v1"
    if not any(n.startswith(("v2_bad", "v2_observed")) for n in names):
        return "no v2_bad or v2_observed"
    if not any(n.startswith(("v2_good", "v2_observed")) for n in names):
        return "no v2_good or v2_observed"
    return None


def test_real_case_files_have_valid_names():
    dirs = [d for d in CASES.iterdir() if d.is_dir()]
    assert dirs
    for d in dirs:
        assert _layout_problem([f.stem for f in d.glob("*.yaml")]) is None, d


def test_case_layout_without_bad_or_observed_variant_is_rejected():
    assert _layout_problem(["v1", "v2_good"]) == "no v2_bad or v2_observed"
    assert _layout_problem(["v1", "v2_bad_x"]) == "no v2_good or v2_observed"
    assert _layout_problem(["v1", "v2_observed_x"]) is None


def test_upstream_is_allowed_in_the_layout_but_is_not_a_variant():
    assert _layout_problem(["upstream", "v1", "v2_observed_x"]) is None
    assert _layout_problem(["upstream", "v1"]) == "no v2_bad or v2_observed"
    assert _layout_problem(["upstream", "v1", "v2_good"]) == "no v2_bad or v2_observed"
    assert _layout_problem(["upstream_x", "v1", "v2_observed_x"]) == "bad name upstream_x"
    assert _layout_problem(["v1", "v2_observed_x", "upstream2"]) == "bad name upstream2"


@pytest.mark.parametrize("args", [["missing.json", "new.json"], ["bad.json", "new.json"], ["new.json"]])
def test_main_exit_2_on_unreadable_input(tmp_path, args):
    # A crash must not exit 1, or CI would read unreadable data as a broken migration.
    (tmp_path / "bad.json").write_text("{not json")
    (tmp_path / "new.json").write_text("{}")
    paths = [str(tmp_path / a) for a in args]
    r = subprocess.run([sys.executable, "-m", "kmgym.compare", *paths], capture_output=True, text=True)
    assert r.returncode == 2
    assert r.stderr.startswith("error: ")
    assert "Traceback" not in r.stderr


def _k2(negative=("NOT_TRIGGERED", []), effects=None):
    run = _run(effects=effects)
    run["negative"] = {"outcome": negative[0], "effects": list(negative[1])}
    return run


FIRED = ("SUCCESS", ["m x"])


def test_negative_that_stays_quiet_passes_and_adds_no_line():
    rows, broken = _grade([_k2(), _k2()], ref=[_k2(), _k2()])
    assert not broken
    assert rows == [rows[0], rows[1], GOOD_ROW]


@pytest.mark.parametrize("negative", [FIRED, ("SUCCESS", []), ("NOT_TRIGGERED", ["m x"]), ("FAILED", [])])
def test_good_variant_whose_negative_fires_in_any_repeat_is_broken(negative):
    rows, broken = _grade([_k2(), _k2(negative)], ref=[_k2()])
    assert broken
    assert rows[2:] == [GOOD_ROW, "negative fired: sequential_order/v2_good"]


@pytest.mark.parametrize("negative", [FIRED, ("SUCCESS", []), ("NOT_TRIGGERED", ["m x"])])
def test_reference_whose_negative_fires_breaks_the_case_even_for_observed_variants(negative):
    rows, broken = _grade([_k2()], variant="v2_observed_tool", ref=[_k2(), _k2(negative)])
    assert broken
    assert rows[2:] == ["| sequential_order | v2_observed_tool | negative upstream fired on the reference | | | |"]


def test_reference_negative_that_never_ran_is_not_accepted_as_quiet():
    rows, broken = _grade([_k2()], ref=[_k2(("REJECTED", []))])
    assert broken
    assert "negative upstream fired on the reference" in rows[2]


def test_bad_variant_that_differs_only_in_the_negative_is_noticed():
    _, broken = _grade([_k2(FIRED)], variant="v2_bad_x", ref=[_k2()])
    assert not broken
    _, broken = _grade([_k2()], variant="v2_bad_x", ref=[_k2()])
    assert broken


def test_observed_variant_whose_negative_fires_is_different():
    rows, broken = _grade([_k2(FIRED)], variant="v2_observed_tool", ref=[_k2()])
    assert not broken
    assert rows[3:] == ["negative fired: sequential_order/v2_observed_tool", "observed: sequential_order/v2_observed_tool: different"]


def test_rejected_variant_is_not_reported_as_a_fired_negative():
    run = {"outcome": "REJECTED", "save_status": 422, "negative": {"outcome": "REJECTED"}}
    rows, broken = _grade([run], variant="v2_observed_tool", ref=[_k2()])
    assert not broken
    assert rows[3:] == ["observed: sequential_order/v2_observed_tool: different"]


@pytest.mark.parametrize(
    "ref, runs",
    [
        ([_k2()], [_run()]),
        ([_k2()], [_k2(), _run()]),
        ([_k2(), _run()], [_k2()]),
        ([_run()], [_k2()]),
    ],
    ids=["variant_without", "one_repeat_without", "one_reference_without", "reference_without"],
)
def test_negative_on_only_some_records_of_a_case_is_rejected(ref, runs):
    with pytest.raises(GradingError, match="'negative' must be on every record"):
        _grade(runs, ref=ref)


@pytest.mark.parametrize(
    "negative, message",
    [
        (None, "'negative' must be an object"),
        ("NOT_TRIGGERED", "'negative' must be an object"),
        ({"effects": []}, "negative 'outcome' must be"),
        ({"outcome": "", "effects": []}, "negative 'outcome' must be"),
        ({"outcome": "NOT_TRIGGERED"}, "negative 'effects' must be"),
        ({"outcome": "NOT_TRIGGERED", "effects": "x"}, "negative 'effects' must be"),
        ({"outcome": "NOT_TRIGGERED", "effects": [1]}, "negative 'effects' must be"),
    ],
)
def test_malformed_negative_is_rejected(negative, message):
    with pytest.raises(GradingError, match=message):
        _grade([{**_run(), "negative": negative}], ref=[_k2()])


# Hashes of the report for committed runs, taken from compare.py before it learned about `negative`.
@pytest.mark.parametrize(
    "run, broken, digest",
    [
        ("2026-12-21_run50784414100", False, "af68241077897c99c82147fd3e5cd43649876f61cd47491266c15d96ea0f5767"),
        ("2026-12-21_run50848516171", True, "138249846f5f925903cd2b348cded61f69d79c0fb0289536ff1657254092a562"),
        ("2026-12-21_run50855266042", False, "b0b2a6bb19dbcaa172fbed22751ed26ff70d993312c2d9226f10ef19b2a4dc01"),
    ],
)
def test_report_for_data_without_negative_is_unchanged(run, broken, digest):
    folder = CASES.parent / "results" / run
    old, new = (json.loads((folder / f"{v}.json").read_text(encoding="utf-8")) for v in ("v1", "v2"))
    rows, got = compare_runs(old, new)
    assert got == broken
    assert hashlib.sha256("\n".join(rows).encode()).hexdigest() == digest


def test_observed_variant_that_differs_is_reported_and_does_not_fail_the_run():
    rows, broken = _grade([_run(effects=["a"])], variant="v2_observed_tool")
    assert not broken
    assert rows[2] == "| sequential_order | v2_observed_tool | True | SUCCESS / SUCCESS | False | False |"
    assert rows[3] == "observed: sequential_order/v2_observed_tool: different"


def test_observed_variant_that_matches_is_reported_and_does_not_fail_the_run():
    rows, broken = _grade([_run()], variant="v2_observed")
    assert not broken
    assert rows[2] == "| sequential_order | v2_observed | True | SUCCESS / SUCCESS | True | True |"
    assert rows[3] == "observed: sequential_order/v2_observed: same"


def test_observed_variant_with_other_end_state_or_unsaved_is_different():
    assert _grade([_run(outcome="FAILED")], variant="v2_observed_a")[0][3].endswith(": different")
    assert _grade([_run(save_status=422)], variant="v2_observed_a")[0][3].endswith(": different")


@pytest.mark.parametrize("variant", ["v2_obs", "v2_observedX", "v2_observed_", "v2_Observed", "v2_observed-x"])
def test_near_miss_of_observed_is_still_a_grading_error(variant):
    with pytest.raises(GradingError, match="must match"):
        _grade([_run()], variant=variant)


@pytest.mark.parametrize("broken", [
    {"outcome": "ERROR"},
    {"error": "execution search failed"},
    {"negative": {"outcome": "ERROR", "effects": []}},
])
def test_a_harness_error_is_never_graded_as_different(broken):
    good = _k2()
    with pytest.raises(GradingError, match="harness error"):
        compare_runs({"c/v1": [good, good]}, {"c/v2_observed": [good, {**good, **broken}]})


TIME_LIMIT_ROW = "| sequential_order | {} | time limit reached, no result | | | |"


@pytest.mark.parametrize("ref, runs", [
    ([_run("TIMEOUT")], [_run("TIMEOUT")]),
    ([_run("TIMEOUT")], [_run()]),
    ([_run()], [_run("TIMEOUT")]),
    ([_run()], [_run(), _run("TIMEOUT")]),
    ([_run()], [_run("SUCCESS+TIMEOUT")]),
])
def test_a_time_limit_is_never_a_verdict(ref, runs):
    rows, broken = _grade(runs, variant="v2_observed", ref=ref)
    assert (rows[2:], broken) == ([TIME_LIMIT_ROW.format("v2_observed")], False)
    rows, broken = _grade(runs, ref=ref)
    assert (rows[2:], broken) == ([TIME_LIMIT_ROW.format("v2_good")], True)


def test_a_time_limit_in_the_negative_is_never_a_verdict():
    quiet = {**_run(), "negative": {"outcome": "NOT_TRIGGERED", "effects": []}}
    cut_off = {**_run(), "negative": {"outcome": "TIMEOUT", "effects": []}}
    rows, broken = _grade([cut_off], variant="v2_observed", ref=[quiet])
    assert (rows[2:], broken) == ([TIME_LIMIT_ROW.format("v2_observed")], False)

"""The recorded result of the operator precedence change (kestra#16127), read from the raw run records."""
import json
import pathlib

from kmgym.precedence import CASES

RUN = pathlib.Path(__file__).parents[1] / "results/2026-12-23_run51333716967/precedence"
CHANGED = {"date_plain", "date_undefined_op", "upper_plain", "date_add_plain", "concat_plain", "plus_plain"}


def load(major):
    return json.loads((RUN / f"precedence-{major}.json").read_text(encoding="utf-8"))


def test_every_case_ran_on_both_versions():
    for records in (load("v1"), load("v2")):
        assert records.keys() == CASES.keys()
        assert all(r["outcome"] == "SUCCESS" and len(r["bodies"]) == 1 for r in records.values())


def test_predictions_held():
    for major, column in (("v1", 1), ("v2", 2)):
        for name, record in load(major).items():
            assert record["expression"] == CASES[name][0]
            assert CASES[name][column] in (None, record["got"])


def test_only_unbracketed_mixes_change_and_brackets_restore_1_3():
    v1, v2 = load("v1"), load("v2")
    assert {n for n in CASES if v1[n]["got"] != v2[n]["got"]} == CHANGED
    for plain, grouped in (("date_plain", "date_group_left"), ("upper_plain", "upper_group_left"),
                           ("date_add_plain", "date_add_group_left"), ("concat_plain", "concat_group"),
                           ("plus_plain", "plus_group")):
        assert v1[plain]["got"] == v1[grouped]["got"] == v2[grouped]["got"]

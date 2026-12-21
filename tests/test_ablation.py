import json
import subprocess
import sys
from pathlib import Path

import pytest

from kmgym.ablation import GRADERS, ablate, g0_saves, g1_same_state, g2_pinned_state, g3_same_effect_set, g4_same_effect_order
from kmgym.compare import GradingError, compare_runs

RESULTS = Path(__file__).resolve().parent.parent / "results" / "2026-12-21_run50784414100"


def _run(outcome="SUCCESS", save_status=200, effects=None):
    return {"outcome": outcome, "save_status": save_status, "effects": ["a", "b", "c"] if effects is None else effects}


def _data(runs, case="sequential_order", variant="v2_good", ref=None):
    return {f"{case}/v1": [_run()] if ref is None else ref}, {f"{case}/{variant}": runs}


def _verdict(grader, runs, **kw):
    old, new = _data(runs, **kw)
    return ablate(old, new)["verdicts"][next(iter(new))][grader]


# One hand-made record per grader: it passes the weaker grader and fails only this one.
def test_g0_accepts_a_wrong_but_saved_flow_and_rejects_an_unsaved_one():
    assert _verdict("G0", [_run(outcome="FAILED", effects=[])])
    assert not _verdict("G0", [_run(save_status=422)])
    assert not _verdict("G0", [_run(), _run(save_status=500)])


def test_g1_rejects_a_different_end_state_only():
    assert _verdict("G1", [_run(effects=["x"])])
    assert not _verdict("G1", [_run(outcome="FAILED")])


def test_g2_uses_the_pin_where_there_is_one():
    ref = [_run(outcome="WARNING")]
    assert _verdict("G1", [_run()], case="allow_failure", ref=ref) is False
    assert _verdict("G2", [_run()], case="allow_failure", ref=ref) is True
    assert _verdict("G2", [_run(outcome="WARNING")], case="allow_failure", ref=ref) is False
    assert _verdict("G2", [_run(outcome="FAILED")]) is False


def test_g3_ignores_order_g4_does_not():
    swapped = [_run(effects=["c", "b", "a"])]
    assert _verdict("G3", swapped)
    assert not _verdict("G4", swapped)
    assert not _verdict("G3", [_run(effects=["a", "b"])])
    assert not _verdict("G3", [_run(effects=["a", "b", "b", "c"])])  # multiset, not set


def test_graders_check_every_repeat():
    assert not _verdict("G4", [_run(), _run(effects=["a"])])
    assert not _verdict("G1", [_run(), _run(outcome="FAILED")])


@pytest.mark.parametrize("ref", [[], [_run(), _run(effects=["a", "c", "b"])], [_run(effects=[])]])
def test_unusable_reference_is_rejected_by_every_grader_that_needs_it(ref):
    for g in ("G1", "G2", "G3", "G4"):
        assert not _verdict(g, [_run()], ref=ref)
    assert _verdict("G0", [_run()], ref=ref)


def test_counts_split_good_and_bad():
    old = {"sequential_order/v1": [_run()]}
    new = {"sequential_order/v2_good": [_run()], "sequential_order/v2_bad_x": [_run(effects=["c", "b", "a"])]}
    r = ablate(old, new)
    assert r["counts"]["G0"] == {"bad_caught": 0, "bad_total": 1, "good_rejected": 0, "good_total": 1}
    assert r["counts"]["G4"] == {"bad_caught": 1, "bad_total": 1, "good_rejected": 0, "good_total": 1}


def test_invalid_data_is_a_grading_error_not_a_verdict():
    with pytest.raises(GradingError):
        ablate({"sequential_order/v1": [_run()]}, {"sequential_order/v2_Good": [_run()]})


def test_grader_ids_are_in_order():
    assert list(GRADERS) == ["G0", "G1", "G2", "G3", "G4"]
    assert [GRADERS[k] for k in GRADERS] == [g0_saves, g1_same_state, g2_pinned_state, g3_same_effect_set, g4_same_effect_order]


def _real():
    return json.loads((RESULTS / "v1.json").read_text(encoding="utf-8")), json.loads((RESULTS / "v2.json").read_text(encoding="utf-8"))


def test_g4_agrees_with_compare_runs_on_every_committed_variant():
    old, new = _real()
    verdicts = ablate(old, new)["verdicts"]
    assert len(verdicts) == 9
    for name, runs in new.items():
        _, broken = compare_runs(old, {name: runs})
        accepted = verdicts[name]["G4"]
        good = name.split("/")[1].startswith("v2_good")
        assert broken == (accepted != good), name


def test_ablation_on_the_committed_run():
    old, new = _real()
    counts = ablate(old, new)["counts"]
    got = {g: (c["bad_caught"], c["good_rejected"]) for g, c in counts.items()}
    assert got == {"G0": (0, 0), "G1": (1, 2), "G2": (1, 0), "G3": (3, 0), "G4": (4, 0)}
    assert all(c["bad_total"] == 4 and c["good_total"] == 5 for c in counts.values())


def test_main_prints_a_markdown_table():
    r = subprocess.run([sys.executable, "-m", "kmgym.ablation", str(RESULTS / "v1.json"), str(RESULTS / "v2.json")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "| G4 |" in r.stdout and "| sequential_order | v2_bad_default_concurrency |" in r.stdout


def test_main_exit_2_on_bad_usage_and_invalid_data(tmp_path):
    r = subprocess.run([sys.executable, "-m", "kmgym.ablation", "only-one"], capture_output=True, text=True)
    assert r.returncode == 2 and r.stderr.startswith("error: ")
    (tmp_path / "bad.json").write_text("[]")
    r = subprocess.run([sys.executable, "-m", "kmgym.ablation", str(tmp_path / "bad.json"), str(tmp_path / "bad.json")], capture_output=True, text=True)
    assert r.returncode == 2 and "Traceback" not in r.stderr

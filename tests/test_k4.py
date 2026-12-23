import json
import pathlib
import types

import pytest

yaml = pytest.importorskip("yaml")

from kmgym import compare, k1, k2, k4, probe  # noqa: E402

ROOT = pathlib.Path(__file__).parents[1] / k4.ROOT


class FakeKestra:
    """Starts an execution when `matches(body)` holds and the key is right, like a webhook with a condition."""

    def __init__(self, matches, miss=409, sends=True, found=True, delete=200, lost=False):
        self.matches, self.miss, self.sends, self.found = matches, miss, sends, found
        self.delete, self.lost, self.executions = delete, lost, []

    def call(self, method, path, body=None, content_type=None):
        if path.startswith("/executions/webhook/"):
            if "/wrong" in path or not self.found:
                return 404, {"message": "Webhook not found"}
            if not self.matches(body):
                return self.miss, ""
            execution = f"e{len(self.executions)}"
            if not self.lost:
                self.executions.append(execution)
            if self.sends:
                probe.RAW.append({"m": "kmgym_end", "body": "reached", "execution": execution})
            return 200, {"id": execution}
        if method == "GET":
            rows = [{"id": e, "state": {"current": "SUCCESS"}} for e in self.executions]
            return 200, {"results": rows, "total": len(rows)}
        return (self.delete, {}) if method == "DELETE" else (200, {})


def world(body):
    return body == b'{"hello":"world"}'


@pytest.fixture
def run(monkeypatch):
    now = [0.0]
    clock = types.SimpleNamespace(time=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s))
    for module in (probe, k4, k4.k3):
        monkeypatch.setattr(module, "time", clock)

    def go(*args, **kw):
        monkeypatch.setattr(probe, "call", FakeKestra(*args, **kw).call)
        return k4.run_case((ROOT / "webhook_expression_condition" / "v1.yaml").read_text(encoding="utf-8"), "k4-a")
    return go


def _verdict(old, new):
    rows, _ = compare.compare_runs({"a/v1": [old] * 2}, {f"a/{k4.OBSERVED}": [new] * 2})
    return rows[-1].rsplit(" ", 1)[1]


def test_only_the_matching_call_starts_and_the_status_is_kept_but_not_compared(run):
    old, new = run(world), run(world, miss=204)
    assert old["effects"] == ["match: 1 started SUCCESS sent kmgym_end reached", "other value: 0 started",
                              "key missing: 0 started", "no body: 0 started", "wrong key: 0 started"]
    assert [c["status"] for c in old["calls"]] == [200, 409, 409, 409, 404]
    assert [c["status"] for c in new["calls"]] == [200, 204, 204, 204, 404]
    assert _verdict(old, new) == "same"


@pytest.mark.parametrize("other", [
    {"matches": lambda body: True}, {"matches": lambda body: False},
    {"matches": lambda body: body is None or world(body)}, {"matches": world, "sends": False}])
def test_an_extra_a_missing_or_an_unfinished_execution_is_different(run, other):
    assert _verdict(run(world), run(**other)) == "different"


@pytest.mark.parametrize("fault", [{"found": False}, {"delete": 500}, {"lost": True}])
def test_a_harness_fault_is_an_error_and_never_a_result(run, fault):
    record = run(world, **fault)
    assert record["error"]
    with pytest.raises(compare.GradingError):
        compare.compare_runs({"a/v1": [record]}, {"a/v2_good": [record]})


def test_the_control_must_start_on_every_call_with_the_right_key(run):
    good, blind = run(lambda body: True), run(world)
    assert k4.control_problems({"control/v1": [good], "a/v1": [blind]}) == []
    assert len(k4.control_problems({"control/v1": [good, blind], "control/v2_good": [{"outcome": "REJECTED"}]})) == 2


def test_selection_needs_one_webhook_trigger_with_a_condition():
    source = (ROOT / "webhook_expression_condition" / "v1.yaml").read_text(encoding="utf-8")
    assert k4.selected(source)
    assert not k4.selected(k4.CONTROL_FLOW)
    assert not k4.selected(source + "\nvariables:\n  p: \"{{ secret('X') }}\"\n")


def test_the_committed_case_holds_the_rewrite_and_nothing_else_differs():
    folder = ROOT / "webhook_expression_condition"
    v1, v2 = (yaml.safe_load((folder / f"{name}.yaml").read_text(encoding="utf-8")) for name in ("v1", k4.OBSERVED))
    condition = v1["triggers"][0].pop("conditions")
    assert [condition[0]["expression"]] == [v2["triggers"][0].pop("when")]
    assert v1 == v2
    assert v1["tasks"][-1]["id"] == "kmgym_end"


def test_build_refuses_another_selection(tmp_path):
    (tmp_path / "pool.json").write_text(json.dumps([]))
    with pytest.raises(k2.BuildError, match="selection changed"):
        k4.build(tmp_path, tmp_path / "out")
    assert k1.adapt(k4.CONTROL_FLOW) == (ROOT / "control" / "v1.yaml").read_text(encoding="utf-8")


def test_the_committed_evidence_run_supports_the_k4_claim():
    # Counted from the raw records, not through compare.py, so the claim does not rest on the grader alone.
    run = pathlib.Path(__file__).parents[1] / "results" / "2026-12-23_run51359736616" / "k4"
    case = "webhook_expression_condition"
    for version, variant, control, miss in (("v1", "v1", "v1", 409), ("v2", k4.OBSERVED, "v2_good", 204)):
        data = json.loads((run / f"{version}.json").read_text(encoding="utf-8"))
        assert set(data) == {f"{case}/{variant}", f"control/{control}"}
        for key, started, status in ((f"{case}/{variant}", [1, 0, 0, 0, 0], [200, miss, miss, miss, 404]),
                                     (f"control/{control}", [1, 1, 1, 1, 0], [200, 200, 200, 200, 404])):
            assert len(data[key]) == 5 and not any("error" in r for r in data[key])
            for record in data[key]:
                calls = record["calls"]
                assert [c["call"] for c in calls] == ["match", "other value", "key missing", "no body", "wrong key"]
                assert [len(c["executions"]) for c in calls] == started
                assert [len(c["sent"]) for c in calls] == started
                assert [c["status"] for c in calls] == status
                assert {state for c in calls for state in c["executions"].values()} == {"SUCCESS"}

import json
import pathlib
import types

import pytest

yaml = pytest.importorskip("yaml")

from kmgym import compare, k2, k3, probe  # noqa: E402

ROOT = pathlib.Path(__file__).parents[1] / k3.ROOT
V1 = """\
id: a
namespace: n
tasks:
  - id: hello
    type: io.kestra.plugin.core.log.Log
    message: only "Mondays"

triggers:
  - id: monday
    type: io.kestra.plugin.core.trigger.Schedule
    cron: "0 11 * * *"
    conditions:
      - type: io.kestra.plugin.core.condition.DayWeek
        dayOfWeek: MONDAY
"""
V2 = V1[:V1.index("    conditions:")] + "    when: \"{{ dayOfWeek(trigger.date) == 'MONDAY' }}\"\n"
NOW = 1798000000.0  # 2026-12-23, after every window


def test_the_effect_carries_the_date_in_utc_and_the_message():
    adapted = k3.adapt(V1)
    task = yaml.safe_load(adapted)["tasks"][0]
    assert task["type"] == "io.kestra.plugin.core.http.Request"
    assert task["body"] == "{{ trigger.date | date('yyyy-MM-dd HH:mm', timeZone='UTC') }} only \"Mondays\""
    assert "&f={{ flow.id }}&x={{ execution.id }}" in task["uri"]
    assert adapted[adapted.index("\ntriggers:"):] == V1[V1.index("\ntriggers:"):]


@pytest.mark.parametrize("change, expected", [
    ("", True),
    ("\nerrors:\n  - id: e\n    type: io.kestra.plugin.jira.issues.Create\n", False),
    ("\nerrors:\n  - id: e\n    type: io.kestra.plugin.core.log.Log\n    message: x\n", True),
])
def test_selection(change, expected):
    assert k3.selected(V1 + change) is expected


def test_selection_needs_a_schedule_and_no_flow_trigger():
    assert not k3.selected(V1[:V1.index("triggers:")])
    assert not k3.selected(V1.replace("trigger.Schedule", "trigger.Webhook"))
    assert not k3.selected(V1 + "  - id: f\n    type: io.kestra.plugin.core.trigger.Flow\n")


@pytest.mark.parametrize("cron, name", [("0 11 * * MON", "daily"), ("0 8 1 * *", "daily"), ("@hourly", "hourly"),
                                        ("*/5 * * * *", "every_5_minutes")])
def test_the_window_depends_on_the_cron_only(cron, name):
    assert k3.window_of(cron) == name


def test_a_cron_without_a_fixed_window_is_refused():
    with pytest.raises(k2.BuildError, match="no window"):
        k3.window_of("*/7 * * * *")


def test_the_windows_hold_the_ticks_of_the_spec_and_none_on_an_edge():
    assert {name: len(k3.ticks(name)) for name in k3.WINDOWS} == {"daily": 62, "hourly": 168, "every_5_minutes": 96}
    for name, window in k3.WINDOWS.items():
        assert not {window.start[:16].replace("T", " "), window.end[:16].replace("T", " ")} & set(k3.ticks(name))


def _pool(tmp_path, v2=V2):
    for kind, text in (("inputs", V1), ("outputs", v2)):
        (tmp_path / kind).mkdir()
        (tmp_path / kind / "a.yaml").write_text(text, encoding="utf-8")
    (tmp_path / "pool.json").write_text(json.dumps([{"path": "a.yaml", "rewritten": True, "log": "exit=0\n"}]))
    return tmp_path


CASES = {"a.yaml": k3.Case("a", 9, 9)}


def test_build_writes_the_case_and_the_controls(tmp_path):
    out = tmp_path / "k3"
    k3.build(_pool(tmp_path), out, CASES, {}, {})
    assert (out / "a" / "v1.yaml").read_text(encoding="utf-8") == k3.adapt(V1)
    assert (out / "a" / "v2_observed_kestra_migrate.yaml").read_text(encoding="utf-8") == k3.adapt(V2)
    for name in k3.WINDOWS:
        v1, v2 = ((out / f"control_{name}" / f).read_text() for f in ("v1.yaml", "v2_good.yaml"))
        trigger = yaml.safe_load(v1)["triggers"][0]
        assert v1 == v2 and "when" not in trigger and k3.window_of(trigger["cron"]) == name


def test_build_refuses_another_selection_a_stray_file_and_a_rewrite_inside_a_task(tmp_path):
    pool, out = _pool(tmp_path), tmp_path / "k3"
    with pytest.raises(k2.BuildError, match="selection changed"):
        k3.build(pool, out, {}, {}, {})
    k3.build(pool, out, {}, {"a.yaml": "not for K3"}, {})
    assert "| a.yaml | | not for K3 |" in (out / "SAMPLE.md").read_text()
    k3.build(pool, out, CASES, {}, {})
    (out / "a" / "v2_good_x.yaml").write_text("x")
    with pytest.raises(k2.BuildError, match="v2_good_x"):
        k3.build(pool, out, CASES, {}, {})
    k3.build(pool, out, CASES, {}, {"a": {"v2_good_x.yaml"}})
    (pool / "outputs" / "a.yaml").write_text(V2.replace("Mondays", "Tuesdays"), encoding="utf-8")
    with pytest.raises(k2.BuildError, match="rewrite inside a sink"):
        k3.build(pool, out, CASES, {}, {"a": {"v2_good_x.yaml"}})


def test_the_committed_cases_are_the_selected_ones():
    assert len(k3.CASES) == 26 and len(k3.NOT_K3) == 5
    controls = {f"control_{name}" for name in k3.WINDOWS}
    assert {p.name for p in ROOT.iterdir() if p.is_dir()} == {c.name for c in k3.CASES.values()} | controls


def test_the_hand_written_controls_differ_from_the_tool_output_in_the_when_line_only():
    for case, files in k3.CONTROLS.items():
        observed = (ROOT / case / "v2_observed_kestra_migrate.yaml").read_text(encoding="utf-8").splitlines()
        for file in files:
            control = (ROOT / case / file).read_text(encoding="utf-8").splitlines()
            assert len(control) == len(observed)
            changed = [(a, b) for a, b in zip(observed, control) if a != b]
            assert len(changed) == 1 and all(line.startswith("    when: ") for line in changed[0])


class FakeKestra:
    """A server whose clock only moves when the harness sleeps. One tick per second, as on the real ones."""

    def __init__(self, dates, backfill_s=5, late=None, after_end=(), live=(), silent=(), save=200, backfill=200,
                 delete=200, starts=True):
        self.now, self.t0, self.deleted_at = NOW, None, None
        self.save, self.backfill, self.delete, self.starts = save, backfill, delete, starts
        self.backfill_s = backfill_s
        # (second, execution, date, state, sends a request)
        self.plan = [(i * 0.05, f"e{i}", d, "SUCCESS", True) for i, d in enumerate(dates)]
        self.plan += [(late[0], "late", late[1], "SUCCESS", True)] if late else []
        self.plan += [(backfill_s + 1 + i, f"p{i}", d, "SUCCESS", True) for i, d in enumerate(after_end)]
        self.plan += [(1, f"l{i}", d, "SUCCESS", True) for i, d in enumerate(live)]
        self.plan += [(1, f"s{i}", d, "FAILED", False) for i, d in enumerate(silent)]
        self.sent = set()
        self.requests = []

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds
        for at, execution, date, _, sends in self._started():
            if sends and execution not in self.sent:
                self.sent.add(execution)
                probe.RAW.append({"m": "hello", "body": f"{date} hi", "execution": execution, "flow": "f"})

    def _started(self):
        stop = self.now if self.deleted_at is None else self.deleted_at
        return [] if self.t0 is None else [p for p in self.plan if self.t0 + p[0] <= stop]

    def call(self, method, path, body=None, content_type=None):
        self.requests.append((method, path))
        if path == "/flows/validate":
            return 200, []
        if method == "POST":
            return self.save, {}
        if method == "PUT":
            self.t0 = self.now if self.starts else None
            return self.backfill, {}
        if method == "DELETE":
            self.deleted_at = self.now
            return self.delete, {}
        if path.startswith("/triggers/"):
            running = self.t0 is not None and self.now < self.t0 + self.backfill_s
            return 200, {"results": [{"triggerId": "monday", "backfill": {"start": "x"} if running else None}]}
        rows = [{"id": e, "state": {"current": state}} for _, e, _, state, _ in self._started()]
        if path.startswith("/executions?"):
            page = int(path.split("page=")[1].split("&")[0])
            return 200, {"total": len(rows), "results": rows[(page - 1) * 100:page * 100]}
        execution = path.rsplit("/", 1)[1]
        date = next(d for _, e, d, _, _ in self.plan if e == execution)
        variables = {"date": date.replace(" ", "T") + ":00Z"} if date else {}
        return 200, {"id": execution, "trigger": {"variables": variables}}


@pytest.fixture
def run(monkeypatch):
    def go(source=V2, major="v2", **kw):
        fake = FakeKestra(**kw)
        monkeypatch.setattr(probe, "RAW", [])
        monkeypatch.setattr(probe, "call", fake.call)
        for module in (probe, k3):
            monkeypatch.setattr(module, "time", types.SimpleNamespace(time=fake.time, sleep=fake.sleep))
        record = k3.run_flows([("a/x", k3.adapt(source), "f")], major)["a/x"][0]
        return record, fake
    return go


def test_a_record_holds_one_sorted_line_per_execution(run):
    record, fake = run(dates=["2025-12-08 11:00", "2025-12-01 11:00"])
    assert record["outcome"] == "SUCCESS"
    assert record["effects"] == ["2025-12-01 11:00 hi", "2025-12-08 11:00 hi", "backfill finished"]
    assert record["dates"] == ["2025-12-01 11:00", "2025-12-08 11:00"]
    assert fake.requests.count(("DELETE", "/flows/n/f")) == 1
    assert ("PUT", "/triggers/backfill/create") in fake.requests


def test_more_executions_than_one_page(run):
    dates = [f"2025-12-{1 + n // 24:02} {n % 24:02}:00" for n in range(168)]
    record, _ = run(dates=dates)
    assert record["dates"] == dates and "error" not in record


def test_1_3_starts_the_backfill_on_its_own_endpoint(run):
    _, fake = run(source=V1, major="v1", dates=["2025-12-01 11:00"])
    assert ("PUT", "/triggers") in fake.requests


def test_a_flow_that_never_fires_still_has_an_effect(run):
    record, _ = run(dates=[])
    assert (record["outcome"], record["effects"]) == ("NO_EXECUTION", ["backfill finished"])


def test_the_last_date_is_waited_for_when_the_backfill_is_already_gone(run):
    record, _ = run(dates=["2025-12-27 11:00"], backfill_s=40, late=(41, "2026-01-31 11:00"))
    assert record["dates"] == ["2025-12-27 11:00", "2026-01-31 11:00"]


def test_dates_after_the_window_are_counted_apart_only_with_a_when(run):
    after = ["2026-02-02 11:00", "2026-02-09 11:00"]
    record, _ = run(dates=["2025-12-01 11:00"], after_end=after)
    assert record["dates"] == ["2025-12-01 11:00"]
    assert record["after_end"] == after
    # On 1.3, or without `when`, that is not kestra#22366, so it must show as a difference.
    record, _ = run(source=V1, major="v1", dates=["2025-12-01 11:00"], after_end=after)
    assert record["dates"] == ["2025-12-01 11:00", *after]


def test_ticks_of_the_running_schedule_are_not_backfill(run):
    record, _ = run(dates=["2025-12-01 11:00"], live=["2027-01-01 11:00"])
    assert record["dates"] == ["2025-12-01 11:00"]
    assert (record["after_end"], record["live"]) == ([], ["2027-01-01 11:00"])


def test_an_execution_that_sent_nothing_is_shown(run):
    record, _ = run(dates=["2025-12-01 11:00"], silent=["2025-12-08 11:00", None])
    assert record["outcome"] == "FAILED+SUCCESS"
    assert record["effects"] == ["2025-12-01 11:00 hi", "2025-12-08 11:00 no request, FAILED",
                                 "no date, no request, FAILED", "backfill finished"]


def test_a_refused_flow_is_a_result(run):
    record, _ = run(dates=[], save=422)
    assert record["outcome"] == "REJECTED" and "error" not in record


@pytest.mark.parametrize("fault, message", [
    ({"backfill": 500}, "backfill was refused"),
    ({"starts": False}, "never started"),
    ({"backfill_s": 10 ** 6}, "did not end"),
    ({"delete": 500}, "not deleted"),
    ({"delete": 500, "backfill": 500}, "backfill was refused"),  # both fail: the first error is kept
])
def test_a_harness_fault_is_an_error_and_never_a_result(run, fault, message):
    record, _ = run(**{"dates": ["2025-12-01 11:00"], **fault})
    assert message in record["error"]
    with pytest.raises(compare.GradingError):
        compare.compare_runs({"a/v1": [record]}, {"a/v2_good": [record]})


class Steps:
    """Stands in for Backfill and writes down the order of the calls."""

    def __init__(self, source, flow_id, major):
        self.flow_id, self.polls, self.record, self.looks = flow_id, 0, {"id": flow_id}, 0

    def start(self):
        self.log.append(("save", self.flow_id))

    def registered(self):
        self.looks += 1
        return self.looks > int(self.flow_id[1:])  # f0 is registered at once, f3 on the fourth look

    def poll(self):
        self.log.append(("poll", self.flow_id))
        self.polls += 1
        return self.polls > int(self.flow_id[1:])

    def finish(self):
        self.log.append(("delete", self.flow_id))


@pytest.mark.parametrize("major", ["v1", "v2"])
def test_all_flows_are_registered_before_the_first_backfill_and_1_3_deletes_last(monkeypatch, major):
    Steps.log, clock = [], FakeKestra(dates=[])
    monkeypatch.setattr(k3, "Backfill", Steps)
    monkeypatch.setattr(k3, "time", types.SimpleNamespace(time=clock.time, sleep=lambda s: setattr(clock, "now", clock.now + s)))
    results = k3.run_flows([(f"c{n // 2}/x", V1, f"f{n}") for n in range(4)], major)
    assert results == {"c0/x": [{"id": "f0"}, {"id": "f1"}], "c1/x": [{"id": "f2"}, {"id": "f3"}]}
    steps = [step for step, _ in Steps.log]
    assert steps[:5] == ["save"] * 4 + ["poll"] and clock.now >= NOW + 3
    assert [f for step, f in Steps.log if step == "delete"] == ["f0", "f1", "f2", "f3"]
    # A flow deleted while others run took the 1.3.52 server down. On 2.1.1 it must go at once (kestra#22366).
    assert (steps[-4:] == ["delete"] * 4) == (major == "v1")


def test_more_flows_than_one_server_can_take_are_refused():
    with pytest.raises(ValueError, match="more shards"):
        k3.run_flows([(f"c{n}/v1", V1, f"f{n}") for n in range(k3.AT_ONCE + 1)], "v1")


def test_the_ci_shards_cover_every_variant_once_and_fit_on_a_server():
    jobs = yaml.safe_load((ROOT.parents[1] / ".github/workflows/k3.yml").read_text(encoding="utf-8"))["jobs"]
    indexes = jobs["run"]["strategy"]["matrix"]["index"]
    for major in ("v1", "v2"):
        parts = [k3.units(ROOT, major, 2, f"{i}/{len(indexes)}") for i in indexes]
        assert all(0 < len(part) <= k3.AT_ONCE for part in parts)
        ids = [flow_id for part in parts for _, _, flow_id in part]
        assert len(ids) == len(set(ids)) == 2 * len(probe.k2_units(ROOT, major))
        # `merge` wants both repeats of a variant in one file.
        assert sum(len({name for name, _, _ in part}) for part in parts) == len(probe.k2_units(ROOT, major))


def test_the_report_survives_a_case_without_records():
    rows = k3.report({"a/v1": [], "a/v2_observed_kestra_migrate": [_record(["2025-12-01 08:00"])]},
                     {"a.yaml": k3.Case("a", 1, 1)})
    assert "| a | v1 | 1 |  | **no** |" in rows[2]


def _record(dates, **kw):
    return {"save_status": 200, "outcome": "SUCCESS", "dates": dates, "after_end": [], "effects": dates, **kw}


def test_the_gate_wants_every_tick_exactly_once():
    good = {f"control_{name}/{variant}": [_record(k3.ticks(name))] for name in k3.WINDOWS
            for variant in ("v1", "v2_good")}
    assert k3.gate(good) == []
    for wrong in (k3.ticks("daily")[1:], k3.ticks("daily") + k3.ticks("daily")[:1]):
        assert k3.gate({**good, "control_daily/v1": [_record(wrong)]})
    del good["control_hourly/v2_good"]
    assert k3.gate(good) == ["control_hourly/v2_good: missing"]


def test_the_report_names_what_differs_and_whether_it_was_predicted():
    v1, v2 = ["2025-12-01 09:00"], ["2025-12-01 08:00", "2025-12-01 09:00"]
    results = {"a/v1": [_record(v1)] * 2, "a/v2_observed_kestra_migrate": [_record(v2, after_end=["2026-02-02 11:00"])] * 2}
    rows = k3.report(results, {"a.yaml": k3.Case("a", 1, 2)})
    assert rows[-2] == "| a | v1 | 1 | 1/1 | yes | | | 0/0 |"
    assert rows[-1] == "| a | v2_observed_kestra_migrate | 2 | 2/2 | yes | 1: 2025-12-01 08:00 | | 1/1 |"
    rows = k3.report(results, {"a.yaml": k3.Case("a", 1, 1)})
    assert "| **no** |" in rows[-1]


def test_no_hand_written_control_reads_a_leading_zero_as_octal():
    # Kestra's `number('INT')` is Integer.decode: "080000" throws and "070000" is 28672.
    for case, files in k3.CONTROLS.items():
        for name in files:
            when = yaml.safe_load((ROOT / case / name).read_text(encoding="utf-8"))["triggers"][0]["when"]
            assert "number('INT')" not in when or "date('1HHmmss'" in when, f"{case}/{name}"


def test_the_committed_evidence_run_supports_the_k3_claim():
    # Counted from the raw records, not through report() or compare.py, so the claim does not rest on them alone.
    run = pathlib.Path(__file__).parents[1] / "results" / "2026-12-23_run51326006321" / "k3"
    v1, v2 = (json.loads((run / f"{name}.json").read_text(encoding="utf-8")) for name in ("v1", "v2"))
    assert all(len(records) == 2 for records in [*v1.values(), *v2.values()])
    assert not any("error" in r for data in (v1, v2) for records in data.values() for r in records)

    def dates(data, key):
        first, second = (r["dates"] for r in data[key])
        assert first == second and len(first) == len(set(first))
        return set(first)

    for name, n in (("daily", 62), ("hourly", 168), ("every_5_minutes", 96)):
        assert len(dates(v1, f"control_{name}/v1")) == n and len(dates(v2, f"control_{name}/v2_good")) == n

    cases = {key.split("/")[0] for key in v1 if not key.startswith("control_")}
    old = {case: dates(v1, f"{case}/v1") for case in cases}
    new = {case: dates(v2, f"{case}/v2_observed_kestra_migrate") for case in cases}
    between = {"schedule_condition_timebetween", "sanity_schedule_condition_timebetween"}
    assert len(cases) == 26 and {c for c in cases if old[c] != new[c]} == between | {"schedule_workdays_not"}
    assert len({c.removeprefix("sanity_") for c in cases}) == 17
    assert {c for c in cases if not old[c]} == {"schedule_condition_datetimebetween",
                                                "sanity_schedule_condition_datetimebetween"}

    for case in between:
        assert (len(old[case]), len(new[case])) == (56, 63) and old[case] < new[case]
        assert {d[11:] for d in new[case] - old[case]} == {"06:00"}  # 08:00 at +02:00
    assert dates(v2, "schedule_condition_timebetween/v2_good_exclusive") == old["schedule_condition_timebetween"]
    workdays = "schedule_workdays_not"
    assert (len(old[workdays]), len(new[workdays])) == (43, 62) and old[workdays] < new[workdays]
    assert dates(v2, f"{workdays}/v2_good_not") == old[workdays]

    # Same dates is not the same effect: three more flows render `trigger.date` differently.
    def effects(data, key):
        first, second = (r["effects"] for r in data[key])
        assert first == second
        return first

    changed = {c for c in cases if effects(v1, f"{c}/v1") != effects(v2, f"{c}/v2_observed_kestra_migrate")}
    monday = {"every_monday", "sanity_every_monday"}
    assert changed == between | monday | {workdays, "taxi_trip_data"}
    for case in monday:
        assert [e.replace(".000000+", "+") for e in effects(v2, f"{case}/v2_observed_kestra_migrate")] == effects(
            v1, f"{case}/v1")
    assert "yellow_tripdata_2025-12.parquet" in effects(v1, "taxi_trip_data/v1")[0]
    assert "yellow_tripdata_2025-12-01T08:00:00.000000-05:00.parquet" in effects(
        v2, "taxi_trip_data/v2_observed_kestra_migrate")[0]

"""The flows of the Schedule trigger probe (spec 09), and how it judges a replay. No server is used here."""
import json
import pathlib
import types

import pytest
import yaml

from kmgym import k3, probe, schedules

CASES = [(group, name, case) for group, cases in schedules.GROUPS.items() for name, case in cases.items()]
NOW = 1798300000.0  # 2026-12-26, after every window


@pytest.mark.parametrize("major", ["v1", "v2"])
@pytest.mark.parametrize("group,name,case", CASES, ids=[f"{g}-{n}" for g, n, _ in CASES])
def test_every_case_is_a_flow_with_one_schedule_whose_calls_say_who_sent_them(group, name, case, major):
    source = schedules.source_of(getattr(case, major))
    flow = yaml.safe_load(source)
    assert [t["type"] for t in flow["triggers"]] == [k3.SCHEDULE]
    calls = [t for key in ("tasks", "errors", "afterExecution") for t in flow.get(key, []) if "uri" in t]
    assert calls
    for call in calls:
        assert "&f={{ flow.id }}&x={{ execution.id }}" in call["uri"]
        assert call["body"].startswith("{{ trigger.date | date('yyyy-MM-dd HH:mm', timeZone='UTC') }} ")
    known = {"count", *schedules.judge([], [])}
    assert set(case.expected[major]) <= known


def test_the_hand_written_flows_have_a_date_on_each_edge():
    assert schedules.SIX[0] == schedules.GROUPS["replay"]["edges"].start
    assert schedules.GROUPS["replay"]["edges"].end == "2025-12-29T06:00:00Z" not in schedules.SIX


def test_the_workflow_runs_every_group_on_both_versions():
    path = pathlib.Path(__file__).parents[1] / ".github/workflows/schedules.yml"
    matrix = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"]["run"]["strategy"]["matrix"]
    assert matrix == {"major": ["v1", "v2"], "group": list(schedules.GROUPS)}


@pytest.mark.parametrize("text", ["2025-12-29T01:00:00Z", "2025-12-29T02:00:00+01:00[Europe/Paris]",
                                  "2025-12-29T01:00:00.000000999Z", "2025-12-29T01:00:00.0Z"])
def test_a_time_is_read_as_kestra_writes_it(text):
    assert schedules.moment(text).timestamp() == 1766970000


def test_a_time_without_a_zone_is_refused():
    with pytest.raises(probe.HarnessError):
        schedules.moment("2025-12-29T01:00:00")


def _run(name, created, ended, hour):
    return {"id": name, "created": created, "ended": ended, "date": f"2025-12-29T{hour:02}:00:00Z", "state": "SUCCESS"}


def _call(execution, at, hour):
    return {"execution": execution, "at": at, "body": f"2025-12-29 {hour:02}:00 x", "flow": "f", "m": "x"}


def test_calls_inside_runs_that_do_not_overlap_are_clean():
    got = schedules.judge([_run("b", 13, 15, 1), _run("a", 10, 12, 0)], [_call("a", 11.5, 0), _call("b", 13, 1)])
    assert schedules.as_expected(got, {**schedules.CLEAN, "count": 2, "in_another_run": 0,
                                       "dates": ["2025-12-29T00:00:00Z", "2025-12-29T01:00:00Z"]})
    assert (got["smallest_gap_s"], got["smallest_spare_s"]) == (1, 0)


@pytest.mark.parametrize("runs,calls,wrong", [
    ([_run("a", 10, 12, 0), _run("b", 11.9, 15, 1)], [], {"overlaps": 1}),
    ([_run("a", 10, 12, 0)], [_call("a", 12.1, 0)], {"outside": 1}),
    ([_run("a", 10, 12, 0), _run("b", 13, 15, 1)], [_call("a", 14, 0)], {"outside": 1, "in_another_run": 1}),
    ([_run("a", 10, None, 0)], [], {"not_ended": 1}),
    ([_run("a", 10, 12, 0)], [_call("a", 11, 1)], {"other_date_in_call": 1}),
])
def test_what_time_alone_would_get_wrong_is_counted(runs, calls, wrong):
    got = schedules.judge(runs, calls)
    assert {key: got[key] for key in wrong} == wrong
    assert not schedules.as_expected(got, schedules.CLEAN)


def test_no_answer_is_never_as_expected():
    assert not schedules.as_expected(None, {})


class FakeKestra:
    """A server whose clock only moves when the probe sleeps. It keeps the executions of deleted flows."""

    def __init__(self, monkeypatch, dates=("2025-12-29T00:00:00Z", "2025-12-29T01:00:00Z"), after_end=(), save=200,
                 search=200):
        self.now, self.dates, self.after_end, self.save, self.search = NOW, dates, after_end, save, search
        self.rows, self.queue, self.windows, self.deleted, self.running = {}, [], [], 0, False
        monkeypatch.setattr(probe, "RAW", [])
        monkeypatch.setattr(probe, "call", self.call)
        clock = types.SimpleNamespace(time=lambda: self.now, sleep=self.sleep)
        for module in (probe, k3, schedules):
            monkeypatch.setattr(module, "time", clock)

    def sleep(self, seconds):
        self.now += seconds
        if not self.queue:
            self.running = False
            return
        date, execution = self.queue.pop(0), f"e{len(self.rows)}"
        self.rows[execution] = (date, self.now - 0.5, self.now)
        probe.RAW.append({"m": "x", "body": f"{date[:16].replace('T', ' ')} x", "execution": execution,
                          "flow": self.flow_id, "at": self.now - 0.2})

    def call(self, method, path, body=None, content_type=None):
        if path == "/flows/validate":
            return 200, []
        if method == "POST":
            self.flow_id = yaml.safe_load(body)["id"]
            return self.save, {}
        if method == "PUT":
            self.windows.append(json.loads(body)["backfill"])
            self.queue, self.running = [*self.dates, *self.after_end], True
            return 200, {}
        if method == "DELETE":
            self.deleted, self.queue = self.deleted + 1, []
            return 200, {}
        if path.startswith("/triggers/"):
            return 200, {"results": [{"triggerId": "schedule", "backfill": {} if not self.running else {"start": "x"}}]}
        if path.startswith("/executions?"):
            page = int(path.split("page=")[1].split("&")[0])
            rows = [{"id": e, "state": {"current": "SUCCESS"}} for e in self.rows]
            return self.search, {"total": len(rows), "results": rows[(page - 1) * 100:page * 100]}
        date, created, ended = self.rows[path.rsplit("/", 1)[1]]
        stamp = [schedules.dt.datetime.fromtimestamp(t, schedules.dt.timezone.utc).isoformat() for t in (created, ended)]
        return 200, {"trigger": {"variables": {"date": date}},
                     "state": {"current": "SUCCESS", "histories": [{"state": "CREATED", "date": stamp[0]},
                                                                   {"state": "SUCCESS", "date": stamp[1]}]}}


EDGES = schedules.GROUPS["replay"]["edges"]


def test_the_second_repeat_has_the_same_id_and_does_not_count_the_first(monkeypatch):
    server = FakeKestra(monkeypatch)
    records = [schedules.replay(EDGES, "v2") for _ in range(2)]
    assert [r["got"]["dates"] for r in records] == [list(server.dates)] * 2
    assert all(schedules.as_expected(r["got"], schedules.CLEAN) for r in records)
    assert [r["before"]["executions"] for r in records] == [0, 2]
    assert server.deleted == 2


def test_both_edges_are_requested_one_second_earlier_unless_the_case_says_no(monkeypatch):
    server = FakeKestra(monkeypatch)
    schedules.replay(EDGES, "v1")
    schedules.replay(schedules.GROUPS["replay"]["edges_not_shifted"], "v1")
    assert server.windows == [{"start": "2025-12-28T23:59:59Z", "end": "2025-12-29T05:59:59Z"},
                              {"start": EDGES.start, "end": EDGES.end}]


def test_a_date_on_the_end_is_an_extra_date_without_a_when(monkeypatch):
    server = FakeKestra(monkeypatch, dates=[*schedules.SIX, EDGES.end])
    got = schedules.replay(EDGES, "v2")["got"]
    assert got["dates"] == list(server.dates) and not schedules.as_expected(got, EDGES.expected["v2"])


def test_a_date_after_the_end_is_counted_apart_with_a_when(monkeypatch):
    FakeKestra(monkeypatch, dates=["2026-01-31T11:00:00Z"], after_end=["2026-02-01T00:00:00Z"])
    record = schedules.replay(schedules.GROUPS["time"]["workdays"], "v2")
    assert record["got"]["dates"] == ["2026-01-31T11:00:00Z"] and record["after_end"] == 1


def test_a_replay_with_too_many_dates_is_stopped_and_deleted(monkeypatch):
    start = schedules.moment("2025-12-01T00:00:00Z")
    dates = [(start + schedules.dt.timedelta(minutes=5 * n)).strftime(schedules.SECOND) for n in range(500)]
    server = FakeKestra(monkeypatch, dates=dates)
    record = schedules.replay(schedules.GROUPS["cut_off"]["cut_off"], "v1")
    assert record["cut_off_at"] == 201 and 201 <= record["got"]["count"] < 210
    assert server.deleted == 1


@pytest.mark.parametrize("fault,message", [({"search": 500}, "search failed: 500"), ({"save": 422}, "was refused: 422")])
def test_a_fault_gives_no_answer(monkeypatch, fault, message):
    FakeKestra(monkeypatch, **fault)
    record = schedules.replay(EDGES, "v2")
    assert record["got"] is None and message in record["error"]


def test_a_call_of_an_unknown_execution_gives_no_answer(monkeypatch):
    server = FakeKestra(monkeypatch)
    stray = {"m": "x", "body": "2025-12-29 00:00 x", "execution": "ghost", "flow": "schedules-one-call", "at": NOW}
    probe.RAW.append(stray)
    record = schedules.replay(EDGES, "v2")
    assert record["got"] is None and "ghost" in record["error"] and server.deleted == 1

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
    assert matrix.keys() == {"major", "run"} and matrix["major"] == ["v1", "v2"]
    repeats = {}
    for job in matrix["run"]:
        repeats.setdefault(job["group"], []).append(job["repeats"])
    both = [schedules.REPEATS]
    # One server per repeat for `rare`: 1.3.52 can shut down after its flow was deleted.
    assert repeats == {"replay": both, "time": both, "rare": [1] * schedules.REPEATS, "cut_off": both}
    assert repeats.keys() == schedules.GROUPS.keys()
    assert len({job["name"] for job in matrix["run"]}) == len(matrix["run"])  # the names of the artifacts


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


def test_a_call_after_the_end_belongs_to_the_run_that_started_last():
    runs = [_run("a", 10, 12, 0), _run("b", 15, 17, 1)]
    assert schedules.judge(runs, [_call("a", 14, 0), _call("b", 19, 1)])["not_last_started"] == 0
    assert schedules.judge(runs, [_call("a", 15.5, 0)])["not_last_started"] == 1
    assert schedules.judge(runs, [_call("a", 9, 0)])["not_last_started"] == 1


def test_no_answer_is_never_as_expected():
    assert not schedules.as_expected(None, {})


class FakeKestra:
    """A server whose clock only moves when the probe sleeps. It keeps the executions of deleted flows.

    `lag`: the trigger of a deleted flow goes this many seconds later, and takes the backfill of a new flow with it.
    """

    def __init__(self, monkeypatch, dates=("2025-12-29T00:00:00Z", "2025-12-29T01:00:00Z"), after_end=(), save=200,
                 search=200, lag=0):
        self.now, self.dates, self.after_end, self.save, self.search = NOW, dates, after_end, save, search
        self.rows, self.queue, self.windows, self.deleted, self.running = {}, [], [], 0, False
        self.lag, self.exists, self.old_until = lag, False, None
        monkeypatch.setattr(probe, "RAW", [])
        monkeypatch.setattr(probe, "call", self.call)
        clock = types.SimpleNamespace(time=lambda: self.now, sleep=self.sleep)
        for module in (probe, k3, schedules):
            monkeypatch.setattr(module, "time", clock)

    def sleep(self, seconds):
        self.now += seconds
        if self.old_until is not None and self.now >= self.old_until:
            self.old_until, self.queue = None, []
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
            self.flow_id, self.exists = yaml.safe_load(body)["id"], self.save < 300
            return self.save, {}
        if method == "PUT":
            self.windows.append(json.loads(body)["backfill"])
            self.queue, self.running = [*self.dates, *self.after_end], True
            return 200, {}
        if method == "DELETE":
            self.deleted, self.queue, self.exists = self.deleted + 1, [], False
            self.old_until = self.now + self.lag if self.lag else None
            return 200, {}
        if path.startswith("/triggers/"):
            if not self.exists and self.old_until is None:
                return 200, {"results": []}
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


@pytest.mark.parametrize("lag", [1, 7])
def test_a_flow_is_saved_again_only_when_its_old_trigger_is_gone(monkeypatch, lag):
    FakeKestra(monkeypatch, lag=lag)
    records = [schedules.replay(EDGES, "v1") for _ in range(2)]
    assert all(schedules.as_expected(r["got"], schedules.CLEAN) for r in records), records[1].get("error")
    assert [r["before"]["gone_s"] for r in records] == [0, lag]


def test_an_old_trigger_that_never_goes_gives_no_answer(monkeypatch):
    server = FakeKestra(monkeypatch, lag=10_000)
    schedules.replay(EDGES, "v1")
    record = schedules.replay(EDGES, "v1")
    assert record["got"] is None and "still has the trigger" in record["error"]
    assert len(server.windows) == 1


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


RESULTS = pathlib.Path(__file__).parents[1] / "results"
FIRST, SECOND = "2026-12-27_run52093608723", "2026-12-27_run52096461363"


def _recorded(run=FIRST):
    """Every repeat of a run: version, name of the case, number of the repeat, record."""
    for path in sorted((RESULTS / run / "schedules").glob("schedules-*.json")):
        for name, case in json.loads(path.read_text(encoding="utf-8")).items():
            for n, record in enumerate(case["repeats"], 1):
                yield path.stem.split("-")[1], name, n, record


def _judged(record):
    """Judged again from the raw records, because a key was added after the run."""
    ids = {run["id"] for run in record["runs"]["window"]}
    return schedules.judge(record["runs"]["window"], [c for c in record["calls"] if c["execution"] in ids])


def test_the_first_run_failed_only_where_an_old_trigger_was_left_on_1_3():
    found = {}
    for major, _, _, record in _recorded():
        left = bool(record["before"]["trigger"][1].count("'triggerId'"))
        found.setdefault((major, left), []).append(record["got"] is not None)
    count = {key: (sum(answers), len(answers)) for key, answers in found.items()}
    assert count == {("v1", False): (15, 15), ("v1", True): (4, 11), ("v2", False): (20, 20), ("v2", True): (6, 6)}


def test_the_first_run_had_no_overlap_and_the_last_started_run_always_sent_the_call():
    answered = [(name, record) for _, name, _, record in _recorded() if record["got"]]
    assert len(answered) == 45
    calls = 0
    for name, record in answered:
        got = _judged(record)
        assert {key: got[key] for key in record["got"]} == record["got"]
        assert (got["overlaps"], got["not_ended"], got["other_date_in_call"], got["not_last_started"]) == (0, 0, 0, 0)
        # Question 5: only the calls of `afterExecution` come after the end, and never in the next run.
        assert (got["outside"], got["in_another_run"]) == (6 if name == "after" else 0, 0)
        calls += len(record["calls"])
    assert calls == 2042


def test_the_end_of_a_window_is_included_on_2_1_when_it_is_not_shifted():
    dates = {(major, name, n): record["got"] and record["got"]["dates"] for major, name, n, record in _recorded()
             if name.startswith("edges")}
    assert dates["v1", "edges", 1] == dates["v1", "edges", 2] == schedules.SIX
    assert dates["v2", "edges", 1] == dates["v2", "edges", 2] == schedules.SIX
    assert dates["v2", "edges_not_shifted", 1] == dates["v2", "edges_not_shifted", 2] == [*schedules.SIX, EDGES.end]
    assert dates["v1", "edges_not_shifted", 1] is dates["v1", "edges_not_shifted", 2] is None


def test_the_server_works_after_a_replay_was_cut_off():
    for major, name, _, record in _recorded():
        if name == "cut_off":
            assert record["cut_off_at"] == 201
    controls = [r["got"]["dates"] for m, name, _, r in _recorded() if name == "control" and r["got"]]
    assert controls == [schedules.THREE] * 7


def test_the_second_run_answered_all_but_two_replays_on_1_3():
    failed = {(major, name, n): record["error"] for major, name, n, record in _recorded(SECOND) if not record["got"]}
    assert len(list(_recorded(SECOND))) == 52
    assert failed.keys() == {("v1", "cut_off", 1), ("v1", "date_range", 2)}
    # The server shut down while it removed the trigger of the deleted flow, so no wait can help.
    assert failed["v1", "date_range", 2] == "Remote end closed connection without response"
    log = (RESULTS / SECOND / "schedules/kestra-v1-rare-shutdown.log").read_text(encoding="utf-8")
    assert 'delete from triggers where "key"' in log and 'Timeout trying to lock table "TRIGGERS"' in log
    assert "Initiating shutdown" in log
    # An execution that ended while the flow was being deleted.
    assert "the search does not return" in failed["v1", "cut_off", 1]


def test_the_wait_for_an_old_trigger_worked_whenever_the_server_survived():
    waited = [record for major, _, _, record in _recorded(SECOND)
              if major == "v1" and "'triggerId'" in record["before"]["trigger"][1] and "gone_s" in record["before"]]
    assert len(waited) == 10 and all(record["got"] for record in waited)


def test_the_second_run_confirms_the_first():
    answered = [(name, record) for _, name, _, record in _recorded(SECOND) if record["got"]]
    calls = 0
    for name, record in answered:
        got = _judged(record)
        assert got == record["got"]
        assert (got["overlaps"], got["not_ended"], got["other_date_in_call"], got["not_last_started"]) == (0, 0, 0, 0)
        assert (got["outside"], got["in_another_run"]) == (6 if name == "after" else 0, 0)
        calls += len(record["calls"])
    assert (len(answered), calls) == (50, 1924)


def test_both_versions_include_the_end_of_a_window_that_is_not_shifted():
    dates = {(major, n): record["got"]["dates"] for major, name, n, record in _recorded(SECOND)
             if name == "edges_not_shifted"}
    assert dates == {(major, n): [*schedules.SIX, EDGES.end] for major in ("v1", "v2") for n in (1, 2)}

"""The midnight test: its zone, its flows, and how it counts and judges starts. No server is used here."""
import datetime
import json
import pathlib

import pytest
import yaml

from kmgym import midnight, probe, triggers

MIDNIGHT = 1_800_000_000 // 60 * 60
ALL = [1] * len(midnight.AFTER_S)


class Server:
    """`purge` is when ended windows are deleted, in seconds after midnight; None = they never get in the way."""

    def __init__(self, monkeypatch, purge=None, offset=None, lead=300, dead=False):
        self.clock, self.purge, self.dead = float(MIDNIGHT - lead), purge, dead
        self.offset = midnight.next_midnight(MIDNIGHT - midnight.LEAD_S)[1] if offset is None else offset
        self.saved, self.deleted, self.runs, self.n = [], [], {}, 0
        monkeypatch.setattr(probe, "call", self.call)
        monkeypatch.setattr(probe, "start_execution", self.start)
        monkeypatch.setattr(probe, "wait_state", lambda execution: "SUCCESS")
        monkeypatch.setattr(probe, "_downstream", lambda ns, flow: [r for r, (f, _) in self.runs.items() if f == flow])
        monkeypatch.setattr(probe, "_upstream_of", lambda run: self.runs[run][1])
        monkeypatch.setattr(probe, "delete_flow", lambda *key: self.deleted.append(key))
        monkeypatch.setattr(midnight.time, "sleep", self.sleep)
        monkeypatch.setattr(midnight.time, "time", lambda: self.clock)

    def sleep(self, seconds):
        self.clock += seconds

    def call(self, method, path, body=None, content_type=None):
        self.saved.append(yaml.safe_load(body))
        return 200, {}

    def start(self, namespace, flow_id, inputs=()):
        self.n += 1
        execution = f"e{self.n}"
        if flow_id == "midnight-zone":
            zone = datetime.timezone(datetime.timedelta(seconds=self.offset))
            probe.RAW.append({"m": "zone", "body": datetime.datetime.fromtimestamp(self.clock, zone).isoformat()})
        since = self.clock - MIDNIGHT
        blocked = self.purge is not None and 0 <= since < self.purge
        if flow_id.endswith("-fires") and not blocked and not self.dead:
            self.runs[f"run-{execution}"] = (flow_id.removesuffix("-fires"), execution)
        return 200, {"id": execution}


@pytest.mark.parametrize("now", [0, 59, 60, 1_799_999_999, 1_800_000_000.7, 1_800_030_000, 1_800_043_200, 1_800_080_000])
def test_the_zone_makes_the_chosen_minute_midnight(now):
    at, offset = midnight.next_midnight(now)
    assert midnight.LEAD_S - 1 < at - now <= midnight.LEAD_S + 60
    local = datetime.datetime.fromtimestamp(at, datetime.timezone(datetime.timedelta(seconds=offset)))
    assert (local.hour, local.minute, local.second) == (0, 0, 0)
    assert -12 * 3600 <= offset <= 12 * 3600


def test_the_name_of_the_zone():
    assert [midnight.zone_name(s) for s in (0, 5 * 3600 + 30 * 60, -(3 * 3600 + 60))] == ["GMT+00:00", "GMT+05:30", "GMT-03:01"]


@pytest.mark.parametrize("major", ["v1", "v2"])
def test_the_flows_use_the_default_window_and_wait_for_their_own_flow(major):
    for after in midnight.AFTER_S:
        (trigger,) = yaml.safe_load(midnight.flow(after, major))["triggers"]
        fires = yaml.safe_load(midnight.fires(after))
        assert "window" not in str(trigger).lower()
        (waits_for,) = trigger["dependsOn"] if major == "v2" else trigger["preconditions"]["flows"]
        assert (waits_for["namespace"], waits_for["flowId"]) == (fires["namespace"], fires["id"])


def test_a_server_without_the_gap(monkeypatch):
    server = Server(monkeypatch)
    record = midnight.run("v1", MIDNIGHT)
    assert record["got"] == {"before": ALL, "after": ALL, "other": 0} and record["problem"] is None
    assert len(server.deleted) == len(server.saved) == 2 * len(midnight.AFTER_S) + 2


def test_a_server_with_the_gap(monkeypatch):
    Server(monkeypatch, purge=40)
    record = midnight.run("v2", MIDNIGHT)
    assert record["got"] == {"before": ALL, "after": [0, 0, 0, 1, 1], "other": 0} and record["problem"] is None


def test_a_flow_that_never_starts_is_not_taken_for_the_gap(monkeypatch):
    Server(monkeypatch, dead=True, lead=400)
    assert "before midnight" in midnight.run("v2", MIDNIGHT)["problem"]


def test_a_server_in_another_zone_gives_no_answer(monkeypatch):
    server = Server(monkeypatch, offset=1800)
    record = midnight.run("v2", MIDNIGHT)
    assert record["got"] is None and "on the server" in record["error"]
    assert len(server.deleted) == 1


def test_a_run_that_is_late_gives_no_answer(monkeypatch):
    Server(monkeypatch, lead=5)
    record = midnight.run("v2", MIDNIGHT)
    assert record["got"] is None and "too late" in record["error"] and record["problem"] == "no answer"


@pytest.mark.parametrize("major, after, fine", [
    ("v1", [1, 1, 1, 1, 1], True), ("v1", [0, 1, 1, 1, 1], False), ("v2", [1, 1, 1, 1, 1], True),
    ("v2", [0, 0, 0, 0, 1], True), ("v2", [0, 0, 0, 0, 0], False), ("v2", [0, 1, 0, 1, 1], False), ("v2", [0, 1, 1, 1, 2], False)])
def test_what_contradicts_the_prediction(major, after, fine):
    assert (midnight.problem(major, {"before": ALL, "after": after, "other": 0}) is None) == fine


def test_starts_of_the_wrong_flow_are_not_counted():
    ids = {"before": list("abcde"), "after": list("fghij")}
    assert midnight.count(ids, {"r1": [3, "a"], "r2": [15, "a"], "r3": [3, None]}) == {
        "before": [1, 0, 0, 0, 0], "after": [0] * 5, "other": 2}


def test_the_workflow_runs_both_versions_three_times():
    text = (pathlib.Path(__file__).parents[1] / ".github/workflows/midnight.yml").read_text(encoding="utf-8")
    matrix = yaml.safe_load(text)["jobs"]["run"]["strategy"]["matrix"]
    assert matrix["run"] == [1, 2, 3] and [s["major"] for s in matrix["server"]] == ["v1", "v2"]


def test_the_recorded_run_misses_starts_only_on_2_and_only_until_the_loop_ran():
    folder = pathlib.Path(__file__).parents[1] / "results/2026-12-26_run51836764749/midnight"
    after = {}
    for path in sorted(folder.glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        major = path.stem.split("-")[1]
        assert midnight.problem(major, record["got"]) is None and record["silent_ended_s"] < -300
        after.setdefault(major, []).append(record["got"]["after"])
    assert after == {"v1": [ALL] * 3, "v2": [[0, 0, 0, 0, 1], [0, 0, 0, 0, 1], [0, 0, 1, 1, 1]]}

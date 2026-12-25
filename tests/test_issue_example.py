"""The run of the issue's own flows: how it counts and judges starts. No server is used here."""
import json
import pathlib

import pytest
import yaml

from kmgym import issue_example, probe, triggers


class Server:
    """Any ended execution opens a window of 5 s. An ended window blocks a start until the loop deletes it."""

    def __init__(self, monkeypatch, loop=60, replaces=False, late_start=False, dead=False):
        self.clock, self.loop, self.replaces, self.dead = 7.0, loop, replaces, dead
        self.opened, self.runs, self.saved, self.deleted, self.n = None, {}, [], [], 0
        self.late_start = late_start
        monkeypatch.setattr(probe, "call", self.call)
        monkeypatch.setattr(probe, "start_execution", self.start)
        monkeypatch.setattr(probe, "wait_state", lambda execution: "SUCCESS")
        monkeypatch.setattr(probe, "_downstream", lambda ns, flow: list(self.runs))
        monkeypatch.setattr(probe, "_upstream_of", self.runs.get)
        monkeypatch.setattr(probe, "delete_flow", lambda *key: self.deleted.append(key))
        monkeypatch.setattr(issue_example.time, "sleep", self.sleep)
        monkeypatch.setattr(issue_example.time, "time", lambda: self.clock)

    def sleep(self, seconds):
        self.clock += seconds

    def call(self, method, path, body=None, content_type=None):
        self.saved.append(yaml.safe_load(body))
        return 200, {}

    def start(self, namespace, flow_id, inputs=()):
        self.n += 1
        execution = f"e{self.n}"
        if self.opened is not None:
            ends = self.opened + 5
            deleted = (ends // self.loop + 1) * self.loop <= self.clock
            if deleted or (self.replaces and ends <= self.clock):
                self.opened = None
        blocked = self.opened is not None and self.opened + 5 <= self.clock
        if self.opened is None:
            self.opened = self.clock
        if flow_id == "upstream" and not self.dead:
            if not blocked:
                self.runs[f"run-{execution}"] = execution
            elif self.late_start:
                self.runs[f"run-{execution}"] = None
        return 200, {"id": execution}


def test_a_server_with_the_gap(monkeypatch):
    server = Server(monkeypatch)
    record = issue_example.run()
    assert record["problem"] is None
    assert [late for _, late in record["got"]["rounds"]] == [1, 1, 1]
    assert [soon for soon, _ in record["got"]["rounds"]].count(0) >= 2
    assert [flow["id"] for flow in server.saved] == ["upstream", "unrelated", "downstream"] and len(server.deleted) == 3


def test_a_server_that_replaces_ended_windows_contradicts_the_issue(monkeypatch):
    Server(monkeypatch, replaces=True)
    record = issue_example.run()
    assert record["got"] == {"rounds": [[1, 1]] * 3, "other": 0} and record["problem"] == "starts after 10 s: [1, 1, 1]"


def test_a_trigger_that_never_starts_is_not_taken_for_the_gap(monkeypatch):
    Server(monkeypatch, dead=True)
    assert "says nothing" in issue_example.run()["problem"]


def test_a_start_that_cannot_be_assigned_is_reported(monkeypatch):
    Server(monkeypatch, late_start=True)
    assert "belongs to no" in issue_example.run()["problem"]


def test_a_search_error_is_no_answer(monkeypatch):
    server = Server(monkeypatch)

    def broken(ns, flow):
        raise probe.HarnessError("execution search failed")
    monkeypatch.setattr(probe, "_downstream", broken)
    record = issue_example.run()
    assert record["got"] is None and record["problem"] == "no answer" and len(server.deleted) == 3


@pytest.mark.parametrize("soon, fine", [([0, 0, 0], True), ([0, 1, 0], True), ([1, 1, 0], False), ([0, 0, 2], False)])
def test_what_contradicts_the_prediction(soon, fine):
    assert (issue_example.problem({"rounds": [[n, 1] for n in soon], "other": 0}) is None) == fine


def test_the_recorded_run_shows_the_gap_on_all_three_servers():
    folder = pathlib.Path(__file__).parents[1] / "results/2026-12-26_run51840250392/issue-example"
    servers = {}
    for path in folder.glob("*.json"):
        record = json.loads(path.read_text(encoding="utf-8"))
        assert triggers.count(record["round_ids"], record["started_by"]) == record["got"] == {"rounds": [[0, 1]] * 3, "other": 0}
        assert issue_example.problem(record["got"]) is None and "delete_failed" not in record
        servers[path.stem.removeprefix("issue-example-")] = (record["database"], record["image"])
    assert {name: database for name, (database, _) in servers.items()} == {"h2": "h2", "postgres": "postgres", "develop": "h2"}
    # H2 and Postgres ran the same image, `develop` another one.
    assert servers["h2"][1] == servers["postgres"][1] != servers["develop"][1]

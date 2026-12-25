"""The flows of the Flow trigger probe (spec 08), and how it counts starts. No server is used here."""
import json
import pathlib

import pytest
import yaml

from kmgym import probe, triggers

RESULTS = pathlib.Path(__file__).parents[1] / "results"


class Server:
    """Starts the flow once after each run of the flow that should start it, unless told otherwise."""

    def __init__(self, monkeypatch, starts=lambda kind, n: int(kind == "fires"), itself=False):
        self.flows, self.runs, self.deleted = [], {}, []
        self.kinds = {"silent": 0, "fires": 0}
        self.starts, self.itself, self.clock = starts, itself, 0.0
        monkeypatch.setattr(probe, "call", self.call)
        monkeypatch.setattr(probe, "start_execution", self.start_execution)
        monkeypatch.setattr(probe, "wait_state", lambda execution: "SUCCESS")
        monkeypatch.setattr(probe, "_downstream", lambda namespace, flow_id: list(self.runs))
        monkeypatch.setattr(probe, "_upstream_of", self.runs.get)
        monkeypatch.setattr(probe, "delete_flow", lambda *key: self.deleted.append(key))
        monkeypatch.setattr(triggers.time, "sleep", self.sleep)
        monkeypatch.setattr(triggers.time, "time", lambda: self.clock)

    def sleep(self, seconds):
        self.clock += seconds

    def call(self, method, path, body=None, content_type=None):
        self.flows.append(yaml.safe_load(body))
        return 200, {}

    def start_execution(self, namespace, flow_id, inputs=()):
        kind = flow_id.rsplit("-", 1)[1]
        self.kinds[kind] += 1
        execution = f"{kind}{self.kinds[kind]}"
        for n in range(self.starts(kind, self.kinds[kind])):
            self.runs[f"run-{execution}-{n}"] = execution
            if self.itself:
                self.runs[f"again-{execution}-{n}"] = f"run-{execution}-{n}"
        return 200, {"id": execution}


@pytest.mark.parametrize("major", ["v1", "v2"])
@pytest.mark.parametrize("name", triggers.CASES)
def test_every_case_is_a_flow_with_one_flow_trigger(name, major):
    flow = yaml.safe_load(triggers.flow(name, major))
    (trigger,) = flow["triggers"]
    assert trigger["type"] == "io.kestra.plugin.core.trigger.Flow"
    assert "{" not in triggers.flow(name, major)
    assert ("dependsOn" in trigger or name == "control") if major == "v2" else "dependsOn" not in trigger
    fires = yaml.safe_load(triggers.upstream(name, "fires"))
    named = str(trigger)
    assert "-fires" not in named or fires["id"] in named
    if triggers.CASES[name][3] is None:
        return
    silent = yaml.safe_load(triggers.upstream(name, "silent"))
    assert (fires["namespace"], fires["tasks"]) != (silent["namespace"], silent["tasks"])


def test_the_control_is_the_same_text_for_both_versions():
    assert triggers.flow("control", "v1") == triggers.flow("control", "v2")


def test_a_flow_that_starts_once_per_round_is_as_wanted_and_is_deleted(monkeypatch):
    server = Server(monkeypatch)
    record = triggers.run_case("control", "v2")
    assert record["got"] == triggers.AS_WANTED
    assert len(server.deleted) == len(server.flows) == 3


def test_the_short_window_controls_use_the_trigger_of_window_short():
    # They differ from it only in the silent flow, or in the wait after it.
    for control in ("window_short_alone", "window_short_late"):
        assert triggers.CASES[control][:3] == triggers.CASES["window_short"][:3]
    assert triggers.CASES["window_short_late"][3] == triggers.CASES["window_short"][3]


def test_a_case_without_a_silent_flow_runs_only_the_other_one(monkeypatch):
    server = Server(monkeypatch)
    record = triggers.run_case("window_short_alone", "v2")
    assert record["got"] == triggers.FIRES_ONLY
    assert server.kinds == {"silent": 0, "fires": triggers.ROUNDS}
    assert len(server.deleted) == len(server.flows) == 2


def test_a_start_by_an_unknown_run_is_not_a_start_of_the_only_flow(monkeypatch):
    Server(monkeypatch)
    monkeypatch.setattr(probe, "_upstream_of", lambda execution: None)
    assert triggers.run_case("window_short_alone", "v2")["got"] == {"rounds": [[0]] * 3, "other": 3}


def test_only_the_late_case_waits_longer_than_the_cleanup_loop(monkeypatch):
    waits = {}
    for name in ("window_short", "window_short_late"):
        server = Server(monkeypatch)
        ended = []
        monkeypatch.setattr(probe, "start_execution", lambda *key: (ended.append(server.clock), server.start_execution(*key))[1])
        triggers.run_case(name, "v2")
        waits[name] = {fires - silent for silent, fires in zip(ended[::2], ended[1::2])}
    assert waits == {"window_short": {probe.NEGATIVE_WAIT_S}, "window_short_late": {75}}


def test_a_missed_round_is_seen(monkeypatch):
    Server(monkeypatch, starts=lambda kind, n: int(kind == "fires" and n != 2))
    assert triggers.run_case("control", "v2")["got"] == {"rounds": [[0, 1], [0, 0], [0, 1]], "other": 0}


def test_a_start_after_the_silent_flow_is_seen(monkeypatch):
    Server(monkeypatch, starts=lambda kind, n: 1)
    assert triggers.run_case("control", "v2")["got"] == {"rounds": [[1, 1]] * triggers.ROUNDS, "other": 0}


def test_two_starts_for_one_run_are_seen(monkeypatch):
    Server(monkeypatch, starts=lambda kind, n: 2 * (kind == "fires"))
    assert triggers.run_case("control", "v2")["got"]["rounds"] == [[0, 2]] * triggers.ROUNDS


def test_a_flow_that_starts_itself_is_seen(monkeypatch):
    Server(monkeypatch, itself=True)
    assert triggers.run_case("own_namespace", "v2")["got"] == {**triggers.AS_WANTED, "other": triggers.ROUNDS}


def test_a_search_error_gives_no_answer_and_not_a_missed_start(monkeypatch):
    server = Server(monkeypatch)

    def broken(namespace, flow_id):
        raise probe.HarnessError("execution search failed: 500")
    monkeypatch.setattr(probe, "_downstream", broken)
    record = triggers.run_case("control", "v2")
    assert record["got"] is None and "500" in record["error"]
    assert len(server.deleted) == 3


def test_a_flow_that_stays_on_the_server_gives_no_answer(monkeypatch):
    Server(monkeypatch)
    monkeypatch.setattr(probe, "delete_flow", lambda *key: {"flow": key[1], "status": 500})
    assert triggers.run_case("control", "v2")["got"] is None


def recorded(run):
    return ({name: record["got"] for name, record in
             json.loads((RESULTS / run / f"triggers/triggers-{major}.json").read_text(encoding="utf-8")).items()}
            for major in ("v1", "v2"))


def test_the_recorded_run_differs_only_for_the_short_window():
    v1, v2 = recorded("2026-12-26_run51831003296")
    assert v1 == dict.fromkeys(v1, triggers.AS_WANTED)
    assert v2 == {**v1, "window_short": {"rounds": [[0, 0]] * 3, "other": 0}}
    assert set(v1) == {"control", "window_day", "window_hour", "window_short", "own_namespace"}


def test_in_the_second_run_the_short_window_starts_alone_and_after_a_long_wait():
    v1, v2 = recorded("2026-12-26_run51833777288")
    assert set(v1) == set(v2) == {"control", "window_day", "window_hour", "window_short", "window_short_alone",
                                  "window_short_late", "own_namespace"}
    assert v1 == {**dict.fromkeys(v1, triggers.AS_WANTED), "window_short_alone": triggers.FIRES_ONLY}
    assert v2 == {**v1, "window_short": {"rounds": [[0, 0]] * 3, "other": 0}}

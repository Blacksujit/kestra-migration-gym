"""kmgym check for flows with a Flow trigger (spec 08), without Docker. The fakes of test_check.py, plus triggers."""
import json
import pathlib
import re

import pytest
from test_check import FLOW, World, run  # noqa: F401  (run is a fixture)

from kmgym import check, probe

OLD, NEW = check.OLD_IMAGE, check.NEW_IMAGE
TRIGGER = """triggers:
  - id: listen
    type: io.kestra.plugin.core.trigger.Flow
    conditions:
      - type: io.kestra.plugin.core.condition.ExecutionStatus
        in: [FAILED]
"""
ALERT = FLOW + TRIGGER
FIRES = "id: up\nnamespace: team.a\ntasks:\n  - id: fail\n    type: io.kestra.plugin.core.execution.Fail\n"
SILENT = FIRES.replace("team.a", "team.b")
SAME_ID = FIRES.replace("id: fail", "id: quiet")  # a silent file that differs from FIRES only in its content
ONCE = [("SUCCESS", ["alert-{up}"])]


class Triggers(World):
    """`starts[image][kind]` lists per round what `fires` or `silent` starts: (end state, calls), with an optional delay."""

    def __init__(self, old=(ONCE,), new=(ONCE,), old_silent=((),), new_silent=((),)):
        super().__init__()
        self.starts = {OLD: {"team.a/up": list(old), "team.b/up": list(old_silent)},
                       NEW: {"team.a/up": list(new), "team.b/up": list(new_silent)}}
        self.executions, self.control, self.search, self.started_at = {}, True, 200, []
        self.save_file, self.owner, self.n, self.deleted = (200, {}), None, 0, []
        self.update, self.upstreams, self.saves = (200, {}), {}, []

    def call(self, method, path, body=None, content_type=None):
        if (method, path) == ("POST", "/flows"):
            source = body.decode()
            if "id: control" in source:
                return 200, {}
            if "id: up" in source:
                return self.save_upstream(method, "team.b/up" if "team.b" in source else "team.a/up", source)
            if "id: ready" in source:
                self.executions, self.upstreams = {}, {}  # a new server
            return super().call(method, path, body, content_type)
        if method == "PUT":
            return self.save_upstream(method, path.removeprefix("/flows/"), body.decode())
        if method == "DELETE":
            self.deleted.append(path)
            return 200, {}
        if path.startswith("/executions?"):
            wanted = "control" if "flowId=control" in path else "mine"
            found = [{"id": i, "flowId": wanted, "namespace": "kmgym.ready" if wanted == "control" else "team.a"}
                     for i, e in self.executions.items() if e["flow"] == wanted and e["at"] <= self.now]
            self.arrive()
            return self.search, {"results": found, "total": len(found)}
        if method == "POST" and path.endswith("/ready"):
            if self.control:
                self.executions["c1"] = {"flow": "control", "at": self.now, "calls": []}
            return super().call(method, path, body, content_type)
        if method == "POST" and path.endswith("/up"):
            self.n += 1
            up, flow = f"up{self.n}x", path.removeprefix("/executions/")
            self.started_at.append((self.image, flow, self.now))
            self.states[up] = "FAILED"
            rounds = self.starts[self.image]["team.b/up" if "id: quiet" in self.upstreams[flow] else flow]
            for i, (state, calls, *delay) in enumerate(rounds.pop(0) if len(rounds) > 1 else rounds[0]):
                run_id = f"{up}-run{i}"
                self.states[run_id] = state
                self.executions[run_id] = {"flow": "mine", "at": self.now + sum(delay), "up": self.owner or up,
                                           "calls": [c.format(up=up, me=run_id) for c in calls]}
            self.arrive()
            return 200, {"id": up}
        execution = path.rsplit("/", 1)[1]
        if execution in self.executions and "up" in self.executions[execution]:
            return 200, {"state": {"current": self.states[execution]},
                         "trigger": {"variables": {"executionId": self.executions[execution]["up"]}}}
        return super().call(method, path, body, content_type)

    def save_upstream(self, method, key, source):
        """Like Kestra: POST refuses an id that exists, PUT one that does not."""
        self.saves.append((self.image, method, source))
        if (method == "POST") == (key in self.upstreams):
            return 422, {"message": f"wrong method {method}"}
        answer = self.save_file if method == "POST" else self.update
        if answer[0] < 300:
            self.upstreams[key] = source
        return answer

    def arrive(self):
        for execution in self.executions.values():
            if execution["at"] <= self.now and execution["calls"]:
                calls, execution["calls"] = execution["calls"], []
                self.end("SUCCESS", [f"/e?m={c}" for c in calls])


@pytest.fixture
def go(run, tmp_path):  # noqa: F811
    def start(world, *args, old=ALERT, new=ALERT, fires=FIRES, silent=SILENT):
        files = []
        for option, source in (("--fires", fires), ("--silent", silent)):
            if source is not None:
                (tmp_path / f"{option[2:]}.yaml").write_text(source, encoding="utf-8")
                files += [option, str(tmp_path / f"{option[2:]}.yaml")]
        return run(world, *files, *args, old=old, new=new)
    return start


def test_same_with_ids_replaced(go):
    code, out, _ = go(Triggers())
    assert code == 0 and out.endswith("verdict: same\n")
    assert "GET /e?m=alert-<upstream>" in out and "are not compared" in out and "Not tested" not in out


@pytest.mark.parametrize("new, message", [
    (Triggers(new=[[]]), "never started after --fires"),
    (Triggers(new_silent=[ONCE]), "started after --silent"),
    (Triggers(new_silent=[[("SUCCESS", [])], []]), "started after --silent"),
    (Triggers(new_silent=[[("SUCCESS", ["late"], 12)]]), "started after --silent"),
    (Triggers(new=[[], ONCE], new_silent=[ONCE]), "started after --silent"),
    (Triggers(new=[ONCE * 2]), "SUCCESS+SUCCESS"),
    (Triggers(new=[[*ONCE, ("SUCCESS", ["again"], 4)]]), "SUCCESS+SUCCESS"),
    (Triggers(new=[[("SUCCESS", ["other"])]]), "! GET /e?m=alert-<upstream>"),
    (Triggers(new=[[("FAILED", ["alert-{up}"])]]), "ended FAILED"),
])
def test_different(go, new, message):
    code, out, _ = go(new)
    assert code == 1 and message in out and out.endswith("verdict: different\n")


@pytest.mark.parametrize("world, message", [
    (Triggers(old=[[]]), "does not match its trigger"),
    (Triggers(old_silent=[ONCE]), "the original flow starts after --silent"),
    (Triggers(new=[[], ONCE]), "in 1 of 2 runs"),
    (Triggers(new=[[("SUCCESS", ["x"], 70)]]), "more than 60 s after --fires"),
    (Triggers(new=[[("RUNNING", ["x"])]]), "still RUNNING after 90 s"),
])
def test_no_verdict(go, world, message):
    code, out, err = go(world)
    assert (code, out) == (2, "") and message in err


@pytest.mark.parametrize("name, value, message", [
    ("control", False, "did not start on the test server"),
    ("save_file", (422, {"message": "bad file"}), "did not save up, a file for --fires or --silent: bad file"),
    ("owner", "stranger", "started by execution stranger"),
    ("search", 500, "execution search failed"),
])
def test_a_server_problem_is_no_verdict(go, monkeypatch, name, value, message):
    monkeypatch.setattr(probe.time, "sleep", lambda seconds: None)
    world = Triggers()
    setattr(world, name, value)
    code, out, err = go(world)
    assert (code, out) == (2, "") and message in err


def test_a_migrated_flow_that_is_refused_is_different(go):
    world = Triggers()
    world.save[NEW] = (422, {"detail": "no such trigger"})
    code, out, _ = go(world)
    assert code == 1 and "refused the migrated flow: no such trigger" in out


def test_without_silent_the_output_says_what_was_not_tested(go, tmp_path):
    code, out, _ = go(Triggers(), "--out", str(tmp_path / "kept"), silent=None)
    assert code == 0 and "Not tested: whether the flow starts when it should not" in out
    assert "negative" not in json.loads((tmp_path / "kept/v1.json").read_text())[0]


def test_the_control_flow_is_deleted_before_the_flow_is_saved(go):
    world = Triggers()
    go(world)
    assert world.deleted == ["/flows/kmgym.ready/control"] * 2


@pytest.mark.parametrize("repeats", [2, 3])
def test_two_files_with_one_id_are_saved_again_before_each_run(go, repeats):
    world = Triggers()
    code, out, _ = go(world, "--repeats", str(repeats), silent=SAME_ID)
    assert code == 0 and out.endswith("verdict: same\n")
    for image in (OLD, NEW):
        assert [save[1:] for save in world.saves if save[0] == image] == [
            ("POST", FIRES), *[("PUT", SAME_ID), ("PUT", FIRES)] * repeats]


@pytest.mark.parametrize("world, code, message", [
    (Triggers(new_silent=[ONCE]), 1, "started after --silent"),
    (Triggers(new=[[]]), 1, "never started after --fires"),
    (Triggers(old_silent=[ONCE]), 2, "the original flow starts after --silent"),
])
def test_two_files_with_one_id_are_told_apart(go, world, code, message):
    got, out, err = go(world, silent=SAME_ID)
    assert got == code and message in out + err


def test_a_file_that_cannot_be_saved_again_is_no_verdict(go):
    world = Triggers()
    world.update = (422, {"message": "bad file"})
    code, out, err = go(world, silent=SAME_ID)
    assert (code, out) == (2, "") and "did not save up, a file for --fires or --silent: bad file" in err


def test_files_with_their_own_ids_are_saved_once(go):
    world = Triggers()
    go(world)
    assert [save[1:] for save in world.saves] == [("POST", FIRES), ("POST", SILENT)] * 2


def windowed(length):
    return ALERT + f"    window:\n      lookback: {length}\n"


@pytest.mark.parametrize("old, new, wait", [
    (ALERT, ALERT, 10), (windowed("P1D"), windowed("PT1H"), 10), (windowed("PT2M30S"), ALERT, 10),
    (windowed("PT5S"), ALERT, 75), (windowed("PT0.5S"), ALERT, 70), (ALERT, windowed("PT5S"), 75), (windowed("PT5S"), windowed("PT1M"), 130)])
def test_the_wait_before_fires_covers_a_short_window_on_both_versions(go, old, new, wait):
    world = Triggers()
    code, _, err = go(world, old=old, new=new)
    assert code == 0 and (f"a wait of {wait} s" in err) == (wait > 10)
    at = {image: [t for i, _, t in world.started_at if i == image] for image in (OLD, NEW)}
    for times in at.values():
        # silent, fires, silent, fires; one more second until the silent flow counts as ended
        assert [times[1] - times[0], times[3] - times[2]] == [wait + 1] * 2


def test_without_silent_a_short_window_still_gets_its_wait_between_rounds(go):
    world = Triggers()
    go(world, old=windowed("PT5S"), silent=None)
    first, second = [t for image, _, t in world.started_at if image == NEW]
    assert second - first >= 75


TWO = ALERT + TRIGGER.split("\n", 1)[1].replace("listen", "second")
WITH_SCHEDULE = FLOW + "triggers:\n  - id: s\n    type: io.kestra.plugin.core.trigger.Schedule\n    cron: '@daily'\n"


@pytest.mark.parametrize("args, files, message", [
    ([], {"fires": None, "silent": None}, "needs --fires FILE"),
    ([], {"fires": None}, "needs --fires FILE"),
    ([], {"old": FLOW, "new": FLOW}, "neither flow has one"),
    ([], {"old": TWO}, "only a single one"),
    ([], {"new": WITH_SCHEDULE}, "has a Schedule trigger, so there is nothing to replay"),
    (["--input", "a=b"], {}, "--input cannot be used"),
    ([], {"silent": FIRES}, "the same flow"),
    ([], {"silent": FIRES.replace("id: up", "id: mine")}, "same namespace and id"),
    ([], {"fires": FIRES.replace("id: up", "id: mine")}, "same namespace and id"),
    ([], {"fires": FIRES + "inputs:\n  - id: a\n    type: STRING\n"}, "cannot have 'inputs'"),
    ([], {"silent": SILENT + TRIGGER}, "cannot have 'triggers'"),
    ([], {"fires": FLOW.replace("mine", "up")}, "cannot call http://localhost:9000/"),
    ([], {"fires": FIRES.replace("core.execution.Fail", "scripts.shell.Commands")}, "could touch a real service"),
    ([], {"old": ALERT.replace("condition.ExecutionStatus", "http.Trigger")}, "could touch a real service"),
    ([], {"fires": "a: ["}, "not valid YAML"),
])
def test_refused_before_docker_is_used(go, args, files, message):
    world = Triggers()
    code, _, err = go(world, *args, **files)
    assert code == 2 and message in err and world.commands == []


def test_a_condition_type_is_only_accepted_inside_the_trigger(go):
    outside = ALERT.replace("tasks:\n", "tasks:\n  - id: odd\n    type: io.kestra.plugin.core.condition.ExecutionStatus\n")
    assert "could touch a real service" in go(Triggers(), old=outside)[2]


@pytest.mark.parametrize("text, seconds", [("PT5S", 5), ("PT1M30S", 90), ("P1DT1H", 90000), ("pt10s", 10), ("P", None),
                                          ("{{ vars.w }}", None), ("PT0.5S", 0)])
def test_window_seconds(text, seconds):
    assert check.window_seconds({"triggers": [{"window": {"every": text}}]}) == seconds


def test_the_wait_and_the_loop_fit():
    assert check.WINDOW_GONE_S > 60 and check.SHORT_WINDOW_S == 150
    assert re.fullmatch(r"\d+", str(check.WINDOW_GONE_S))


# --- the records of CI run 52278303470 (spec 10) ----------------------------------------------------

RUN = pathlib.Path(__file__).resolve().parent.parent / "results" / "2026-12-28_run52278303470" / "dbt_test_after_run"


@pytest.mark.parametrize("migrated, same, last_line", [
    ("v2_author", True, "  ended SUCCESS                           ended SUCCESS"),
    ("v2_observed_kestra_migrate", False, "The migrated flow never started after --fires.")])
def test_the_real_upgrade_gives_the_same_verdict_again(migrated, same, last_line):
    old, new = (json.loads((RUN / migrated / f"{v}.json").read_text(encoding="utf-8")) for v in ("v1", "v2"))
    check.check_reference(old)
    found, lines = check.verdict(old, new)
    assert (found, lines[-1]) == (same, last_line)
    assert [len(old), len(new)] == [2, 2]
    assert {r["negative"]["outcome"] for r in old + new} == {"NOT_TRIGGERED"}

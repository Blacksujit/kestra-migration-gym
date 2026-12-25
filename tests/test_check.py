"""kmgym check without Docker: `docker` and the Kestra API are fakes, the recorder is the real one.

The same command against real servers runs in .github/workflows/check.yml.
"""
import http.client
import json
import pathlib
import re
import subprocess
import types
import urllib.error
import urllib.request
from email import message_from_bytes

import pytest

from kmgym import check, probe

ROOT = pathlib.Path(__file__).resolve().parent.parent
FLOW = """id: mine
namespace: team.a
tasks:
  - id: send
    type: io.kestra.plugin.core.http.Request
    uri: "http://localhost:9000/e?m=1"
"""


def flow_with(task):
    return FLOW + task


class World:
    """A fake Docker and a fake Kestra. `old` and `new` list, per run, (end state, calls to make)."""

    def __init__(self, old=(("SUCCESS", ["a", "b"]),), new=(("SUCCESS", ["a", "b"]),)):
        self.runs = {check.OLD_IMAGE: list(old), check.NEW_IMAGE: list(new)}
        self.now, self.commands, self.containers, self.envs = 0.0, [], {"kmgym-someone-elses": "x"}, []
        self.installed, self.daemon, self.ready, self.alive, self.reachable = True, True, True, True, True
        self.save = {check.OLD_IMAGE: (200, {}), check.NEW_IMAGE: (200, {})}
        self.start = {}  # image -> answer to every start of the flow, instead of running it
        self.on_start, self.forms = lambda: None, []
        self.saved, self.states, self.recorder, self.remove_fails = [], {}, None, False

    def docker(self, command, env=None, **_):
        assert command[0] == "docker"
        if not self.installed:
            raise FileNotFoundError("docker")
        self.commands.append(command[1:])

        def done(code=0, out="", err=""):
            return subprocess.CompletedProcess(command, code, out, err)
        verb = command[1]
        if not self.daemon:
            return done(1, err="Cannot connect to the Docker daemon")
        if verb == "run":
            name, self.image = command[command.index("--name") + 1], command[-3]
            self.containers[name], self.password = self.image, re.search(r'password: "(.*)"', env["KESTRA_CONFIGURATION"])[1]
            return done(out="id")
        if verb == "port":
            return done(out="127.0.0.1:5555\n")
        if verb == "inspect":
            return done(out="true" if self.alive else "false")
        if verb == "logs":
            return done(out=f"log of {self.image} {self.password}")
        if verb == "rm":
            if self.remove_fails:
                return done(1, err="daemon is busy")
            del self.containers[command[-1]]
        return done()

    def call(self, method, path, body=None, content_type=None):
        if path.startswith("/flows/search"):
            if not self.ready:
                raise ConnectionRefusedError("refused")
            return 200, {}
        if (method, path) == ("POST", "/flows"):
            source = body.decode()
            if "kmgym.ready" in source:
                return 200, {}
            self.saved.append(source)
            return self.save[self.image]
        if method == "POST":
            self.on_start()
            if path.endswith("/ready"):
                return 200, self.end("SUCCESS", ["/ready"] if self.reachable else [])
            self.forms.append((self.image, body, content_type))
            if self.image in self.start:
                return self.start[self.image]
            state, calls = self.runs[self.image].pop(0) if len(self.runs[self.image]) > 1 else self.runs[self.image][0]
            return 200, self.end(state, [f"/e?m={c}" for c in calls])
        return 200, {"state": {"current": self.states[path.rsplit("/", 1)[1]]}}

    def end(self, state, paths):
        for path in paths:
            port, token = self.recorder.server_address[1], self.recorder.token
            urllib.request.urlopen(f"http://127.0.0.1:{port}/{token}{path}", timeout=5).read()
        execution = f"e{len(self.states)}"
        self.states[execution] = state
        return {"id": execution}

    def sleep(self, seconds):
        self.now += seconds


@pytest.fixture
def run(monkeypatch, tmp_path, capsys):
    def go(world, *args, old=FLOW, new=FLOW):
        def recorder():
            world.recorder = check.Recorder("127.0.0.1")
            return world.recorder
        monkeypatch.setattr(check, "subprocess", types.SimpleNamespace(
            run=world.docker, TimeoutExpired=subprocess.TimeoutExpired))
        monkeypatch.setattr(check, "time", types.SimpleNamespace(time=lambda: world.now, sleep=world.sleep))
        monkeypatch.setattr(check, "start_recorder", recorder)
        monkeypatch.setattr(probe, "call", world.call)
        monkeypatch.setattr(probe, "BASE", probe.BASE)
        monkeypatch.setattr(probe, "AUTH", probe.AUTH)
        (tmp_path / "old.yaml").write_text(old, encoding="utf-8")
        (tmp_path / "new.yaml").write_text(new, encoding="utf-8")
        code = check.main(["check", str(tmp_path / "old.yaml"), str(tmp_path / "new.yaml"), *args])
        assert "kmgym-someone-elses" in world.containers
        if not world.remove_fails:
            assert len(world.containers) == 1, "a container was left behind"
        return (code, *capsys.readouterr())
    return go


# --- verdicts ---------------------------------------------------------------------------------------

def test_same(run):
    code, out, _ = run(World())
    assert code == 0 and out.endswith("verdict: same\n")
    assert "GET /e?m=a" in out


@pytest.mark.parametrize("new, marked", [
    ([("SUCCESS", ["b", "a"])], "! GET /e?m=a"),
    ([("SUCCESS", ["a"])], "! GET /e?m=b"),
    ([("FAILED", ["a", "b"])], "! ended SUCCESS"),
    ([("SUCCESS", ["a", "b"]), ("SUCCESS", ["a", "b", "c"])], "! -"),
])
def test_different_marks_the_first_difference(run, new, marked):
    code, out, _ = run(World(new=new))
    assert code == 1 and out.endswith("verdict: different\n")
    assert next(line for line in out.splitlines() if line.startswith("!")).startswith(marked)


def test_migrated_flow_refused_by_the_new_version_is_different_and_shows_why(run):
    world = World()
    world.save[check.NEW_IMAGE] = (422, {"message": "Invalid type: ForEach"})
    code, out, _ = run(world)
    assert code == 1 and "refused the migrated flow: Invalid type: ForEach" in out


def test_same_but_failed_is_pointed_out(run):
    code, out, _ = run(World(old=[("FAILED", ["a"])], new=[("FAILED", ["a"])]))
    assert code == 0 and "the original flow ended FAILED" in out


def test_control_characters_in_a_call_do_not_reach_the_terminal(run):
    _, out, _ = run(World(old=[("SUCCESS", ["%1b[31m"])], new=[("SUCCESS", ["%1b[31m"])]))
    assert "\x1b" not in out


# --- no verdict -------------------------------------------------------------------------------------

def attr(name, value):
    return lambda world: setattr(world, name, value)


def save(image, answer):
    return lambda world: world.save.update({image: answer})


@pytest.mark.parametrize("change, message", [
    (attr("installed", False), "Docker is not installed"),
    (attr("daemon", False), "Cannot connect to the Docker daemon"),
    (attr("ready", False), "was not ready after 300 s"),
    (lambda w: (attr("ready", False)(w), attr("alive", False)(w)), "stopped while starting"),
    (attr("reachable", False), "could not call the recorder"),
    (save(check.OLD_IMAGE, (422, {"message": "bad flow"})), "refused by the old version: bad flow"),
    (save(check.NEW_IMAGE, (500, "oops")), "could not save the flow: 500 oops"),
    (save(check.NEW_IMAGE, (401, "")), "could not save the flow: 401"),
    (lambda w: w.runs.update({check.OLD_IMAGE: [("SUCCESS", [])]}), "without calling the recorder"),
    (lambda w: w.runs.update({check.OLD_IMAGE: [("SUCCESS", ["a"]), ("SUCCESS", ["b"])]}), "different on each run"),
    (lambda w: w.runs.update({check.OLD_IMAGE: [("RUNNING", ["a"])]}), "still RUNNING after 90 s"),
    (lambda w: w.runs.update({check.NEW_IMAGE: [("PAUSED", ["a"])]}), "still PAUSED after 90 s"),
])
def test_no_verdict_says_why_and_cleans_up(run, change, message):
    world = World()
    change(world)
    code, out, err = run(world)
    assert (code, out) == (2, "")
    assert "no verdict: " in err and message in err


def test_both_flows_over_the_time_limit_is_not_same(run):
    code, out, _ = run(World(old=[("RUNNING", ["a"])], new=[("RUNNING", ["a"])]))
    assert (code, out) == (2, "")


def test_lost_connection_is_no_verdict(run):
    world = World()

    def drop():
        raise http.client.RemoteDisconnected("gone")
    world.on_start = drop
    code, _, err = run(world)
    assert code == 2 and "lost contact with" in err


def test_ctrl_c_removes_the_container(run):
    world = World()

    def interrupt():
        raise KeyboardInterrupt
    world.on_start = interrupt
    assert run(world)[0] == 130


def test_a_container_that_cannot_be_removed_is_reported_with_the_command(run):
    world = World()
    world.remove_fails = True
    code, _, err = run(world)
    assert code == 0 and "Run: docker rm -f -v kmgym-" in err


# --- the flow files ---------------------------------------------------------------------------------

BAD_FLOWS = [
    ("a: [", "not valid YAML"),
    ("- a", "is not a Kestra flow"),
    ("", "is not a Kestra flow"),
    ("id: x\ntasks: []\n", "needs a plain text 'namespace'"),
    ("id: ../x\nnamespace: a\n", "needs a plain text 'id'"),
    (flow_with("triggers:\n  - id: t\n    type: io.kestra.plugin.core.trigger.Schedule\n"), "'triggers' are not supported"),
    (flow_with("inputs:\n  - id: t\n    type: FILE\n"), "input 't' has type FILE"),
    (flow_with("inputs:\n  - id: t\n    type: SECRET\n"), "input 't' has type SECRET"),
    (flow_with("inputs:\n  - id: t\n    type: ARRAY\n    itemType: SECRET\n"), "input 't' has type SECRET"),
    (flow_with("inputs:\n  - id: t\n    type: STRING\n    defaults: \"{{ secret('K') }}\"\n"), "uses 'secret'"),
    (flow_with("  - id: sh\n    type: io.kestra.plugin.scripts.shell.Commands\n"), "sh (io.kestra.plugin.scripts.shell.Commands)"),
    (flow_with("errors:\n  - id: mail\n    type: io.kestra.plugin.notifications.mail.MailSend\n"), "could touch a real service"),
    (flow_with("  - id: sub\n    type: io.kestra.plugin.core.flow.Subflow\n"), "could touch a real service"),
    (flow_with("  - id: out\n    type: io.kestra.plugin.core.http.Request\n    uri: https://example.com/\n"), "calls 'https://example.com/'"),
    (flow_with("  - id: out\n    type: io.kestra.plugin.core.http.Request\n    uri: http://localhost:9000@example.com/\n"), "nothing real is called"),
    (flow_with("  - id: out\n    type: io.kestra.plugin.core.http.Request\n    uri: '{{ vars.u }}'\n"), "nothing real is called"),
    (flow_with("pluginDefaults:\n  - type: io.kestra.plugin.core.http.Request\n    values: {uri: 'https://example.com'}\n"), "nothing real is called"),
    (flow_with("  - id: l\n    type: io.kestra.plugin.core.log.Log\n    message: \"{{ secret('K') }}\"\n"), "uses 'secret'"),
    (flow_with("  - id: l\n    type: io.kestra.plugin.core.log.Log\n    message: \"{{ 1 ~ kv('K') }}\"\n"), "uses 'kv'"),
    (flow_with("  - id: l\n    type: io.kestra.plugin.core.log.Log\n    message: \"{{ http('https://example.com') }}\"\n"), "uses 'http'"),
    (flow_with("  - id: l\n    type: io.kestra.plugin.core.log.Log\n    message: \"{{ envs.x }}\"\n"), "uses 'envs'"),
    (FLOW.replace("http://localhost:9000/e?m=1", "http://localhost:90001/"), "nothing real is called"),
]


@pytest.mark.parametrize("source, message", BAD_FLOWS)
@pytest.mark.parametrize("side", ["old", "new"])
def test_a_flow_that_cannot_be_tested_safely_is_refused_before_docker_is_used(run, side, source, message):
    world = World()
    code, _, err = run(world, **{side: source})
    assert code == 2 and message in err
    assert world.commands == []


def test_an_original_that_never_calls_the_recorder_is_refused_early(run):
    world = World()
    code, _, err = run(world, old="id: a\nnamespace: b\ntasks:\n  - id: l\n    type: io.kestra.plugin.core.log.Log\n")
    assert code == 2 and "there is nothing to compare" in err and world.commands == []


def test_missing_file(capsys):
    assert check.main(["check", "no-such.yaml", "no-such.yaml"]) == 2
    assert "cannot read no-such.yaml" in capsys.readouterr().err


def test_allow_task_permits_only_the_named_type(run):
    shell = flow_with("  - id: sh\n    type: io.kestra.plugin.scripts.shell.Commands\n")
    assert run(World(), "--allow-task", "io.kestra.plugin.scripts.shell.Commands", old=shell, new=shell)[0] == 0
    assert run(World(), "--allow-task", "io.kestra.plugin.scripts.shell.Script", old=shell, new=shell)[0] == 2


@pytest.mark.parametrize("path", sorted([*ROOT.glob("tests/flows/*.yaml"), *(
    p for p in ROOT.glob("cases/*/v*.yaml") if p.parent.name != "flow_trigger_prefix")]), ids=lambda p: f"{p.parent.name}/{p.stem}")
def test_the_flows_of_this_repo_are_accepted(path):
    check.load_flow(path, check.ALLOWED)


@pytest.mark.parametrize("args", [["--repeats", "1"], ["--timeout", "0"], ["--repeats", "x"]])
def test_bad_options_are_refused(args):
    with pytest.raises(SystemExit) as error:
        check.main(["check", "a", "b", *args])
    assert error.value.code == 2


# --- inputs -----------------------------------------------------------------------------------------

WITH_INPUTS = flow_with("inputs:\n  - id: customer\n    type: STRING\n  - id: db.host\n    type: STRING\n    defaults: local\n")


def sent(world):
    """The fields of every start of the flow."""
    starts = []
    for image, body, content_type in world.forms:
        parts = message_from_bytes(b"Content-Type: " + content_type.encode() + b"\r\n\r\n" + body).get_payload()
        starts.append((image, [(p.get_param("name", header="content-disposition"), p.get_payload(decode=True).decode())
                               for p in parts]))
    return starts


@pytest.mark.parametrize("value", ["acme", "", "a=b", 'say "hi"', "two\r\nlines\n", "é ☃", "--probe--\r\n", "-x", " a "])
def test_the_same_inputs_go_to_both_versions_in_every_run(run, value):
    world = World()
    code, _, err = run(world, "--input", f"customer={value}", "--input", "db.host=far", old=WITH_INPUTS, new=WITH_INPUTS)
    assert code == 0 and "Inputs sent to both versions: customer, db.host\n" in err
    fields = [("customer", value), ("db.host", "far")]
    assert sent(world) == [(check.OLD_IMAGE, fields)] * 2 + [(check.NEW_IMAGE, fields)] * 2


def test_a_value_is_not_printed_by_the_command_or_given_to_docker(run):
    world = World()
    _, out, err = run(world, "--input", "customer=hunter2", old=WITH_INPUTS, new=WITH_INPUTS)
    assert "hunter2" not in out + err + str(world.commands)


def test_without_inputs_the_start_request_is_the_same_as_before(run):
    world = World()
    _, _, err = run(world)
    assert {start[1:] for start in world.forms} == {(b"--probe--\r\n", "multipart/form-data; boundary=probe")}
    assert "Inputs sent" not in err


RENAMED = WITH_INPUTS.replace("id: customer", "id: client")


@pytest.mark.parametrize("args, new, message", [
    (["--input", "custmer=acme"], WITH_INPUTS, "'custmer' is not an input of "),
    (["--input", "customer=acme"], RENAMED, "new.yaml. Its inputs are: client, db.host"),
    (["--input", "customer=acme"], FLOW, "new.yaml. Its inputs are: none"),
    (["--input", "customer=a", "--input", "customer=b"], WITH_INPUTS, "--input customer is given twice"),
    (["--input", "customer"], WITH_INPUTS, "needs NAME=VALUE"),
    (["--input", "=acme"], WITH_INPUTS, "'' is not an input of "),
    (["--input", "customer=\udcff"], WITH_INPUTS, "is not valid text"),
])
def test_wrong_input_options_are_refused_before_docker_is_used(run, args, new, message):
    world = World()
    code, _, err = run(world, *args, old=WITH_INPUTS, new=new)
    assert code == 2 and message in err and world.commands == []


# The answers of 1.3.52 and 2.1.1 in results/2026-12-25_run51825111130/inputs, shortened.
MISSING = {"message": "Invalid entity: Missing required input:customer"}
WRONG = {"detail": "Invalid value for input `limit`. Cause: Cannot convert value 'many' to Integer"}


def test_inputs_refused_by_the_old_version_are_no_verdict(run):
    world = World()
    world.start[check.OLD_IMAGE] = (422, MISSING)
    code, out, err = run(world, old=WITH_INPUTS, new=WITH_INPUTS)
    assert (code, out) == (2, "")
    assert "did not start the original flow: Invalid entity: Missing required input:customer. " in err
    assert "--input NAME=VALUE" in err


def test_inputs_refused_only_by_the_new_version_are_different_and_show_why(run):
    world = World()
    world.start[check.NEW_IMAGE] = (422, WRONG)
    code, out, _ = run(world, old=WITH_INPUTS, new=WITH_INPUTS)
    assert code == 1 and out.endswith("verdict: different\n")
    assert f"did not start the migrated flow: {WRONG['detail']}\n" in out


@pytest.mark.parametrize("image", [check.OLD_IMAGE, check.NEW_IMAGE])
@pytest.mark.parametrize("status", [401, 404, 500, 503])
def test_any_other_error_at_the_start_is_no_verdict(run, image, status):
    world = World()
    world.start[image] = (status, "oops")
    code, out, err = run(world, old=WITH_INPUTS, new=WITH_INPUTS)
    assert (code, out) == (2, "") and f"did not start the flow: {status} oops" in err


@pytest.mark.parametrize("section", ["inputs: 5\n", "inputs: [x]\n", "inputs: {a: b}\n", "inputs:\n"])
def test_a_malformed_inputs_section_is_left_to_kestra(run, section):
    world = World()
    world.save[check.NEW_IMAGE] = (422, {"detail": "Invalid inputs"})
    code, out, _ = run(world, new=flow_with(section))
    assert code == 1 and "refused the migrated flow: Invalid inputs" in out


# --- what is started and kept ------------------------------------------------------------------------

def test_the_server_is_local_only_and_the_password_is_not_on_the_command_line_or_in_the_log(run, tmp_path):
    world = World()
    run(world, "--out", str(tmp_path / "kept"))
    starts = [c for c in world.commands if c[0] == "run"]
    assert len(starts) == 2
    for command in starts:
        assert command[command.index("-p") + 1] == "127.0.0.1::8080"
        assert "--network" not in command and "-v" not in command
    assert len(world.password) > 20
    assert world.password not in str(world.commands)
    kept = {p.name: p.read_text(encoding="utf-8") for p in (tmp_path / "kept").iterdir()}
    assert sorted(kept) == ["kestra-v1.log", "kestra-v2.log", "v1.json", "v2.json"]
    assert all(world.password not in text for text in kept.values())
    assert json.loads(kept["v1.json"])[0]["effects"] == ["GET /e?m=a", "GET /e?m=b"]


def test_out_folder_with_files_is_not_overwritten(run, tmp_path):
    world = World()
    (tmp_path / "kept").mkdir()
    (tmp_path / "kept" / "v1.json").write_text("mine")
    code, _, err = run(world, "--out", str(tmp_path / "kept"))
    assert code == 2 and "is not empty" in err and world.commands == []
    assert (tmp_path / "kept" / "v1.json").read_text() == "mine"


def test_only_the_recorder_address_changes_in_the_flow(run):
    world = World()
    run(world)
    assert len(world.saved) == 2
    for saved in world.saved:
        assert re.sub(r"http://kmgym-recorder:\d+/[0-9a-f]{16}", "http://localhost:9000", saved) == FLOW


# --- the recorder -----------------------------------------------------------------------------------

@pytest.fixture
def recorder():
    server = check.Recorder("127.0.0.1")
    yield server
    server.shutdown()
    server.server_close()


def send(recorder, method, path, body=None, **kw):
    connection = http.client.HTTPConnection("127.0.0.1", recorder.server_address[1], timeout=5)
    connection.request(method, path, body, **kw)
    status = connection.getresponse().status
    connection.close()
    return status


def test_recorder_keeps_method_path_query_and_body(recorder):
    base = f"/{recorder.token}"
    assert send(recorder, "POST", f"{base}/orders?x=1", b'{"a": 1}') == 200
    assert send(recorder, "DELETE", f"{base}/orders/7") == 200
    assert send(recorder, "GET", base) == 200
    assert recorder.take() == ['POST /orders?x=1 {"a": 1}', "DELETE /orders/7", "GET /"]
    assert recorder.take() == []


def test_recorder_reads_a_chunked_body(recorder):
    assert send(recorder, "PUT", f"/{recorder.token}/a", iter([b"one ", b"two"]), encode_chunked=True) == 200
    assert recorder.take() == ["PUT /a one two"]


def test_equal_url_encodings_are_equal(recorder):
    for path in ("/a%20b?m=x+y", "/a%20b?m=x%20y"):
        send(recorder, "GET", f"/{recorder.token}{path}")
    assert len(set(recorder.take())) == 1


def test_calls_without_the_token_are_ignored(recorder):
    assert send(recorder, "GET", "/e?m=1") == 404
    assert recorder.take() == []


def test_a_call_that_cannot_be_recorded_is_no_verdict(recorder):
    assert send(recorder, "POST", f"/{recorder.token}/a", headers={"Content-Length": "99999999999"}) == 400
    with pytest.raises(check.NoVerdict, match="could not be recorded"):
        recorder.take()

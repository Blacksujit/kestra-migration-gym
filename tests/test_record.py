"""Spec 14: outside tasks become calls to the recorder, and nothing else in the flow changes."""
import json
import pathlib

import pytest
import yaml

from kmgym import check, record
from test_check import World, run  # noqa: F401, `run` is a fixture

ROOT = pathlib.Path(__file__).resolve().parent.parent
SLACK = "io.kestra.plugin.slack.notifications.SlackIncomingWebhook"
SHELL = "io.kestra.plugin.scripts.shell.Commands"
HEAD = "id: mine\nnamespace: team.a\n"
ONE = HEAD + f"""tasks:
  # before
  - id: tell
    type: {SLACK}
    url: "{{{{ secret('SLACK') }}}}"
    messageText: "{{{{ inputs.who ?? 'x' }}}}: done"
    channel: ops   # last
  # after
  - id: log
    type: io.kestra.plugin.core.log.Log
    message: yes
"""


def recorded(source, new=False):
    text, tasks = record.record(source, check.ALLOWED, new)
    return text, yaml.safe_load(text), {task.id: task for task in tasks}


def tasks(body, **kwargs):
    return recorded(HEAD + "tasks:\n" + body, **kwargs)


def refused(source, message, new=False):
    with pytest.raises(record.CannotRecord) as error:
        record.record(source, check.ALLOWED, new)
    assert message in str(error.value)


def load(tmp_path, source, new=False):
    path = tmp_path / "flow.yaml"
    path.write_text(source, encoding="utf-8")
    return check.load_flow(path, check.ALLOWED, [], new)


# --- what is sent -----------------------------------------------------------------------------------

def test_an_outside_task_becomes_a_request_and_the_rest_stays_as_written():
    text, flow, found = recorded(ONE)
    assert flow["tasks"][0] == {
        "id": "tell", "type": record.HTTP_REQUEST, "uri": "http://localhost:9000/tell", "method": "POST",
        "contentType": "text/plain",
        "body": "channel=ops\nmessageText={{ inputs.who ?? 'x' }}: done\nurl=<secret SLACK>"}
    assert text.startswith(ONE.split("  - id: tell")[0]) and text.endswith(ONE[ONE.index("   # last"):])
    assert found["tell"].type == SLACK and found["tell"].names == {"channel", "messageText", "url"}


def test_a_flow_without_outside_tasks_is_not_touched():
    source = (ROOT / "tests/flows/orders_v1.yaml").read_text(encoding="utf-8")
    assert record.record(source, check.ALLOWED, False) == (source, [])


def test_a_request_to_a_real_address_is_recorded_and_one_to_the_recorder_is_not():
    _, flow, found = tasks(f"  - {{id: a, type: {record.HTTP_REQUEST}, uri: 'https://example.com/x', method: PUT}}\n"
                           f"  - {{id: b, type: {record.HTTP_REQUEST}, uri: 'http://localhost:9000/x'}}\n")
    assert list(found) == ["a"]
    assert flow["tasks"][0]["body"] == "method=PUT\nuri=https://example.com/x"
    assert flow["tasks"][1]["uri"] == "http://localhost:9000/x"


def test_values_stay_as_written_and_null_is_left_out():
    _, flow, _ = tasks(f"  - id: a\n    type: {SHELL}\n    yes: no\n    day: 2025-01-02\n    n: 0x10\n    gone:\n"
                       "    none: {}\n    empty: []\n    list: [1, {b: x}]\n    text: |\n      one\n      two\n")
    assert flow["tasks"][0]["body"].split("\n") == [
        "day=2025-01-02", "empty=[]", "list[0]=1", "list[1].b=x", "n=0x10", "none={}", "text=one", "two", "", "yes=no"]


def test_a_task_without_properties_has_no_body():
    assert "body" not in tasks(f"  - id: a\n    type: {SHELL}\n")[1]["tasks"][0]


def test_what_decides_if_the_task_runs_is_kept_and_server_settings_are_left_out():
    _, flow, found = tasks(f"  - id: a\n    type: {SHELL}\n    runIf: \"{{{{ inputs.go }}}}\"\n    disabled: no\n"
                           "    retry: {type: constant, maxAttempts: 2}\n    timeout: PT5S\n    allowFailure: true\n"
                           "    workerGroup: {key: gpu}\n    version: 1.0.0\n    commands: [ls]\n")
    task = flow["tasks"][0]
    assert {k: task[k] for k in ("runIf", "disabled", "retry", "timeout", "allowFailure")} == {
        "runIf": "{{ inputs.go }}", "disabled": False, "retry": {"type": "constant", "maxAttempts": 2},
        "timeout": "PT5S", "allowFailure": True}
    assert task["body"] == "commands[0]=ls" and "workerGroup" not in task
    assert found["a"].left_out == ("version", "workerGroup")


@pytest.mark.parametrize("value, sent", [
    ("{{ secret('A') }}", "<secret A>"),
    ('{{secret("A")}}', "<secret A>"),
    ("Bearer {{ kv('A') }}", "Bearer <kv A>"),
    ("{{ envs.a }}/{{ globals.b.c }}", "<envs.a>/<globals.b.c>"),
    ("{{ workingDir }}/x > {{ outputFiles.y }}", "<workingDir>/x > <outputFiles.y>"),
])
def test_values_that_only_the_real_server_has_are_sent_by_name(value, sent):
    assert tasks(f"  - id: a\n    type: {SHELL}\n    v: {json.dumps(value)}\n")[1]["tasks"][0]["body"] == f"v={sent}"


@pytest.mark.parametrize("value", [
    "{{ secret('A') | upper }}", "{{ kv('A', errorOnMissing=false) }}", "{{ http('https://example.com') }}",
    "{{\nsecret('A') ~ 1 }}", '{{ read("a.txt") }}', "{{ 1 ~ envs.a }}",
])
@pytest.mark.parametrize("key", ["v", "runIf"])
def test_any_other_use_is_refused(tmp_path, key, value):
    source = HEAD + f"tasks:\n  - id: a\n    type: {SHELL}\n    {key}: {json.dumps(value)}\n"
    with pytest.raises(check.NoVerdict, match="which the test server does not have"):
        load(tmp_path, source)


# --- where it is ------------------------------------------------------------------------------------

TASK = f"{{id: ID, type: {SHELL}, commands: [ls]}}"


@pytest.mark.parametrize("section", [
    f"tasks:\n- id: ID\n  type: {SHELL}\n  commands:\n  - ls",
    f"tasks:\n- id: ID\n  type: {SHELL}\n  commands:\n  - ls\n\n\nvariables: {{a: 1}}\n",
    f"tasks: [{TASK}, {{id: l, type: io.kestra.plugin.core.log.Log, message: x}}]\n",
    f"tasks:\n  - id: f\n    type: io.kestra.plugin.core.flow.ForEach\n    values: [1]\n    tasks:\n      - {TASK}\n",
    f"tasks:\n  - id: f\n    type: io.kestra.plugin.core.flow.If\n    condition: x\n    then:\n      - id: ID\n        type: {SHELL}\n        s: |\n          a\n\n    else:\n      - {{id: l, type: io.kestra.plugin.core.log.Log, message: x}}\n",
    f"tasks:\n  - id: f\n    type: io.kestra.plugin.core.flow.Switch\n    value: x\n    cases:\n      yes:\n        - {TASK}\n",
    f"tasks:\n  - id: f\n    type: io.kestra.plugin.core.flow.Switch\n    value: x\n    defaults:\n      - {TASK}\n",
    f"tasks:\n  - id: f\n    type: io.kestra.plugin.core.flow.Dag\n    tasks:\n      - task:\n          id: ID\n          type: {SHELL}\n        dependsOn: [x]\n",
    f"tasks: []\nerrors:\n  - {TASK}\n", f"tasks: []\nfinally:\n  - {TASK}\n", f"tasks: []\nafterExecution:\n  - {TASK}\n",
])
@pytest.mark.parametrize("crlf", [False, True])
def test_every_place_where_a_task_can_be(tmp_path, section, crlf):
    source = HEAD + section.replace("ID", "deep")
    path = tmp_path / "flow.yaml"
    path.write_bytes((source.replace("\n", "\r\n") if crlf else source).encode())
    found = []
    text, _ = check.load_flow(path, check.ALLOWED, found)
    assert [task.id for task in found] == ["deep"] and SHELL not in text and "localhost:9000/deep" in text


def test_a_task_in_an_unknown_place_is_still_refused(tmp_path):
    source = HEAD + f"tasks:\n  - id: l\n    type: io.kestra.plugin.core.log.Log\n    message: x\n    odd:\n      - {TASK}\n"
    with pytest.raises(check.NoVerdict, match="could touch a real service"):
        load(tmp_path, source)


# --- refused ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("expression", [
    "{{ outputs.a.uri }}", "{{ outputs['a'].uri }}", '{{ outputs["a"]["uri"] }}', "{{ outputs[inputs.x].uri }}",
    "{{ outputs | json }}", "{% if outputs.a.code == 0 %}x{% endif %}", "{{ {'k': {'l': 1}} ~ outputs.a.x }}",
    "{{ outputs.dir.outputFiles.x }}",
])
def test_a_flow_that_reads_the_output_of_a_recorded_task_is_refused(expression):
    refused(HEAD + f"tasks:\n  - id: dir\n    type: io.kestra.plugin.core.flow.WorkingDirectory\n    tasks:\n"
            f"      - {TASK.replace('ID', 'a')}\n  - id: b\n    type: io.kestra.plugin.core.log.Log\n"
            f"    message: {json.dumps(expression)}\n", "outputs")


@pytest.mark.parametrize("expression", [
    "{{ outputs.other.value }}", "{{ trigger.outputs.a }}", "outputs.a in plain text", "{{ outputs['other'].value }}"])
def test_other_outputs_are_fine(expression):
    assert tasks(f"  - {TASK.replace('ID', 'a')}\n  - id: b\n    type: io.kestra.plugin.core.log.Log\n"
                 f"    message: {json.dumps(expression)}\n")[2].keys() == {"a"}


@pytest.mark.parametrize("body, message", [
    (f"  - id: a\n    type: com.acme.Group\n    tasks:\n      - {TASK}\n", "holds other tasks"),
    (f"  - id: a\n    type: {SHELL}\n    <<: {{x: 1}}\n", "merge key"),
    (f"  - id: l\n    type: io.kestra.plugin.core.log.Log\n    message: &m hi\n  - id: a\n    type: {SHELL}\n    x: *m\n", "alias"),
    (f"  - id: a\n    type: {SHELL}\n    x: &m hi\n  - id: l\n    type: io.kestra.plugin.core.log.Log\n    message: *m\n", "without changing"),
    (f"  - &t\n    id: a\n    type: {SHELL}\n  - *t\n", "alias"),
    (f"  - id: a\n    type: {SHELL}\n    x: &c [*c]\n", "alias"),
    (f"  - id: a/../b\n    type: {SHELL}\n", "plain text 'id'"),
    (f"  - type: {SHELL}\n", "plain text 'id'"),
])
def test_what_cannot_be_recorded_is_refused(body, message):
    refused(HEAD + "tasks:\n" + body, message)


# --- pluginDefaults ---------------------------------------------------------------------------------

def with_defaults(defaults, task="    own: 1\n", more=""):
    return HEAD + f"tasks:\n  - id: a\n    type: {SHELL}\n{task}{more}pluginDefaults:\n{defaults}"


def body(source):
    return recorded(source)[1]["tasks"][0]["body"].split("\n")


def test_defaults_of_the_original_are_merged_and_taken_out():
    source = with_defaults(f"  - type: {SHELL}\n    values:\n      own: 2\n      runner: docker\n      timeout: PT9S\n")
    _, flow, _ = recorded(source)
    assert flow["pluginDefaults"] == [] and flow["tasks"][0]["timeout"] == "PT9S"
    assert body(source) == ["own=1", "runner=docker"]


@pytest.mark.parametrize("defaults, task, sent", [
    (f"- type: {SHELL}\n  forced: true\n  values: {{own: 2}}\n", "    own: 1\n", ["own=2"]),
    ("- type: io.kestra.plugin.scripts\n  values: {env: {A: 1, B: 2}}\n", "    env: {B: 3}\n", ["env.A=1", "env.B=3"]),
    (f"- type: {SHELL}\n  values: {{l: [1, 2]}}\n", "    l: [2, 3]\n", ["l[0]=1", "l[1]=2", "l[2]=3"]),
    ("- type: io.kestra.plugin.scripts.runner.docker.Docker\n  values: {pull: NEVER}\n",
     "    taskRunner: {type: io.kestra.plugin.scripts.runner.docker.Docker}\n",
     ["taskRunner.pull=NEVER", "taskRunner.type=io.kestra.plugin.scripts.runner.docker.Docker"]),
])
def test_defaults_merge_the_way_kestra_1_3_does_it(defaults, task, sent):
    assert body(with_defaults(defaults, task)) == sent


LOG = "  - id: l\n    type: io.kestra.plugin.core.log.Log\n    message: x\n"


@pytest.mark.parametrize("defaults, message", [
    ("  - type: io.kestra\n    values: {x: 1}\n", "also matches"),
    (f"  - type: {record.HTTP_REQUEST}\n    values: {{x: 1}}\n", "also matches"),
    (f"  - type: {SHELL}\n    ref: x\n    values: {{x: 1}}\n", "'ref'"),
    ("  - type: io.kestra.core.tasks.scripts.Bash\n    values: {x: 1}\n", "matches no task"),
    (f"  - type: {SHELL}\n    values: {{x: 1}}\n  - type: io.kestra.plugin.scripts\n    values: {{x: 2}}\n", "different ways"),
    ("  - oops\n", "not understood"),
])
def test_defaults_that_are_not_clear_are_refused(defaults, message):
    refused(with_defaults(defaults, more=LOG), message)


def test_defaults_of_tasks_that_are_not_recorded_stay():
    text, flow, _ = recorded(with_defaults("- type: io.kestra.plugin.core.log.Log\n  values: {level: WARN}\n"
                                           f"- type: {SHELL}\n  values: {{x: 1}}\n", more=LOG))
    assert flow["pluginDefaults"] == [{"type": "io.kestra.plugin.core.log.Log", "values": {"level": "WARN"}}]


def test_defaults_left_in_the_migrated_flow_are_for_the_new_version_to_judge(tmp_path):
    section = f"  - type: {SHELL}\n    values:\n      url: \"{{{{ secret('A') }}}}\"\n"
    text, flow = load(tmp_path, with_defaults(section), new=True)
    assert text.endswith(section) and flow["tasks"][0]["body"] == "own=1"
    outside = f"  - type: {record.HTTP_REQUEST}\n    values: {{uri: 'https://example.com'}}\n"
    with pytest.raises(check.NoVerdict, match="nothing real is called"):
        load(tmp_path, with_defaults(outside), new=True)


# --- notes ------------------------------------------------------------------------------------------

def test_notes_name_what_the_verdict_does_not_cover():
    _, _, old = tasks(f"  - {{id: a, type: {SHELL}, url: x, version: 1}}\n  - {TASK.replace('ID', 'b')}\n")
    _, _, new = tasks(f"  - {{id: a, type: {SLACK}, webhook: x}}\n")
    notes = "\n".join(record.notes(list(old.values()), list(new.values()), ["POST /a url=x"]))
    assert "a, b" in notes and "were not tested" in notes
    assert f"a: the type changed from {SHELL} to {SLACK}" in notes
    assert "a: other property names. Only original: url. Only migrated: webhook" in notes
    assert "a: 'version' is not compared" in notes
    assert "b was never called by the original" in notes


# --- the command, with the fake Docker of test_check ------------------------------------------------

def test_the_command_sends_the_recorded_flow_and_says_what_was_not_tested(run, tmp_path):
    world, out = World(), tmp_path / "kept"
    code, shown, _ = run(world, "--record", "--out", str(out), old=ONE, new=ONE)
    assert code == 0 and "Recorded, not run: tell." in shown and shown.endswith("verdict: same\n")
    assert len(world.saved) == 2 and not any(SLACK in source or "secret(" in source for source in world.saved)
    assert all(f"{world.recorder.url}/tell" in source for source in world.saved)
    assert "localhost:9000/tell" in (out / "original-as-sent.yaml").read_text(encoding="utf-8")
    assert (tmp_path / "old.yaml").read_text(encoding="utf-8") == ONE


def test_without_the_option_the_refusal_names_it(run):
    code, _, err = run(World(), old=ONE, new=ONE)
    assert code == 2 and "--record" in err


def test_only_the_lines_of_a_recorded_call_that_differ_are_shown():
    long = "x" * 300
    old, new = (dict(outcome="SUCCESS", effects=[f"POST /a b={v}\nc=1\nd={long}{v}"]) for v in "12")
    lines = check._table(old, new)
    assert [line[0] for line in lines[1:4]] == ["!", "!", " "] and "c=1" not in "".join(lines)
    left, right = lines[2][2:].split("  ")
    assert left != right and left.endswith("x1") and right.endswith("x2")


def test_a_call_that_is_missing_is_shown_whole():
    old, new = dict(outcome="SUCCESS", effects=["POST /a b=1\nc=2"]), dict(outcome="SUCCESS", effects=[])
    assert [line.split() for line in check._table(old, new)[1:3]] == [["!", "POST", "/a", "b=1", "-"], ["!", "c=2", "-"]]


def test_a_recorded_call_that_is_the_same_takes_one_short_line():
    call = dict(outcome="SUCCESS", effects=["POST /refresh password=<secret DB_PASSWORD>\nsql=SELECT 1", "GET /b"])
    lines = check._table(call, call)
    first = "POST /refresh password=<secret DB_PASSWORD> ..."
    assert lines[1] == f"  {first}  {first}"
    assert lines[2].index("GET /b", 5) == lines[0].index("migrated") == lines[1].index("POST", 5)


def test_quotes_are_shown_as_they_are():
    old, new = (dict(outcome="SUCCESS", effects=[f'POST /a {{"text": "{v}"}}']) for v in "12")
    assert '{"text": "1"}' in check._table(old, new)[1]


@pytest.mark.parametrize("bad", ["\x1b[31m", "\x9b31m", "\x7f", "\r", "\u202e", "\u2028"])
def test_nothing_in_a_call_or_an_answer_can_control_the_terminal(bad):
    old, new = (dict(outcome="SUCCESS", effects=[f"GET /a{v}"]) for v in (bad, "b"))
    shown = "".join(check._table(old, new)) + check._reason({"message": f"line one\nbad {bad}"})
    assert bad[0] not in shown and "line one\nbad" in shown


def test_a_refused_plugin_default_is_named_as_one():
    flow = check.yaml.safe_load(f"id: a\nnamespace: b\npluginDefaults:\n  - type: {SLACK}\n    values: {{}}\n")
    with pytest.raises(check.NoVerdict, match=f"x.yaml: the pluginDefaults of {SLACK} could touch"):
        check._refuse_outside_calls("x.yaml", flow, check.ALLOWED)


@pytest.mark.parametrize("path", sorted(ROOT.glob("tests/flows/record/*.yaml")), ids=lambda path: path.stem)
def test_the_flows_of_the_real_server_job_are_recorded(path):
    tasks = []
    check.load_flow(path, check.ALLOWED, tasks, "_v2_" in path.stem)
    assert tasks
    with pytest.raises(check.NoVerdict, match="--record"):
        check.load_flow(path, check.ALLOWED)


# --- the records of CI run 52541148743 ---------------------------------------------------------------

RUN = ROOT / "results" / "2026-12-29_run52541148743" / "record"


@pytest.mark.parametrize("migrated, same, line", [
    ("alert_v2_ok", True, "  POST /refresh password=<secret DB_PASSWORD> ...  POST /refresh password=<secret DB_PASSWORD> ..."),
    ("alert_v2_unbracketed", False, '!   "text": "Orders are late: PAYMENTS"              "text": "Orders are late: payments"'),
    ("alert_v2_other_secret", False, "! POST /refresh password=<secret DB_PASSWORD>  POST /refresh password=<secret DB_PASS>"),
    ("mail_v2_ok", True, "  POST /send from=shop@shop.example ...   POST /send from=shop@shop.example ..."),
    ("mail_v2_dropped", False, "! host=smtp.shop.example                  -"),
    ("mail_v2_left", False, "The new version refused the migrated flow")])
def test_the_recorded_run_gives_the_same_verdict_again(migrated, same, line):
    old, new = (json.loads((RUN / migrated / f"{v}.json").read_text(encoding="utf-8")) for v in ("v1", "v2"))
    check.check_reference(old)
    found, lines = check.verdict(old, new)
    assert found is same and any(shown.startswith(line) for shown in lines)

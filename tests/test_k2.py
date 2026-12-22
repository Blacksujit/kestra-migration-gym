import json
import pathlib

import pytest

yaml = pytest.importorskip("yaml")

from kmgym import k2, probe  # noqa: E402

FLOW = """\
id: alert
namespace: company.team
# a comment that stays

tasks:
  - id: send
    type: io.kestra.plugin.slack.notifications.SlackExecution
    url: "{{ secret('HOOK') }}"
    payload: Execution {{ trigger.executionId }} of
      {{ trigger.flowId }}

# trailing comment that stays
triggers:
  - id: on_failure
    type: io.kestra.plugin.core.trigger.Flow
    conditions:
      - type: io.kestra.plugin.core.condition.ExecutionStatus
        in: [FAILED]
"""


def sent(text):
    return yaml.safe_load(text)["tasks"]


def test_sink_becomes_a_recorder_post_with_the_same_id_and_the_rendered_message():
    [task] = sent(k2.adapt(FLOW))
    assert task == {
        "id": "send",
        "type": "io.kestra.plugin.core.http.Request",
        "method": "POST",
        "uri": "http://localhost:9000/e?m=send&x={{ execution.id }}",
        "contentType": "text/plain",
        "body": "Execution {{ trigger.executionId }} of {{ trigger.flowId }}",
    }


def test_everything_outside_tasks_is_byte_identical():
    adapted = k2.adapt(FLOW)
    assert adapted.startswith(FLOW[: FLOW.index("tasks:")])
    assert adapted.endswith(FLOW[FLOW.index("\n# trailing comment"):])


def test_a_sink_without_a_message_sends_templated_properties_and_no_secret():
    source = """\
id: a
namespace: b
tasks:
  - id: mail
    type: io.kestra.plugin.email.MailSend
    from: alerts@example.com
    password: "{{ secret('P') }}"
    subject: Failed - {{ trigger.executionId }}
    url: https://x/{{ secret('K') }}/
    executionId: "{{ trigger.executionId }}"
"""
    [task] = sent(k2.adapt(source))
    assert task["body"] == "subject=Failed - {{ trigger.executionId }}\nexecutionId={{ trigger.executionId }}"


def test_return_sends_its_format_and_column_zero_task_lists_are_replaced():
    source = "id: a\nnamespace: b\ntasks:\n- id: r\n  type: io.kestra.plugin.core.debug.Return\n  format: \"{{ task.id }}\"\ntriggers: []\n"
    adapted = k2.adapt(source)
    assert sent(adapted)[0]["body"] == "{{ task.id }}"
    assert adapted.endswith("\ntriggers: []\n")


@pytest.mark.parametrize(
    "task, message",
    [
        ("    type: io.kestra.plugin.jira.issues.Create\n", "not a sink"),
        ("    type: io.kestra.plugin.core.log.Log\n    message: m\n    runIf: \"false\"\n", "runIf"),
        ("    type: io.kestra.plugin.core.log.Log\n    message: m\n    payload: p\n", "two messages"),
    ],
)
def test_task_that_cannot_be_substituted_faithfully_is_refused(task, message):
    with pytest.raises(k2.BuildError, match=message):
        k2.adapt("id: a\nnamespace: b\ntasks:\n  - id: t\n" + task)


def test_rewrite_outside_tasks_survives_and_rewrite_inside_a_sink_does_not():
    outside = FLOW.replace("    conditions:", "    dependsOn:")
    inside = FLOW.replace("{{ trigger.flowId }}", "{{ flow.id }}")
    assert k2.survives(FLOW, outside)
    assert not k2.survives(FLOW, inside)
    assert not k2.survives(FLOW, FLOW.replace("    url: \"{{ secret('HOOK') }}\"\n", ""))


@pytest.mark.parametrize(
    "path, name",
    [
        ("example-blueprints/flow-downstream.yaml", "flow_downstream"),
        ("sanitychecks/blueprints/flow-condition-executionflow.yaml", "sanity_flow_condition_executionflow"),
    ],
)
def test_case_name(path, name):
    assert k2.case_names([path]) == {path: name}


def test_colliding_corpus_names_are_kept_apart():
    paths = ["example-blueprints/failure-alert-slack.yaml", "original-condition-flows/failure_alert_slack.yaml"]
    assert k2.case_names(paths) == {paths[0]: "failure_alert_slack", paths[1]: "original_failure_alert_slack"}


def _pool(tmp_path, flows):
    """flows: path -> (input, release output, pr15 output)."""
    pool, pr15, rows = tmp_path / "pool", tmp_path / "pr15", []
    for path, (source, release, fixed) in flows.items():
        for folder, text in (("inputs", source), ("outputs", release)):
            target = pool / folder / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8", newline="")
        (pr15 / path / "out").mkdir(parents=True)
        (pr15 / path / "out" / "o.yaml").write_text(fixed, encoding="utf-8", newline="")
        (pr15 / path / "stderr.log").write_text("pr15 log\nexit=0\n", encoding="utf-8")
        rows.append({"path": path, "rewritten": True, "log": "release log\nexit=0\n"})
    (pool / "pool.json").write_text(json.dumps(rows), encoding="utf-8")
    return pool, pr15


def test_build_writes_cases_and_records_every_flow_trigger_flow(tmp_path):
    release = FLOW.replace("    conditions:", "    dependsOn:")
    pool, pr15 = _pool(tmp_path, {
        "x/one.yaml": (FLOW, release, release),
        "x/two-flows.yaml": (FLOW, release, release + "# pr15\n"),
        "x/inside.yaml": (FLOW, FLOW.replace("{{ trigger.flowId }}", "x"), release),
        "x/external.yaml": (FLOW.replace("slack.notifications.SlackExecution", "jira.issues.Create"), release, release),
        "x/schedule.yaml": ("id: s\nnamespace: n\n# io.kestra.plugin.core.trigger.Flow\ntasks: []\n", release, release),
    })
    out = tmp_path / "k2"
    (out / "one").mkdir(parents=True)
    (out / "one" / "upstream.yaml").write_text("hand written\n")
    (out / "one" / "v2_good_pr15.yaml").write_text("stale\n")

    k2.build(pool, pr15, out, expected=3, excluded={}, dropped={})

    assert (out / "one" / "upstream.yaml").read_text() == "hand written\n"
    assert sorted(p.name for p in (out / "one").iterdir()) == [
        "ADAPTATION.diff", "kestra_migrate.log", "source.txt", "upstream.yaml",
        "v1.yaml", "v2_observed_kestra_migrate.yaml",
    ]
    assert (out / "two_flows" / "v2_good_pr15.yaml").read_text().endswith("# pr15\n")
    assert (out / "two_flows" / "kestra_migrate_pr15.log").read_text() == "pr15 log\nexit=0\n"
    assert k2.PINNED_CORPUS in (out / "one" / "source.txt").read_text()
    assert "+    body:" in (out / "one" / "ADAPTATION.diff").read_text()
    sample = (out / "SAMPLE.md").read_text()
    assert "| x/one.yaml | one | included |" in sample
    assert "rewrite inside a sink" in sample
    assert "not a sink: io.kestra.plugin.jira.issues.Create" in sample
    assert "schedule.yaml" not in sample


def test_build_stops_when_the_selection_count_differs(tmp_path):
    pool, pr15 = _pool(tmp_path, {"x/one.yaml": (FLOW, FLOW + "#\n", FLOW)})
    with pytest.raises(k2.BuildError, match="selected 1 flows, expected 39"):
        k2.build(pool, pr15, tmp_path / "k2", expected=39, excluded={}, dropped={})


def test_named_exclusions_and_gate_drops_are_recorded_and_not_built(tmp_path):
    pool, pr15 = _pool(tmp_path, {p: (FLOW, FLOW + "#\n", FLOW) for p in ("x/one.yaml", "x/two.yaml")})
    out = tmp_path / "k2"
    k2.build(pool, pr15, out, expected=2, excluded={"x/one.yaml": "midnight only"}, dropped={"two": "v1 NOT_TRIGGERED"})
    assert not (out / "one").exists() and not (out / "two").exists()
    sample = (out / "SAMPLE.md").read_text()
    assert "| excluded | midnight only |" in sample
    assert "| excluded | dropped at gate 1: v1 NOT_TRIGGERED |" in sample


def _record(effects=("send body",)):
    return {"outcome": "SUCCESS", "save_status": 200, "effects": list(effects),
            "negative": {"outcome": "NOT_TRIGGERED", "effects": []}}


def _corpus(tmp_path):
    case = tmp_path / "k2" / "one"
    case.mkdir(parents=True)
    for name in ("v1", "v2_observed_kestra_migrate", "upstream", "upstream_neg"):
        (case / f"{name}.yaml").write_text("id: a\n")
    return tmp_path / "k2"


def _shard(tmp_path, name, data):
    path = tmp_path / name
    path.write_text(json.dumps(data))
    return path


def test_merge_joins_shards_by_version(tmp_path):
    corpus = _corpus(tmp_path)
    a = _shard(tmp_path, "a.json", {"one/v1": [_record(), _record()]})
    b = _shard(tmp_path, "b.json", {"one/v2_observed_kestra_migrate": [_record(), _record()]})
    assert k2.merge([a, b], corpus, repeats=2) == (
        {"one/v1": [_record(), _record()]},
        {"one/v2_observed_kestra_migrate": [_record(), _record()]},
        [],
    )


@pytest.mark.parametrize(
    "shards, problem",
    [
        ([{"one/v1": [1, 2]}], "one/v2_observed_kestra_migrate: missing"),
        ([{"one/v1": [1], "one/v2_observed_kestra_migrate": [1, 2]}], "one/v1: 1 records, expected 2"),
        ([{"one/v1": [1, 2], "one/v2_observed_kestra_migrate": [1, 2]}, {"one/v1": [1, 2]}], "one/v1: in more than one shard"),
        ([{"one/v1": [1, 2], "one/v2_observed_kestra_migrate": [1, 2], "two/v1": [1, 2]}], "two/v1: not in the corpus"),
    ],
)
def test_merge_reports_anything_missing_or_extra(tmp_path, shards, problem):
    corpus = _corpus(tmp_path)
    paths = []
    for i, shard in enumerate(shards):
        data = {key: [_record() for _ in runs] for key, runs in shard.items()}
        paths.append(_shard(tmp_path, f"{i}.json", data))
    assert problem in k2.merge(paths, corpus, repeats=2)[2]


def test_merge_reports_a_record_with_a_probe_error(tmp_path):
    corpus = _corpus(tmp_path)
    bad = {**_record(), "error": "execution search failed"}
    shard = _shard(tmp_path, "a.json", {"one/v1": [_record(), bad], "one/v2_observed_kestra_migrate": [_record(), _record()]})
    assert k2.merge([shard], corpus, repeats=2)[2] == ["one/v1 run 1: execution search failed"]


@pytest.mark.parametrize("record", [
    {**_record(), "outcome": "ERROR"},
    {**_record(), "negative": {"outcome": "ERROR", "effects": []}},
])
def test_merge_reports_an_error_outcome_without_an_error_key(tmp_path, record):
    corpus = _corpus(tmp_path)
    shard = _shard(tmp_path, "a.json", {"one/v1": [_record(), record], "one/v2_observed_kestra_migrate": [_record(), _record()]})
    assert k2.merge([shard], corpus, repeats=2)[2] == ["one/v1 run 1: harness error, not a result"]


def _built(tmp_path, controls, files):
    pool, pr15 = _pool(tmp_path, {"x/one.yaml": (FLOW, FLOW + "#\n", FLOW + "#\n")})
    out = tmp_path / "k2"
    (out / "one").mkdir(parents=True)
    for name in files:
        (out / name).write_text("by hand\n")
    k2.build(pool, pr15, out, expected=1, excluded={}, dropped={}, controls=controls)
    return out


def test_build_accepts_the_named_hand_written_control_and_upstreams(tmp_path):
    files = ["one/v2_good_states.yaml", "one/upstream.yaml", "one/upstream_neg.yaml", "one/upstream_2.yaml", "PILOT"]
    out = _built(tmp_path, {"one": ("v2_good_states.yaml",)}, files)
    assert (out / "one" / "v2_good_states.yaml").read_text() == "by hand\n"


@pytest.mark.parametrize("stray", ["one/v2_good_states.yaml", "one/notes.txt", "stray.yaml"])
def test_build_refuses_a_file_nobody_named(tmp_path, stray):
    with pytest.raises(k2.BuildError, match=stray.split("/")[-1]):
        _built(tmp_path, {}, [stray])


def test_plan_uses_one_shard_per_version_for_a_pilot(tmp_path):
    corpus = _corpus(tmp_path)
    full = k2.plan(corpus)
    assert [(e["major"], e["shard"]) for e in full] == (
        [("v1", f"{i}/{k2.SHARDS['v1']}") for i in range(1, k2.SHARDS["v1"] + 1)]
        + [("v2", f"{i}/{k2.SHARDS['v2']}") for i in range(1, k2.SHARDS["v2"] + 1)]
    )
    (corpus / "PILOT").write_text("one\n")
    assert [(e["major"], e["shard"]) for e in k2.plan(corpus)] == [("v1", "1/1"), ("v2", "1/1")]


ROOT = pathlib.Path(__file__).resolve().parent.parent
CORPUS = ROOT / "corpus" / "k2"


def test_every_committed_case_has_its_files_and_commented_upstreams():
    cases = [p for p in CORPUS.iterdir() if p.is_dir()]
    assert len(cases) == 37 - len(k2.GATE1_DROPPED)
    for case in cases:
        for name in ("v1.yaml", "v2_observed_kestra_migrate.yaml", "ADAPTATION.diff", "kestra_migrate.log", "source.txt"):
            assert (case / name).is_file(), (case.name, name)
        negatives, positives = probe.k2_upstreams(case)
        for upstream in negatives + positives:
            assert upstream.startswith("# "), case.name
            yaml.safe_load(upstream)
        assert negatives != positives, case.name


def test_the_running_control_is_the_tool_output_plus_one_trigger_level_line():
    case = CORPUS / "flow_condition_executionflow"
    tool = (case / "v2_observed_kestra_migrate.yaml").read_bytes()
    control = (case / "v2_good_trigger_states.yaml").read_bytes()
    line = b"    states: [RUNNING]\n"
    assert control.count(line) == 1
    assert control.replace(line, b"") == tool
    [trigger] = yaml.safe_load(control)["triggers"]
    assert trigger["states"] == ["RUNNING"]
    assert trigger["dependsOn"][0]["states"] == ["RUNNING"]
    assert k2.CONTROLS == {case.name: ("v2_good_trigger_states.yaml",)}


def test_committed_upstreams_that_share_an_id_with_their_negative_differ_in_more_than_the_comment():
    for case in (p for p in CORPUS.iterdir() if p.is_dir()):
        negatives, positives = probe.k2_upstreams(case)
        assert yaml.safe_load(negatives[0]) != yaml.safe_load(positives[0]), case.name


def test_the_committed_evidence_run_supports_the_k2_claim():
    # Counted from the raw records, not through compare.py, so the claim does not rest on the grader alone.
    run = ROOT / "results" / "2026-12-22_run51038192972" / "k2"
    v1, v2 = (json.loads((run / f"{major}.json").read_text(encoding="utf-8")) for major in ("v1", "v2"))

    def seen(records):
        assert len(records) == 2
        first, second = ((r["outcome"], r["effects"], r["negative"]["outcome"]) for r in records)
        assert first == second
        assert first[2] == "NOT_TRIGGERED"
        return first

    reference = {key.split("/")[0]: seen(runs) for key, runs in v1.items()}
    assert len(reference) == 36 and all(outcome == "SUCCESS" for outcome, _, _ in reference.values())
    release, fixed = ({case: seen(v2[f"{case}/{variant}"]) for case in reference if f"{case}/{variant}" in v2}
                      for variant in ("v2_observed_kestra_migrate", "v2_good_pr15"))
    silent = {case for case, result in release.items() if result[0] == "NOT_TRIGGERED"}
    same = {case for case, result in release.items() if result == reference[case]}
    assert (len(release), len(silent), len(same), len(silent | same)) == (36, 20, 16, 36)
    assert len(fixed) == 18 and all(result == reference[case] for case, result in fixed.items())
    running = {"flow_condition_executionflow", "sanity_flow_condition_executionflow"}
    assert silent - set(fixed) == running
    control = seen(v2["flow_condition_executionflow/v2_good_trigger_states"])
    assert control == reference["flow_condition_executionflow"]

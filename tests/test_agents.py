import json
import pathlib

import pytest

yaml = pytest.importorskip("yaml")

from kmgym import agents, compare, k3, probe  # noqa: E402

REPO = pathlib.Path(__file__).parents[1]
K2_RUN = REPO / "results/2026-12-22_run51038192972/k2"
K3_RUN = REPO / "results/2026-12-23_run51326006321/k3"
TOOL = "v2_observed_kestra_migrate"
ORIGINAL = "id: 03_dbt_test\nnamespace: stock_pipeline\ntasks:\n  - id: run_dbt_tests\n    type: shell\n    commands: [dbt test]\n"
FLOW = "\ntriggers:\n  - id: t\n    type: io.kestra.plugin.core.trigger.Flow\n"


def _records(run):
    found = {**json.loads((run / "v1.json").read_text("utf-8")), **json.loads((run / "v2.json").read_text("utf-8"))}
    return {name: r for name, r in found.items() if name.startswith("control_") or name.endswith(("/v1", TOOL))}


def _row(case, text, model=agents.MODELS[0], condition="N", sample=0):
    return {"case": case, "model": model, "condition": condition, "sample": sample, "text": text}


def _migrated(kind, case):
    """An answer as an agent writes it: a sink task, and the trigger of the tool's output."""
    text = (REPO / "corpus" / kind / case / f"{TOOL}.yaml").read_text("utf-8")
    flow = yaml.safe_load(text)
    flow["tasks"] = [{"id": t["id"], "type": "io.kestra.plugin.core.log.Log", "message": "hi"} for t in flow["tasks"]]
    return yaml.safe_dump(flow, sort_keys=False)


def _build(tmp_path, rows):
    (tmp_path / "answers.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")
    (tmp_path / "original.yaml").write_text(ORIGINAL, "utf-8")
    agents.build(tmp_path / "answers.jsonl", REPO / "corpus", tmp_path / "original.yaml", tmp_path)
    return json.loads((tmp_path / "index.json").read_text("utf-8"))


@pytest.mark.parametrize("text, expected", [
    ("id: a\n", ("id: a\n", False)),
    ("```yaml\nid: a\n```", ("id: a\n", False)),
    ("Here it is:\n\n```yaml\nid: a\n```\nDone.", ("id: a\n", True)),
])
def test_the_yaml_is_taken_out_of_one_fence(text, expected):
    assert agents.extract(text) == expected


def test_two_fences_and_prose_are_no_usable_answer(tmp_path):
    rows = [_row("k2/discord_alert", "```yaml\nid: a\n```\nor\n```yaml\nid: b\n```"),
            _row("k2/discord_alert", "I cannot do: that: here", sample=1),
            _row("k2/discord_alert", "id: a\nnamespace: b\ntasks:\n  - id: x\n    type: io.kestra.plugin.scripts.shell.Commands\n",
                 sample=2)]
    assert [e["state"] for e in _build(tmp_path, rows)] == ["no usable answer"] * 3


def test_equal_answers_run_once_and_the_upstreams_come_along(tmp_path):
    text = _migrated("k2", "discord_alert")
    index = _build(tmp_path, [_row("k2/discord_alert", text), _row("k2/discord_alert", f"```yaml\n# same\n{text}```", sample=1),
                              _row("k2/discord_alert", text.replace("hi", "ho"), sample=2)])
    assert [e["variant"] for e in index] == ["v2_observed_a01", "v2_observed_a01", "v2_observed_a02"]
    folder = tmp_path / "k2/discord_alert"
    assert {p.name for p in folder.iterdir()} == {"v1.yaml", "upstream.yaml", "upstream_neg.yaml",
                                                  "v2_observed_a01.yaml", "v2_observed_a02.yaml"}
    adapted, answer = yaml.safe_load((folder / "v2_observed_a01.yaml").read_text("utf-8")), yaml.safe_load(text)
    assert adapted["triggers"] == answer["triggers"]
    assert {t["type"] for t in adapted["tasks"]} == {"io.kestra.plugin.core.http.Request"}


def test_the_real_flow_needs_its_original_tasks(tmp_path):
    case = "real/dbt_test_after_run"
    index = _build(tmp_path, [_row(case, ORIGINAL + FLOW), _row(case, ORIGINAL.replace("dbt test", "true") + FLOW, sample=1)])
    assert [e["state"] for e in index] == ["graded", "no usable answer"]
    adapted = yaml.safe_load((tmp_path / "k2/dbt_test_after_run/v2_observed_a01.yaml").read_text("utf-8"))
    v1 = yaml.safe_load((REPO / "corpus" / case / "v1.yaml").read_text("utf-8"))
    assert adapted["tasks"] == v1["tasks"] and adapted["triggers"] == yaml.safe_load(FLOW)["triggers"]


def test_a_schedule_with_another_cron_keeps_the_window_of_the_original(tmp_path):
    case = "schedule_condition_timebetween"
    flow = yaml.safe_load(_migrated("k3", case))
    flow["triggers"][0]["cron"] = "0 9-17 * * *"
    two = {**flow, "triggers": flow["triggers"] * 2}
    index = _build(tmp_path, [_row(f"k3/{case}", yaml.safe_dump(flow)), _row(f"k3/{case}", yaml.safe_dump(two), sample=1)])
    assert [e["state"] for e in index] == ["graded", "not measurable"]
    [unit] = [u for u in agents.units(tmp_path, "k3", "v2") if u[0] == f"{case}/v2_observed_a01"]
    original = yaml.safe_load((REPO / "corpus/k3" / case / "v1.yaml").read_text("utf-8"))["triggers"][0]["cron"]
    assert unit[3] == k3.window_of(original)
    assert k3.Backfill(unit[1], unit[2], "v2", unit[3]).window == k3.WINDOWS[unit[3]]


def test_the_shards_cover_every_variant_once_and_fit_on_a_server(tmp_path):
    _build(tmp_path, [_row("k3/every_monday", _migrated("k3", "every_monday").replace("hi", f"hi {n}"), sample=n) for n in range(9)])
    matrix = agents.plan(tmp_path)
    for major in ("v1", "v2"):
        units = agents.units(tmp_path, "k3", major)
        shards = [probe.shard(units, m["shard"]) for m in matrix if (m["kind"], m["major"]) == ("k3", major)]
        assert sorted(u for s in shards for u in s) == sorted(units)
        assert all(len(s) * 2 <= k3.AT_ONCE for s in shards)


def _index(results):
    kind = {name: "k3" if "dates" in runs[0] else "k2" for name, runs in results.items()}
    return [{**_row(f"{kind[name]}/{name.split('/')[0]}", ""), "state": "graded", "variant": TOOL}
            for name in results if name.endswith(TOOL)]


def test_verdicts_on_the_committed_schedule_run():
    graded = {e["case"][3:]: e for e in agents.grade(_index(_records(K3_RUN)), _records(K3_RUN))}
    found = {case: e["verdict"] for case, e in graded.items() if e["verdict"] != "same"}
    assert found == {"schedule_condition_timebetween": "wrong dates", "sanity_schedule_condition_timebetween": "wrong dates",
                     "schedule_workdays_not": "wrong dates", "taxi_trip_data": "wrong text",
                     "sanity_every_monday": "wrong text"}
    assert graded["every_monday"]["text_apart"]


def test_verdicts_on_the_committed_flow_trigger_run():
    results = _records(K2_RUN)
    graded = {e["case"][3:]: e["verdict"] for e in agents.grade(_index(results), results)}
    assert graded["discord_alert"] == graded["flow_condition_executionflow"] == "never starts"
    assert set(graded.values()) == {"same", "never starts"}


@pytest.mark.parametrize("change, expected", [
    ({"save_status": 422, "outcome": "REJECTED"}, "refused"),
    ({"outcome": "NOT_TRIGGERED", "effects": []}, "never starts"),
    ({"negative": {"outcome": "SUCCESS", "effects": ["m"]}}, "starts when it must not"),
    ({"effects": ["m", "m"], "outcome": "SUCCESS+SUCCESS"}, "other effects"),
    ({"outcome": "FAILED"}, "other end state"),
    ({"outcome": "TIMEOUT"}, "time limit"),
    ({}, "same"),
])
def test_each_kind_of_difference(change, expected):
    want = {"save_status": 200, "outcome": "SUCCESS", "effects": ["m"], "negative": {"outcome": "NOT_TRIGGERED", "effects": []}}
    assert agents.verdict("c", [want, want], [{**want, **change}] * 2) == (expected, False)
    if expected not in ("same", "time limit"):
        assert agents.verdict("c", [want, want], [want, {**want, **change}])[0].startswith("repeats disagree")


@pytest.mark.parametrize("effects, dates, expected", [
    (["2026-01-01 00:00 no request, FAILED"], [], "failed executions"),
    ([], [], "wrong dates"),
    (["2026-01-01 00:00 m", "2026-01-01 00:05 no request, FAILED"], ["2026-01-01 00:00"], "failed executions"),
    (["2026-01-01 00:00 it says FAILED"], ["2026-01-01 00:00"], "wrong text"),
])
def test_failed_executions_of_a_schedule_are_not_called_wrong_dates(effects, dates, expected):
    want = {"save_status": 200, "outcome": "SUCCESS", "effects": ["2026-01-01 00:00 m"], "dates": ["2026-01-01 00:00"]}
    got = {**want, "effects": effects, "dates": dates, "outcome": "FAILED+SUCCESS"}
    assert agents.verdict("c", [want, want], [got, got]) == (expected, False)


def test_a_broken_reference_is_never_graded():
    results = _records(K2_RUN)
    results["discord_alert/v1"] = [{**r, "outcome": "NOT_TRIGGERED", "effects": []} for r in results["discord_alert/v1"]]
    with pytest.raises(compare.GradingError):
        agents.grade(_index(results), results)


def test_two_of_three_make_a_flow_fail_and_unusable_answers_do_not_count():
    def answers(condition, *verdicts):
        return [{**_row(f"k2/{case}", "", model, condition, n), "verdict": v, "text_apart": False}
                for case in agents.MAIN_FLOWS for model in agents.MODELS for n, v in enumerate(verdicts)]
    never = ("never starts", "never starts", "same")
    unusable = ("no usable answer", "no usable answer", "never starts")
    good = "\n".join(agents.report(answers("S", *never) + answers("G", *unusable) + answers("N", "same", "same", "same")))
    assert "| claude-haiku-5-5 | 9 | 0 | 0 | yes |" in good
    bad = "\n".join(agents.report(answers("S", *unusable) + answers("G", *never) + answers("N", "same", "same", "same")))
    assert "| claude-haiku-5-5 | 0 | 9 | 0 | **no** |" in bad


def test_a_missing_and_a_double_answer_are_named():
    rows = [_row("k2/a", "", m, c, n) for m in agents.MODELS for c in agents.CONDITIONS for n in range(3)]
    assert agents.complete(rows) == []
    assert len(agents.complete(rows[1:] + rows[1:2])) == 2


def test_the_control_run_wants_its_own_answers_and_holds_only_at_zero():
    def answers(*verdicts):
        return [{**_row(f"k2/{case}", "", model, "C", n), "verdict": v, "text_apart": False}
                for case in agents.MAIN_FLOWS for model in agents.MODELS for n, v in enumerate(verdicts)]
    good = answers("same", "same", "never starts")
    assert agents.complete(good, agents.CONTROL) == []
    assert len(agents.complete(good[1:], agents.CONTROL)) == 1
    assert "| claude-haiku-5-5 | 0 | yes |" in agents.report(good, agents.CONTROL)
    one_flow = [{**e, "verdict": "never starts"} if e["case"] == "k2/discord_alert" else e for e in good]
    assert "| claude-haiku-5-5 | 1 | **no** |" in agents.report(one_flow, agents.CONTROL)


def test_the_committed_run_gives_the_result_of_spec_11():
    run = REPO / "results/2026-12-29_run52471917939/agents"
    index = json.loads((REPO / "corpus/agents/index.json").read_text("utf-8"))
    graded = agents.grade(index, json.loads((run / "results.json").read_text("utf-8")))
    assert graded == json.loads((run / "graded.json").read_text("utf-8"))
    assert "\n".join(agents.report(graded)) + "\n" == (run / "report.md").read_text("utf-8")
    main = [e["verdict"] for e in graded if e["case"].split("/")[1] in agents.MAIN_FLOWS and e["condition"] == "S"]
    assert main == ["never starts"] * 54
    failed = [e["case"] for e in graded if e["verdict"] == agents.FAILED]
    assert (failed.count("k3/schedule_date_range"), failed.count("k3/schedule_condition_timebetween")) == (6, 5)


def test_the_committed_run_gives_the_result_of_spec_12():
    run = REPO / "results/2026-12-29_run52492585651/agents-control"
    index = json.loads((REPO / "corpus/agents-control/index.json").read_text("utf-8"))
    graded = agents.grade(index, json.loads((run / "results.json").read_text("utf-8")))
    assert graded == json.loads((run / "graded.json").read_text("utf-8"))
    assert "\n".join(agents.report(graded, agents.CONTROL)) + "\n" == (run / "report.md").read_text("utf-8")
    wrong = [(e["model"], e["case"].split("/")[1]) for e in graded if e["verdict"] != "same"]
    assert len(graded) == 54 and {e["verdict"] for e in graded} == {"same", "never starts"}
    assert len(wrong) == 7 and {model for model, _ in wrong} == {"claude-haiku-5-5"}
    assert {case for _, case in wrong if wrong.count(("claude-haiku-5-5", case)) >= 2} == {"create_pagerduty_alert_on_failure"}


@pytest.mark.parametrize("when, expected", [
    ("{{ namespace | startsWith('company') and state == 'FAILED' }}", ["namespace", "state"]),
    ("{{ flow.namespace == 'state' and execution.state == \"namespace\" }}", []),
    ("{{ trigger.outputs.x == 'true' }}", []),
    ("{% if flowId == 'a' %}true{% endif %}", ["flowId"]),
    ("namespace", []),
])
def test_a_bare_name_is_one_without_flow_or_execution_in_front(when, expected):
    assert agents.bare_names({"triggers": [{"id": "t", "when": when}]}) == expected
    assert agents.bare_names({"triggers": [{"id": "t", "dependsOn": [{"flowId": "a", "when": when}]}]}) == expected


def test_only_the_wrong_answers_of_spec_12_use_a_bare_name():
    answers = {agents._key(r): r for r in agents.load(REPO / "corpus/agents-control/answers.jsonl")}
    graded = json.loads((REPO / "results/2026-12-29_run52492585651/agents-control/graded.json").read_text("utf-8"))
    names = [(e["verdict"], agents.bare_names(agents.parse(agents.extract(answers[agents._key(e)]["text"])[0])))
             for e in graded]
    assert [n for verdict, n in names if verdict == "same" and n] == []
    wrong = [n for verdict, n in names if verdict == "never starts"]
    assert (sum("namespace" in n for n in wrong), sum("state" in n for n in wrong), wrong.count([])) == (6, 5, 1)


def _line_9(c_wrong, d_wrong, d_bare=0):
    """27 answers per condition, the first ones wrong. Returns (graded, answers)."""
    graded, answers = [], []
    for condition, wrong, bare in (("C", c_wrong, 0), ("D", d_wrong, d_bare)):
        for i, (case, n) in enumerate((c, n) for n in range(3) for c in agents.MAIN_FLOWS):
            name = "namespace" if i < bare else "flow.namespace"
            row = _row(f"k2/{case}", f"triggers:\n  - when: \"{{{{ {name} == 'a' }}}}\"\n", "claude-haiku-5-5", condition, n)
            answers.append(row)
            graded.append({**row, "verdict": "never starts" if i < wrong else "same", "text_apart": False})
    return graded, answers


@pytest.mark.parametrize("numbers, held, reading", [
    ((7, 1, 0), ["yes", "yes", "yes"], "line 9 is the cause"),
    ((3, 0, 0), ["yes", "yes", "yes"], "line 9 is the cause"),
    ((2, 0, 0), ["yes", "yes", "**no**"], "shows nothing about line 9"),
    ((2, 5, 5), ["**no**", "**no**", "**no**"], "shows nothing about line 9"),
    ((7, 2, 0), ["yes", "**no**", "yes"], "not the cause, or not the only one"),
    ((7, 1, 1), ["**no**", "yes", "yes"], "not the cause, or not the only one"),
])
def test_the_reading_of_spec_13_follows_its_table(numbers, held, reading):
    graded, answers = _line_9(*numbers)
    assert agents.complete(graded, agents.LINE_9, agents.LINE_9_MODELS) == []
    rows = agents.line_9_rows(graded, answers)
    assert [row.split(" | ")[-1].rstrip(" |") for row in rows if row.startswith(("| 1 ", "| 2 ", "| 3 "))] == held
    assert reading in rows[-1]


def test_a_wrong_answer_that_starts_is_not_hidden_by_the_prediction_of_spec_13():
    graded, answers = _line_9(7, 0)
    for entry in [e for e in graded if e["condition"] == "D"][:2]:
        entry["verdict"] = "other effects"
    assert "not the cause, or not the only one" in agents.line_9_rows(graded, answers)[-1]


def test_an_unusable_answer_is_named_and_not_read_as_free_of_bare_names():
    graded, answers = _line_9(7, 0)
    last = agents._key(graded[-1])
    graded[-1]["verdict"] = "no usable answer"
    next(r for r in answers if agents._key(r) == last)["text"] = "I cannot do: that: here"
    assert any("not graded: C 0, D 1" in row for row in agents.line_9_rows(graded, answers))


def test_the_report_of_spec_13_has_one_model_and_no_prediction_about_flows():
    graded, _ = _line_9(7, 1)
    rows = agents.report(graded, agents.LINE_9, agents.LINE_9_MODELS)
    assert "| flow | haiku C | haiku D |" in rows
    assert not any("rediction" in row or "sonnet" in row for row in rows)


def test_the_committed_run_gives_the_result_of_spec_13():
    run, root = REPO / "results/2026-12-29_run52501404122/agents-line-9", REPO / "corpus/agents-line-9"
    index = json.loads((root / "index.json").read_text("utf-8"))
    graded = agents.grade(index, json.loads((run / "results.json").read_text("utf-8")))
    assert graded == json.loads((run / "graded.json").read_text("utf-8"))
    rows = agents.report(graded, agents.LINE_9, agents.LINE_9_MODELS) + agents.line_9_rows(graded, agents.load(root / "answers.jsonl"))
    assert "\n".join(rows) + "\n" == (run / "report.md").read_text("utf-8")
    wrong = [e["condition"] for e in graded if e["verdict"] != "same"]
    assert len(graded) == 54 and wrong == ["C"] * 7

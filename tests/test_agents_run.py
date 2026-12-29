import importlib.util
import json
import pathlib
import types

import pytest

SCRIPT = pathlib.Path(__file__).parents[1] / "scripts" / "agents_run.py"
spec = importlib.util.spec_from_file_location("agents_run", SCRIPT)
agents_run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agents_run)


@pytest.fixture
def ask(tmp_path, monkeypatch):
    """`one` with a scripted agent. Returns (call, replies, prompts)."""
    (tmp_path / "in/k2").mkdir(parents=True)
    (tmp_path / "in/k2/a.yaml").write_text("id: a\n", "utf-8")
    replies, prompts = [], []
    monkeypatch.setattr(agents_run, "ask", lambda claude, cwd, model, text: (prompts.append(text), replies.pop(0))[1])
    monkeypatch.setattr(agents_run.time, "sleep", lambda s: None)
    monkeypatch.setattr(agents_run, "STOP", agents_run.threading.Event())
    args = types.SimpleNamespace(raw=tmp_path / "raw", inputs=tmp_path / "in", cwd=tmp_path)

    def call(n=0, condition="S"):
        return agents_run.one((args, {"N": None, "S": "THE TEXT"}, "claude", "k2/a", condition, "m", n))
    return call, replies, prompts, tmp_path / "raw/m"


def test_an_answer_is_stored_once_and_kept(ask):
    call, replies, prompts, raw = ask
    replies += [(False, None, "socket closed"), (True, {"result": "id: a"}, "")]
    assert [call(), call()] == ["done", "kept"]
    record = json.loads((raw / "S/k2__a-0.json").read_text("utf-8"))
    assert record["failed_calls"] == ["socket closed"] and record["answer"] == {"result": "id: a"}
    assert "THE TEXT" in prompts[0] and prompts[0].startswith(agents_run.TASK)


def test_the_condition_without_a_text_names_no_documentation(ask):
    call, replies, prompts, _ = ask
    replies.append((True, {"result": "x"}, ""))
    call(condition="N")
    assert "documentation" not in prompts[0]


def test_a_usage_limit_stops_every_later_call_and_stores_nothing(ask):
    call, replies, prompts, raw = ask
    replies.append((False, None, "5-hour limit reached"))
    assert [call(0), call(1)] == ["not run", "not run"]
    assert len(prompts) == 1 and not raw.exists()


def test_the_control_text_changes_two_rows_and_nothing_else():
    old = [row for row, _ in agents_run.CORRECTIONS]
    text = "\n".join(["Flow → `namespace`, `outputs`", old[0], "| `ExecutionLabels` | `labels:` on the entry |", old[1]])
    before, after = text.split("\n"), agents_run.corrected(text).split("\n")
    assert [i for i, (a, b) in enumerate(zip(before, after, strict=True)) if a != b] == [1, 3]
    assert "{{ flow.namespace \\| startsWith" in after[1] and "`execution.outputs.<key>`" in after[3]


def test_a_skill_without_the_two_rows_is_not_corrected_silently():
    with pytest.raises(SystemExit):
        agents_run.corrected("another text")


def test_a_text_that_is_not_the_one_of_the_spec_is_refused():
    with pytest.raises(SystemExit):
        agents_run.checked("C", b"another text")


def test_the_control_run_asks_the_flows_of_the_main_prediction():
    pytest.importorskip("yaml")
    from kmgym import agents
    assert tuple(case.split("/")[1] for case in agents_run.CONTROL) == agents.MAIN_FLOWS
    assert set(agents_run.CONTROL) <= set(agents_run.SAMPLE)


def _skill():
    first = [row for row, _ in agents_run.CORRECTIONS]
    return "\n".join([f"Context: {agents_run.LINE_9[0][0]}.", first[0], "| `ExecutionLabels` | `labels:` on the entry |", first[1]])


def test_the_text_of_spec_13_differs_from_the_control_text_in_line_9_only():
    control = agents_run.corrected(_skill())
    after = agents_run.corrected(control, agents_run.LINE_9)
    changed = [(a, b) for a, b in zip(control.split("\n"), after.split("\n"), strict=True) if a != b]
    assert len(changed) == 1 and "`namespace`" in changed[0][0]
    assert "`flow.namespace`" in changed[0][1] and "`namespace`" not in changed[0][1]


def test_the_corrections_of_spec_13_are_the_ones_written_in_the_spec():
    spec_13 = (SCRIPT.parents[1] / "docs/specs/13-agents-line-9.md").read_text("utf-8")
    [(old, new)] = agents_run.LINE_9
    assert f"| C | {old} |" in spec_13 and f"| D | {new} |" in spec_13
    assert f"sha256 of D: {agents_run.SHA256['D']}" in spec_13


@pytest.mark.parametrize("flag, models, conditions, calls", [
    ("control", ["claude-sonnet-5-6", "claude-haiku-5-5"], ["C"], 54),
    ("line_9", ["claude-haiku-5-5"], ["C", "D"], 54),
])
def test_each_control_run_plans_the_calls_of_its_spec(tmp_path, monkeypatch, flag, models, conditions, calls):
    planned = []
    monkeypatch.setattr(agents_run, "one", lambda job: (planned.append(job[3:]), "done")[1])
    monkeypatch.setattr(agents_run, "checked", lambda condition, data: data.decode("utf-8"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    (tmp_path / "skill.md").write_bytes(_skill().encode())
    args = types.SimpleNamespace(skill=tmp_path / "skill.md", cwd=tmp_path / "empty", workers=1, pilot=False,
                                 control=False, line_9=False)
    setattr(args, flag, True)
    assert agents_run.cmd_run(args) == 0
    assert len(planned) == len(set(planned)) == calls
    assert {job[2] for job in planned} == set(models)
    # One condition directly after the other, so that a change of the model over time hits both.
    assert [job[1] for job in planned[:4]] == (conditions * 4)[:4]
    assert {job[0] for job in planned} == set(agents_run.CONTROL)

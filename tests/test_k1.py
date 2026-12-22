import json
import pathlib
import types

import pytest

yaml = pytest.importorskip("yaml")

from kmgym import compare, k1, k2, probe  # noqa: E402

V1 = """\
id: a
namespace: n
tasks:
  - id: echo
    type: io.kestra.plugin.core.debug.Echo
    format: hi

outputs:
  - id: ok
    type: BOOLEAN
    value: true"""
V2 = V1.replace("debug.Echo", "log.Log").replace("format:", "message:").replace("BOOLEAN", "BOOL")


def test_the_end_task_is_last_and_everything_else_stays():
    adapted = k1.adapt(V1)
    assert adapted.replace(k1.END_TASK, "") == V1
    assert [t["id"] for t in yaml.safe_load(adapted)["tasks"]] == ["echo", "kmgym_end"]


def test_the_end_task_after_a_file_without_a_final_newline():
    source = V1[: V1.index("\n\noutputs")]
    assert [t["id"] for t in yaml.safe_load(k1.adapt(source))["tasks"]] == ["echo", "kmgym_end"]


@pytest.mark.parametrize("change, expected", [
    ("", True),
    ("\ntriggers:\n  - id: t\n    type: io.kestra.plugin.core.trigger.Schedule\n", False),
    ("\nvariables:\n  p: \"{{ secret('X') }}\"\n", False),
    ("\nerrors:\n  - id: e\n    type: io.kestra.plugin.jira.issues.Create\n", False),
])
def test_selection(change, expected):
    assert k1.selected(V1 + change) is expected


def _pool(tmp_path):
    for kind, text in (("inputs", V1), ("outputs", V2)):
        (tmp_path / kind).mkdir()
        (tmp_path / kind / "a.yaml").write_text(text, encoding="utf-8")
    (tmp_path / "pool.json").write_text(json.dumps([{"path": "a.yaml", "rewritten": True, "log": "exit=0\n"}]))
    return tmp_path


def test_build_keeps_the_rewrite_and_writes_the_runs(tmp_path):
    out = tmp_path / "k1"
    k1.build(_pool(tmp_path), out, {"a.yaml": k1.Case("a", {"default": {}})})
    v1, v2 = ((out / "a" / f).read_text(encoding="utf-8") for f in ("v1.yaml", "v2_observed_kestra_migrate.yaml"))
    assert k1.changed_lines(v1, v2) == k1.changed_lines(V1, V2) != []
    assert json.loads((out / "a" / "runs.json").read_text()) == {"default": {}}


def test_build_refuses_another_selection_and_stray_files(tmp_path):
    pool, out = _pool(tmp_path), tmp_path / "k1"
    with pytest.raises(k2.BuildError, match="selection changed"):
        k1.build(pool, out, {"b.yaml": k1.Case("b")})
    cases = {"a.yaml": k1.Case("a", {"default": {}})}
    k1.build(pool, out, cases)
    (out / "a" / "note.txt").write_text("x")
    with pytest.raises(k2.BuildError, match="note.txt"):
        k1.build(pool, out, cases)


def test_committed_cases_are_the_built_ones():
    root = pathlib.Path(__file__).parents[1] / k1.ROOT
    built = {c.name: c.runs for c in k1.CASES.values() if c.runs is not None}
    assert {p.name for p in root.iterdir() if p.is_dir()} == set(built)
    for name, runs in built.items():
        assert json.loads((root / name / "runs.json").read_text(encoding="utf-8")) == runs


class FakeKestra:
    def __init__(self, start=None, level="WARN", logs_after=0, outputs=None, delete=200, stray=False):
        self.start, self.level, self.logs_after, self.outputs = start, level, logs_after, outputs
        self.delete, self.stray, self.bodies, self.log_reads, self.count = delete, stray, [], 0, 0

    def call(self, method, path, body=None, content_type=None):
        if method == "POST" and path.startswith("/executions/"):
            self.bodies.append(body.decode())
            if 'name="name"\r\n\r\nother\r\n' in body.decode():
                return 422, {"message": "Flow execution blocked"}
            if self.start:
                return self.start
            self.count += 1
            execution = f"exec{self.count}"
            probe.RAW.append({"m": "kmgym_end", "body": "reached", "execution": "else" if self.stray else execution})
            return 200, {"id": execution, "outputs": self.outputs}
        if method == "POST":
            return 200, {}
        if path.startswith("/logs/"):
            self.log_reads += 1
            execution = path.rsplit("/", 1)[1]
            lines = [{"taskId": "echo", "level": self.level, "timestamp": "2", "message": f"hi {execution} kestra:///x/y.txt"},
                     {"taskId": "kmgym_end", "level": "DEBUG", "timestamp": "1", "message": "other task"}]
            return 200, lines if self.log_reads > self.logs_after else []
        if method == "DELETE":
            return self.delete, {}
        return 200, {"id": "x", "state": {"current": "SUCCESS"}}


@pytest.fixture
def kestra(monkeypatch):
    def make(**kw):
        fake = FakeKestra(**kw)
        clock = types.SimpleNamespace(time=lambda: 0, sleep=lambda s: None)
        monkeypatch.setattr(probe, "call", fake.call)
        monkeypatch.setattr(probe, "time", clock)
        monkeypatch.setattr(k1, "time", clock)
        return fake
    return make


def test_one_record_holds_every_run_with_ids_and_uris_masked(kestra):
    kestra(outputs={"b": 1, "a": True}, logs_after=2)
    record = k1.run_case(k1.adapt(V1), {"ok": {"name": "kestra"}, "bad": {"name": "other"}}, "k1-a")
    assert record["outcome"] == "SUCCESS+NOT_STARTED"
    assert record["effects"] == [
        "ok: sent kmgym_end reached",
        "ok: log echo WARN hi <execution> <storage uri>",
        'ok: outputs {"a": true, "b": 1}',
        "bad: not started",
    ]
    assert record["runs"]["bad"]["reply"] == {"message": "Flow execution blocked"}


def _verdict(old, new):
    rows, broken = compare.compare_runs({"a/v1": [old] * 2}, {"a/v2_observed_kestra_migrate": [new] * 2})
    assert not broken
    return rows[-1].rsplit(" ", 1)[1]


def test_compare_sees_a_changed_level_a_changed_output_and_a_run_that_is_no_longer_refused(kestra):
    runs = {"ok": {"name": "kestra"}, "bad": {"name": "other"}}

    def record(runs=runs, **kw):
        kestra(**kw)
        return k1.run_case(k1.adapt(V1), runs, "k1-a")

    assert _verdict(record(), record()) == "same"
    assert _verdict(record(), record(level="INFO")) == "different"
    assert _verdict(record(), record(outputs={"ok": "true"})) == "different"
    assert _verdict(record(), record(runs={"ok": {"name": "kestra"}, "bad": {"name": "kestra"}})) == "different"


@pytest.mark.parametrize("fault", [{"start": (500, "down")}, {"start": (200, "text")}, {"stray": True}, {"delete": 500}])
def test_a_harness_fault_is_an_error_and_never_a_result(kestra, fault):
    kestra(**fault)
    record = k1.run_case(k1.adapt(V1), {"default": {}}, "k1-a")
    assert record["error"]
    with pytest.raises(compare.GradingError):
        compare.compare_runs({"a/v1": [record]}, {"a/v2_good": [record]})

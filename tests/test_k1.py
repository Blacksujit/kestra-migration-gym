import json
import pathlib
import threading
import types
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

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
    built = {c.name: c.runs for c in k1.CASES.values() if not c.dropped}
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
            probe.RAW.append({"method": "POST", "m": "kmgym_end", "body": "reached", "authorization": "", "at": 0,
                              "execution": "else" if self.stray else execution})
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
        return 200, {"id": "x", "state": {"current": "SUCCESS"}, "taskRunList": [{"taskId": "echo", "outputs": {"n": 2}}]}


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
        "ok: sent POST kmgym_end reached",
        "ok: log echo WARN hi <execution> <storage uri>",
        'ok: outputs {"a": true, "b": 1}',
        "bad: not started",
    ]
    assert record["runs"]["bad"]["reply"] == {"message": "Flow execution blocked"}
    raw = record["runs"]["ok"]
    assert [e["taskId"] for e in raw["all_logs"]] == ["echo", "kmgym_end"]
    assert raw["task_runs"] == [{"taskId": "echo", "outputs": {"n": 2}}]


def test_task_outputs_come_from_the_task_runs_or_from_the_server(monkeypatch):
    asked = []

    def call(method, path, body=None, content_type=None):
        asked.append((method, path, body, content_type))
        return replies.pop(0)

    monkeypatch.setattr(probe, "call", call)
    assert k1.task_outputs("e", [{"taskId": "a", "outputs": {"size": 2}}]) == {"a": {"size": 2}}
    assert asked == []
    replies = [(200, {"result": '{"a": {"size": 3}}'}), (404, "gone")]
    assert k1.task_outputs("e", [{"taskId": "a"}]) == {"a": {"size": 3}}
    assert asked == [("POST", "/executions/e/actions/eval", b"{{ outputs | toJson }}", "text/plain")]
    assert k1.task_outputs("e", [{"taskId": "a"}]) == {"unreadable": [404, "gone"]}


def test_only_runs_the_named_case_and_refuses_an_unknown_one(tmp_path, monkeypatch):
    for case in ("a", "b"):
        (tmp_path / case).mkdir()
        (tmp_path / case / "v1.yaml").write_text(V1, encoding="utf-8")
        (tmp_path / case / "runs.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(k1, "run_case", lambda *_: {"outcome": "SUCCESS"})
    k1.run_all(tmp_path, "v1", 3, tmp_path / "out.json", "b")
    assert {k: len(v) for k, v in json.loads((tmp_path / "out.json").read_text()).items()} == {"b/v1": 3}
    with pytest.raises(SystemExit, match="no case"):
        k1.run_all(tmp_path, "v1", 3, tmp_path / "out.json", "c")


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


def test_addresses_and_swaps_change_and_the_end_task_sends_the_values():
    source = V1.replace("format: hi", 'format: "https://dummyjson.com/products?limit=5 PT5M"')
    adapted = k1.adapt(source, "x={{ inputs.x ?? 'skipped' }}", (("PT5M", "PT5S"),))
    tasks = yaml.safe_load(adapted)["tasks"]
    assert tasks[0]["format"] == "http://localhost:9000/products?limit=5 PT5S"
    assert tasks[-1]["body"] == "x={{ inputs.x ?? 'skipped' }}"


@pytest.mark.parametrize("text, swaps, message", [
    ("https://example.org/a", (), "would still call"),
    ("PT5M PT5M", (("PT5M", "PT5S"),), "2 times"),
    ("hi", (("PT5M", "PT5S"),), "0 times"),
])
def test_a_flow_that_cannot_be_adapted_is_refused(text, swaps, message):
    with pytest.raises(k2.BuildError, match=message):
        k1.adapt(V1.replace("format: hi", f"format: {text}"), swaps=swaps)


def test_a_dropped_case_is_listed_with_its_reason_and_not_built(tmp_path):
    out = tmp_path / "k1"
    k1.build(_pool(tmp_path), out, {"a.yaml": k1.Case("a", dropped="v1 was refused")})
    assert [p.name for p in out.iterdir()] == ["SAMPLE.md"]
    assert "dropped at gate 1: v1 was refused" in (out / "SAMPLE.md").read_text(encoding="utf-8")


def test_the_fetch_control_is_the_tool_output_plus_a_task_filter():
    folder = pathlib.Path(__file__).parents[1] / k1.ROOT / "fetch"
    tool, control = (yaml.safe_load((folder / f).read_text(encoding="utf-8"))
                     for f in ("v2_observed_kestra_migrate.yaml", "v2_good_tasks_id.yaml"))
    removed = [t.pop("tasksId") for t in control["tasks"] if t["type"].endswith("logs.Fetch")]
    assert removed == [["log_info", "log_warn"]] * 2
    assert control == tool


@pytest.fixture
def recorder():
    server = ThreadingHTTPServer(("127.0.0.1", 0), k1.Recorder)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    probe.RAW.clear()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()
    probe.RAW.clear()


def test_the_recorder_keeps_method_path_credentials_and_body(recorder):
    def send(path, **kw):
        with urllib.request.urlopen(urllib.request.Request(recorder + path, **kw), timeout=5) as reply:
            return reply.read()

    auth = "/styled/auth/basic-auth-results.html"
    assert json.loads(send("/products?limit=5"))["products"][0]["id"] == 1
    send("/api/products", data=b"hello")
    send(auth, headers={"Authorization": "Basic eA=="})
    with pytest.raises(urllib.error.HTTPError) as refused:
        send(auth)
    assert refused.value.code == 401 and refused.value.headers["WWW-Authenticate"].startswith("Basic")
    assert [(e["method"], e["m"], e["authorization"], e["body"]) for e in probe.RAW] == [
        ("GET", "/products?limit=5", "", ""), ("POST", "/api/products", "", "hello"),
        ("GET", auth, "Basic eA==", ""), ("GET", auth, "", "")]


@pytest.mark.parametrize("name", ["delay", "pauseDuration"])
def test_the_pause_is_read_under_both_names(name):
    flow = f"tasks:\n  - {{id: p, type: {k1.PAUSE}, {name}: PT5S}}\n  - {{id: q, type: x}}\n"
    assert k1.pauses(flow) == {"p": 5}


@pytest.mark.parametrize("state, at, line", [
    ("PAUSED", 1.5, "next request at least 1 s later: True"),
    ("PAUSED", 0.2, "next request at least 1 s later: False"),
    ("PAUSED", None, "next request at least 1 s later: False"),
    ("RUNNING", 1.5, "never paused"),
])
def test_a_pause_that_was_skipped_or_cut_short_is_seen(monkeypatch, state, at, line):
    task_run = {"taskId": "p", "state": {"histories": [{"state": state, "date": "1970-01-01T00:01:40.123456789Z"}]}}
    monkeypatch.setattr(probe, "_execution", lambda _: {"taskRunList": [task_run]})
    sent = [{"at": 99.0}] + ([] if at is None else [{"at": 100.123456 + at}])
    assert k1.pause_lines("e", {"p": 1}, sent)[0] == [f"pause p: {line}"]


@pytest.mark.parametrize("folder, flows, original, tool", [
    ("2026-12-23_run51168718138", 14, {("SUCCESS", 2): 59, ("FAILED", 1): 1}, {("SUCCESS", 2): 56, ("FAILED", 3): 4}),
    ("2026-12-23_run51359309258", 17, {("SUCCESS", 2): 60}, {("SUCCESS", 2): 56, ("FAILED", 3): 4}),
])
def test_the_committed_evidence_runs_support_the_k1_claim(folder, flows, original, tool):
    # Counted from the raw records, not through compare.py, so the claim does not rest on the grader alone.
    run = pathlib.Path(__file__).parents[1] / "results" / folder / "k1"
    v1, v2, fetch_v1, fetch_v2 = (json.loads((run / f"{name}.json").read_text(encoding="utf-8"))
                                  for name in ("v1", "v2", "fetch-v1", "fetch-v2"))
    assert all(len(records) == 10 for records in [*v1.values(), *v2.values()])
    assert not any("error" in r for data in (v1, v2, fetch_v1, fetch_v2) for records in data.values() for r in records)

    def seen(records):
        return {json.dumps([r["outcome"], r["effects"]]) for r in records}

    cases = {key.split("/")[0] for key in v1}
    assert len(cases) == flows and all(len(seen(records)) == 1 for records in v1.values())
    same = {c for c in cases if seen(v2[f"{c}/v2_observed_kestra_migrate"]) == seen(v1[f"{c}/v1"])}
    # fetch fails too rarely to show in 10 repeats every time, and the original also failed once, for another
    # reason. So fetch is judged below by the number of lines it counted: 3 is seen only with the tool's output.
    assert cases - same <= {"fetch"}

    def sizes(key, *sources):
        counts = {}
        for record in (r for source in sources for r in source[key]):
            raw = record["runs"]["default"]
            pair = raw["state"], raw["task_outputs"]["fetch_info"]["size"]
            counts[pair] = counts.get(pair, 0) + 1
        return counts

    assert sizes("fetch/v1", v1, fetch_v1) == original
    assert sizes("fetch/v2_observed_kestra_migrate", v2, fetch_v2) == tool
    assert sizes("fetch/v2_good_tasks_id", v2, fetch_v2) == {("SUCCESS", 2): 60}


def test_the_three_moved_flows_did_what_was_predicted_and_not_only_the_same():
    run = pathlib.Path(__file__).parents[1] / "results" / "2026-12-23_run51359309258" / "k1"
    for version, variant in (("v1", "v1"), ("v2", "v2_observed_kestra_migrate")):
        data = json.loads((run / f"{version}.json").read_text(encoding="utf-8"))
        for record in data[f"kv_store_purge/{variant}"]:
            assert [s["body"] for s in record["runs"]["default"]["sent"]] == ["purged=1 live=yes"]
        for record in data[f"microservices_and_apis/{variant}"]:
            sent = {name: [s["m"] for s in raw["sent"]] for name, raw in record["runs"].items()}
            assert sent == {"up": ["/health", "kmgym_end"], "unreachable": ["/api/slack", "kmgym_end"]}
        for record in data[f"runif_task_attribute/{variant}"]:
            assert [e.split(":")[0] for e in record["effects"] if " log step2 " in e] == ["true"]


def test_a_moved_flow_needs_a_trigger_and_the_others_must_not_have_one():
    plain = "id: a\nnamespace: b\ntasks:\n  - id: t\n    type: io.kestra.plugin.core.log.Log\n    message: hi\n"
    scheduled = plain + "triggers:\n  - id: s\n    type: io.kestra.plugin.core.trigger.Schedule\n    cron: '0 0 * * *'\n"
    assert k1.selected(plain) and not k1.selected(scheduled)
    assert k1.selected(scheduled, moved=True) and not k1.selected(plain, moved=True)


def test_a_namespace_the_flow_names_exists_during_the_run_and_is_removed(kestra, monkeypatch):
    fake, calls = kestra(), []

    def call(method, path, body=None, content_type=None):
        calls.append((method, path, (body or b"").decode()))
        return fake.call(method, path, body, content_type)

    monkeypatch.setattr(probe, "call", call)
    record = k1.run_case(k1.adapt(V1), {"default": {}}, "k1-a", namespaces=["company"])
    assert record["outcome"] == "SUCCESS" and "error" not in record
    saved = [i for i, (m, p, b) in enumerate(calls) if (m, p) == ("POST", "/flows") and "namespace: company" in b]
    started = [i for i, (m, p, _) in enumerate(calls) if m == "POST" and p.startswith("/executions/")]
    assert len(saved) == 1 and saved[0] < started[0]
    assert [p for m, p, _ in calls if m == "DELETE"] == ["/flows/n/k1-a", "/flows/company/k1-a-ns"]


def test_a_namespace_that_cannot_be_created_is_an_error_and_the_flow_is_still_deleted(kestra, monkeypatch):
    fake, deleted = kestra(), []

    def call(method, path, body=None, content_type=None):
        if method == "DELETE":
            deleted.append(path)
        if path == "/flows" and b"namespace: company" in body:
            return 422, "refused"
        return fake.call(method, path, body, content_type)

    monkeypatch.setattr(probe, "call", call)
    record = k1.run_case(k1.adapt(V1), {"default": {}}, "k1-a", namespaces=["company"])
    assert record["outcome"] == "ERROR" and "cannot create namespace company" in record["error"]
    assert deleted == ["/flows/n/k1-a"]


def _run(state, *sent):
    return {"runs": {"default": {"state": state, "sent": [{"m": m} for m in sent]}}}


@pytest.mark.parametrize("records, usable", [
    ([_run("SUCCESS", "kmgym_end")] * 2, True),
    ([_run("WARNING", "/x", "kmgym_end")] * 2, True),
    ([{"runs": {"default": {"state": "NOT_STARTED", "status": 422}}}] * 2, True),
    ([_run("SUCCESS", "kmgym_end"), _run("FAILED")], True),  # differing repeats are left to compare
    ([_run("FAILED")] * 2, False),
    ([_run("FAILED", "kmgym_end")] * 2, False),
    ([_run("SUCCESS", "/x")] * 2, False),
])
def test_a_v1_run_that_never_reached_the_end_is_no_reference(records, usable):
    assert (k1.unusable_references({"a/v1": records}) == []) is usable


def test_merge_fails_when_a_flow_fails_on_both_versions(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(k2, "merge", lambda *_: ({"a/v1": [_run("FAILED")]}, {}, []))
    assert k1.main(["merge", "x.json"]) == 1
    assert "a/v1 run default" in capsys.readouterr().err

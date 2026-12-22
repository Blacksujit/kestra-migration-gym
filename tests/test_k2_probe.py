import io
import json
import types

import pytest

from kmgym import probe

DOWN = "id: x\nnamespace: company.team\ntasks: []\n"
NEG = "id: extract\nnamespace: other\ntasks: []\n"
POS = "id: extract\nnamespace: company.team\ntasks: []\n"


class FakeKestra:
    """The API and the clock. `fires` maps an upstream namespace/id to the delay before the downstream starts."""

    def __init__(self, fires=None, search_status=200, save_status=200, rejected_upstream=False,
                 unknown_trigger=False, effect_execution=None):
        self.now, self.calls, self.deleted, self.updated = 1000.0, [], [], []
        self.fires = fires or {}
        self.search_status, self.save_status, self.rejected_upstream = search_status, save_status, rejected_upstream
        self.unknown_trigger, self.effect_execution = unknown_trigger, effect_execution
        self.pending, self.downstream, self.count = [], {}, 0
        self.timed = []

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds
        for item in list(self.pending):
            due, upstream = item
            if due <= self.now:
                self.pending.remove(item)
                execution_id = f"down-{len(self.downstream)}"
                self.downstream[execution_id] = "unrelated" if self.unknown_trigger else upstream
                flow = [c for c in self.calls if c[1].startswith("/executions/company.team/extract")]
                probe.RAW.append({"m": "send", "body": f"by {upstream} at 2026-12-22T01:02:03.456Z in {execution_id} of k2-a {len(flow) and ''}",
                                  "execution": self.effect_execution or execution_id})

    def call(self, method, path, body=None, content_type=None):
        self.calls.append((method, path))
        self.timed.append((method, path, self.now))
        if path == "/flows/validate":
            return 200, []
        if method == "PUT":
            self.updated.append(body.decode())
            return 200, {}
        if method == "POST" and path == "/flows":
            downstream = body.decode().startswith("id: k2-a")
            if downstream:
                return self.save_status, {}
            return (422, "no") if self.rejected_upstream else (200, {})
        if method == "POST":
            _, _, namespace, flow_id = path.split("/")
            self.count += 1
            upstream = f"up-{self.count}"
            key = f"{namespace}/{flow_id}"
            if key in self.fires:
                self.pending.append((self.now + self.fires[key], upstream))
            return 200, {"id": upstream}
        if method == "GET" and path.startswith("/executions?"):
            if self.search_status != 200:
                return self.search_status, "server error"
            hits = [{"id": i, "namespace": "company.team", "flowId": "k2-a"} for i in self.downstream]
            return 200, {"results": hits, "total": len(hits)}
        if method == "GET" and path.startswith("/executions/"):
            execution_id = path.rsplit("/", 1)[1]
            found = {"id": execution_id, "state": {"current": "SUCCESS"}}
            if execution_id in self.downstream:
                found["trigger"] = {"variables": {"executionId": self.downstream[execution_id]}}
            return 200, found
        if method == "DELETE":
            self.deleted.append(path)
            return 200, True
        raise AssertionError((method, path))


@pytest.fixture
def kestra(monkeypatch):
    def make(**kw):
        fake = FakeKestra(**kw)
        monkeypatch.setattr(probe, "call", fake.call)
        monkeypatch.setattr(probe, "time", types.SimpleNamespace(time=fake.time, sleep=fake.sleep))
        probe.RAW.clear()
        return fake
    return make


def test_waits_are_the_amendment_6_constants():
    assert (probe.NEGATIVE_WAIT_S, probe.SETTLE_S, probe.TRIGGER_WAIT_S) == (10, 5, 60)


def _registration_gap(fake):
    saves = [t for m, p, t in fake.timed if m == "POST" and p == "/flows"]
    first = next(t for m, p, t in fake.timed if m == "POST" and p.startswith("/executions/"))
    return first - max(saves)


def test_the_first_upstream_waits_for_the_triggers_to_register(kestra):
    fake = kestra()
    result = probe.run_k2(DOWN, [NEG], [POS], "k2-a")
    assert probe.REGISTER_WAIT_S == 10
    assert _registration_gap(fake) == 10
    assert result["register_wait_s"] == 10


def test_the_pilot_can_override_the_registration_wait(kestra):
    fake = kestra()
    result = probe.run_k2(DOWN, [NEG], [POS], "k2-a", register_wait=0)
    assert (_registration_gap(fake), result["register_wait_s"]) == (0, 0)


@pytest.mark.parametrize("extra, wait", [([], 10), (["--register-wait", "0"], 0)])
def test_register_wait_option_reaches_every_k2_run(monkeypatch, tmp_path, extra, wait):
    case = tmp_path / "corpus" / "k2" / "one"
    case.mkdir(parents=True)
    for name in ("v1", "upstream", "upstream_neg"):
        (case / f"{name}.yaml").write_text("id: a\n")
    seen = []
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(probe, "run_k2", lambda *a, register_wait: seen.append(register_wait) or {})
    monkeypatch.setattr(probe, "ThreadingHTTPServer",
                        lambda *a: types.SimpleNamespace(serve_forever=lambda: None))
    monkeypatch.setattr(probe, "wait_ready", lambda: seen.append("api"))
    monkeypatch.setattr(probe, "wait_executor", lambda: seen.append("executor"))
    monkeypatch.setattr("sys.argv", ["probe", "--major", "v1", "--k2", "--out", "o.json", *extra])
    probe.main()
    assert seen == ["api", "executor", wait, wait]  # no case is saved before the executor works


def test_the_executor_check_runs_one_flow_and_deletes_it(kestra):
    fake = kestra()
    probe.wait_executor()
    assert [c for c in fake.calls if c[0] == "POST"] == [("POST", "/flows"), ("POST", "/executions/kmgym.ready/ready")]
    assert fake.deleted == ["/flows/kmgym.ready/ready"]


@pytest.mark.parametrize("state", ["FAILED", "TIMEOUT"])
def test_an_executor_that_does_not_finish_the_check_stops_the_run(kestra, monkeypatch, state):
    fake = kestra()
    monkeypatch.setattr(probe, "wait_state", lambda execution_id: state)
    with pytest.raises(SystemExit, match=state):
        probe.wait_executor()
    assert fake.deleted == ["/flows/kmgym.ready/ready"]


def test_an_executor_check_that_cannot_be_saved_stops_the_run(kestra):
    kestra(rejected_upstream=True)
    with pytest.raises(SystemExit, match="422"):
        probe.wait_executor()


def test_register_wait_is_refused_outside_k2(monkeypatch):
    monkeypatch.setattr(probe, "ThreadingHTTPServer", lambda *a: pytest.fail("started the recorder"))
    monkeypatch.setattr("sys.argv", ["probe", "--major", "v1", "--out", "o.json", "--register-wait", "0"])
    with pytest.raises(SystemExit):
        probe.main()


def test_positive_fires_negative_does_not_and_markers_replace_run_specific_values(kestra):
    fake = kestra(fires={"company.team/extract": 2})
    result = probe.run_k2(DOWN, [NEG], [POS], "k2-a")
    assert "error" not in result
    assert result["outcome"] == "SUCCESS"
    assert result["effects"] == ["send by <upstream> at <time>Z in <execution> of <flow> "]
    assert result["negative"] == {"outcome": "NOT_TRIGGERED", "effects": []}
    assert result["executions"] == [{"id": "down-0", "state": "SUCCESS", "phase": "positive", "upstream": "up-2"}]
    assert result["raw_effects"][0]["phase"] == "positive"
    assert result["raw_effects"][0]["body"].startswith("by up-2 at 2026-12-22T01:02:03.456Z in down-0")
    assert fake.deleted == ["/flows/company.team/k2-a", "/flows/other/extract", "/flows/company.team/extract"]


def test_a_negative_that_fires_late_is_still_counted_as_the_negative(kestra):
    # Longer than the negative wait: the downstream appears while the positive phase is running.
    kestra(fires={"other/extract": probe.NEGATIVE_WAIT_S + 2, "company.team/extract": 3})
    result = probe.run_k2(DOWN, [NEG], [POS], "k2-a")
    assert result["negative"]["outcome"] == "SUCCESS"
    assert result["negative"]["effects"][0].startswith("send by <upstream_neg>")
    assert result["outcome"] == "SUCCESS"
    assert [e["phase"] for e in result["executions"]] == ["negative", "positive"]


def test_not_triggered_waits_for_the_whole_trigger_window(kestra):
    fake = kestra()
    result = probe.run_k2(DOWN, [NEG], [POS], "k2-a")
    assert (result["outcome"], result["effects"], result["executions"]) == ("NOT_TRIGGERED", [], [])
    waited = fake.now - 1000.0
    total = probe.REGISTER_WAIT_S + probe.NEGATIVE_WAIT_S + probe.TRIGGER_WAIT_S + probe.SETTLE_S
    assert total <= waited < total + 10


def test_upstreams_that_share_an_id_are_updated_between_the_phases(kestra):
    negative = POS + "description: ends in another state\n"
    fake = kestra()
    result = probe.run_k2(DOWN, [negative], [POS], "k2-a")
    assert "error" not in result
    writes = [c for c in fake.calls if c[0] in ("PUT", "POST") and c[1] != "/flows/validate"]
    assert writes == [
        ("POST", "/flows"), ("POST", "/flows"), ("POST", "/executions/company.team/extract"),
        ("PUT", "/flows/company.team/extract"), ("POST", "/executions/company.team/extract"),
    ]
    assert fake.updated == [POS]
    assert fake.deleted == ["/flows/company.team/k2-a", "/flows/company.team/extract"]


def test_two_executions_show_in_the_outcome(kestra):
    fake = kestra(fires={"company.team/extract": 1})
    result = probe.run_k2(DOWN, [NEG], [POS, POS], "k2-a")
    assert result["outcome"] == "SUCCESS+SUCCESS"
    assert len(result["effects"]) == 2
    assert fake.count == 3


@pytest.mark.parametrize(
    "kwargs, error",
    [
        ({"search_status": 500, "fires": {"company.team/extract": 1}}, "execution search failed"),
        ({"rejected_upstream": True}, "upstream was rejected"),
        ({"unknown_trigger": True, "fires": {"company.team/extract": 1}}, "matches neither phase"),
        ({"effect_execution": "ghost", "fires": {"company.team/extract": 1}}, "effect from an unknown execution"),
    ],
)
def test_harness_failure_is_an_error_and_never_not_triggered(kestra, kwargs, error):
    fake = kestra(**kwargs)
    result = probe.run_k2(DOWN, [NEG], [POS], "k2-a")
    assert result["outcome"] == "ERROR"
    assert error in result["error"]
    assert "/flows/company.team/k2-a" in fake.deleted


def _search_replies(monkeypatch, *replies):
    """The search returns each reply in turn, then repeats the last one. Gives back the calls and the sleeps."""
    calls, sleeps = [], []

    def call(method, path, *args):
        calls.append(path)
        return 200, replies[min(len(calls), len(replies)) - 1]
    monkeypatch.setattr(probe, "call", call)
    monkeypatch.setattr(probe, "time", types.SimpleNamespace(sleep=sleeps.append))
    return calls, sleeps


def _page(count, total):
    return {"results": [{"id": f"e{i}", "namespace": "ns", "flowId": "f"} for i in range(count)], "total": total}


def test_a_search_whose_total_is_ahead_of_its_results_is_read_again(monkeypatch):
    # Run 51049072620: 2.x answered total 1 with no results while the execution was being indexed.
    calls, sleeps = _search_replies(monkeypatch, _page(0, 1), _page(0, 1), _page(1, 1))
    assert probe._downstream("ns", "f") == ["e0"]
    assert (len(calls), len(sleeps)) == (3, 2)


def test_a_search_that_never_catches_up_is_an_error(monkeypatch):
    calls, _ = _search_replies(monkeypatch, _page(0, 1))
    with pytest.raises(probe.HarnessError, match="0 of 1 executions"):
        probe._downstream("ns", "f")
    assert len(calls) == probe.SEARCH_TRIES


def test_a_full_page_is_an_error_at_once(monkeypatch):
    calls, _ = _search_replies(monkeypatch, _page(100, 101))
    with pytest.raises(probe.HarnessError, match="do not fit one page"):
        probe._downstream("ns", "f")
    assert len(calls) == 1


def test_rejected_variant_runs_nothing(kestra):
    fake = kestra(save_status=422)
    result = probe.run_k2(DOWN, [NEG], [POS], "k2-a")
    assert (result["outcome"], result["negative"]) == ("REJECTED", {"outcome": "REJECTED"})
    assert "effects" not in result
    assert [c for c in fake.calls if c[1].startswith("/executions")] == []


def test_recorder_records_the_post_body_and_execution():
    probe.RAW.clear()
    request = probe.Recorder.__new__(probe.Recorder)
    request.path = "/e?m=send&x=abc"
    request.headers = {"Content-Length": "6"}
    request.rfile, request.wfile = io.BytesIO("héllo".encode()), io.BytesIO()
    request.send_response = request.send_header = lambda *a: None
    request.end_headers = lambda: None
    request.do_POST()
    assert probe.RAW == [{"m": "send", "body": "héllo", "execution": "abc"}]


def test_units_order_and_shards(tmp_path):
    for case in ("b", "a"):
        (tmp_path / case).mkdir()
        for name in ("v1", "v2_observed_kestra_migrate", "v2_good_pr15", "upstream", "upstream_neg"):
            (tmp_path / case / f"{name}.yaml").write_text("id: a\n")
    assert probe.k2_units(tmp_path, "v1") == [("a", "v1"), ("b", "v1")]
    v2 = probe.k2_units(tmp_path, "v2")
    assert v2 == [("a", "v2_good_pr15"), ("b", "v2_good_pr15"),
                  ("a", "v2_observed_kestra_migrate"), ("b", "v2_observed_kestra_migrate")]
    assert probe.shard(v2, "1/3") + probe.shard(v2, "2/3") + probe.shard(v2, "3/3") == [v2[0], v2[3], v2[1], v2[2]]
    (tmp_path / "PILOT").write_text("b\n")
    assert probe.k2_units(tmp_path, "v1") == [("b", "v1")]
    (tmp_path / "PILOT").write_text("nope\n")
    with pytest.raises(SystemExit, match="nope"):
        probe.k2_units(tmp_path, "v1")


@pytest.mark.parametrize("value", ["0/3", "4/3", "1", "a/b"])
def test_bad_shard_is_refused(value):
    with pytest.raises(SystemExit):
        probe.shard([1], value)


def test_phases_of_a_case_folder(tmp_path):
    for name, text in (("upstream", "first"), ("upstream_neg", "neg")):
        (tmp_path / f"{name}.yaml").write_text(text)
    assert probe.k2_upstreams(tmp_path) == (["neg"], ["first"])
    (tmp_path / "upstream_neg.yaml").unlink()
    (tmp_path / "upstream_2.yaml").write_text("second")
    assert probe.k2_upstreams(tmp_path) == (["first"], ["second"])
    (tmp_path / "upstream_2.yaml").unlink()
    with pytest.raises(SystemExit, match="negative upstream"):
        probe.k2_upstreams(tmp_path)

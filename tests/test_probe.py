import pathlib
import types

import pytest

from kmgym import probe

DOWN = "id: x\nnamespace: company.team\ntasks: []\n"
UP = "id: y\nnamespace: company.engineering.probe\ntasks: []\n"
PLAIN = "id: x\nnamespace: gym\ntasks: []\n"


class FakeKestra:
    """Stands in for the Kestra API and the clock. Every sleep moves the clock forward."""

    def __init__(self, fires=True, delete_status=200, save_status=200, search_status=200):
        self.now, self.calls, self.flows = 1000.0, [], set()
        self.fires, self.delete_status, self.save_status = fires, delete_status, save_status
        self.search_status = search_status
        self.executions = {}

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds

    def call(self, method, path, body=None, content_type=None):
        self.calls.append((method, path))
        if path == "/flows/validate":
            return 200, []
        if method == "POST" and path == "/flows":
            if self.save_status < 300:
                self.flows.add(body.decode().split("\n")[0])
            return self.save_status, {}
        if method == "POST" and path.startswith("/executions/"):
            _, _, ns, flow_id = path.split("/")
            self.executions[f"e-{flow_id}"] = (ns, flow_id)
            return 200, {"id": f"e-{flow_id}"}
        if method == "GET" and path.startswith("/executions?"):
            if self.search_status != 200:
                return self.search_status, "server error"
            flow_id = path.split("flowId=")[1].split("&")[0]
            hit = [{"id": f"e-{i}"} for _, i in self.executions.values() if i == flow_id]
            if not hit and self.fires and any(i.endswith("-up") for _, i in self.executions.values()):
                self.executions[f"e-{flow_id}"] = ("company.team", flow_id)
                hit = [{"id": f"e-{flow_id}"}]
            return 200, {"results": hit, "total": len(hit)}
        if method == "GET" and path.startswith("/executions/"):
            return 200, {"state": {"current": "FAILED" if path.endswith("-up") else "SUCCESS"}}
        if method == "DELETE":
            return self.delete_status, "boom" if self.delete_status >= 300 else True
        raise AssertionError((method, path))


@pytest.fixture
def kestra(monkeypatch):
    def make(**kw):
        fake = FakeKestra(**kw)
        monkeypatch.setattr(probe, "call", fake.call)
        monkeypatch.setattr(probe, "time", types.SimpleNamespace(time=fake.time, sleep=fake.sleep))
        return fake
    return make


def test_trigger_wait_is_60_seconds():
    assert probe.TRIGGER_WAIT_S == 60


def test_trigger_case_records_downstream_outcome_and_deletes_both_flows(kestra):
    fake = kestra()
    result = probe.run_trigger(DOWN, UP, "case-0")
    assert result["outcome"] == "SUCCESS"
    assert result["upstream_outcome"] == "FAILED"
    assert result["effects"] == []
    assert ("DELETE", "/flows/company.team/case-0") in fake.calls
    assert ("DELETE", "/flows/company.engineering.probe/case-0-up") in fake.calls
    assert ("POST", "/executions/company.engineering.probe/case-0-up") in fake.calls


def test_no_downstream_execution_is_not_triggered_and_flows_are_still_deleted(kestra):
    fake = kestra(fires=False)
    result = probe.run_trigger(DOWN, UP, "case-0")
    assert result["outcome"] == "NOT_TRIGGERED"
    assert result["upstream_outcome"] == "FAILED"
    waited = fake.now - 1000.0
    assert probe.TRIGGER_WAIT_S <= waited < probe.TRIGGER_WAIT_S + 20
    assert [c for c in fake.calls if c[0] == "DELETE"] == [
        ("DELETE", "/flows/company.team/case-0"),
        ("DELETE", "/flows/company.engineering.probe/case-0-up"),
    ]


def test_failed_execution_search_is_not_read_as_not_triggered(kestra):
    # NOT_TRIGGERED is the result C12 rests on, so an API error must not look like it.
    fake = kestra(search_status=500)
    result = probe.run_trigger(DOWN, UP, "case-0")
    assert result["outcome"] == "SEARCH_FAILED"
    assert result["detail"] == {"status": 500, "body": "server error"}
    assert len([c for c in fake.calls if c[0] == "DELETE"]) == 2


def test_failed_delete_is_recorded(kestra):
    kestra(delete_status=500)
    result = probe.run_trigger(DOWN, UP, "case-0")
    assert [d["flow"] for d in result["delete_failed"]] == ["case-0", "case-0-up"]
    assert result["delete_failed"][0]["status"] == 500


def test_rejected_variant_is_reported_and_nothing_else_runs(kestra):
    fake = kestra(save_status=422)
    result = probe.run_trigger(DOWN, UP, "case-0")
    assert result["outcome"] == "REJECTED"
    assert not [c for c in fake.calls if c[0] in ("DELETE",) or c[1].startswith("/executions")]


def test_plain_case_makes_the_same_calls_and_keys_as_before(kestra):
    fake = kestra()
    result = probe.run(PLAIN, "case-0")
    assert set(result) == {"validate", "save_status", "outcome", "effects"}
    assert result["outcome"] == "SUCCESS"
    assert fake.calls == [
        ("POST", "/flows/validate"),
        ("POST", "/flows"),
        ("POST", "/executions/gym/case-0"),
        ("GET", "/executions/e-case-0"),
    ]


def test_existing_cases_all_run_in_namespace_gym():
    for path in pathlib.Path(__file__).parent.parent.joinpath("cases").glob("*/v*.yaml"):
        if not (path.parent / "upstream.yaml").exists():
            assert probe.namespace_of(path.read_text()) == "gym", path


def test_namespace_of_reads_the_flow_namespace():
    assert probe.namespace_of(DOWN) == "company.team"

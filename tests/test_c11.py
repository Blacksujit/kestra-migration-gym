"""C11(a) classification and counting. All records here are hand-written, not captured from a server."""
import json

import pytest

from kmgym import c11

INSTALLED = [
    "io.kestra.plugin.core.log.Log",
    "io.kestra.plugin.core.http.Request",
    "io.kestra.plugin.slack.SlackIncomingWebhook",
]
OK_V1 = {"status": 200, "response": [{"index": 0, "namespace": "n", "flow": "f"}], "error": None}
OK_V2 = {"status": 200, "response": [{"index": 0, "namespace": "n", "flow": "f", "errors": []}], "error": None}


def v1_reject(text="Validation error: Invalid type: io.kestra.plugin.x.Y"):
    return {"status": 200, "response": [{"index": 0, "constraints": text}], "error": None}


def v2_reject(*details):
    errors = [{"detail": d, "pointer": "/tasks/0/type"} for d in details]
    return {"status": 200, "response": [{"index": 0, "errors": errors}], "error": None}


def rec(v1=OK_V1, v2=OK_V2, path="input-flows/a.yaml", warned=False):
    return {"path": path, "v1": v1, "v2": v2, "warned": warned}


def test_accepted():
    assert c11.classify(rec(), INSTALLED) == "accepted"


def test_rejected_by_errors_on_v2():
    r = rec(v2=v2_reject("tasks[log].message: must not be null"))
    assert c11.classify(r, INSTALLED) == "rejected"


def test_deprecated_constraints_string_also_rejects():
    r = rec(v2={"status": 200, "response": [{"index": 0, "constraints": "boom"}], "error": None})
    assert c11.classify(r, INSTALLED) == "rejected"


def test_missing_group_is_excluded():
    r = rec(v2=v2_reject("Invalid type: io.kestra.plugin.aws.s3.Upload"))
    assert c11.classify(r, INSTALLED) == "excluded_plugin_missing"


def test_missing_type_in_installed_group_is_rejection():
    r = rec(v2=v2_reject("Invalid type: io.kestra.plugin.slack.SlackRemoved"))
    assert c11.classify(r, INSTALLED) == "rejected"


def test_core_type_is_rejection_even_if_core_has_no_installed_type():
    r = rec(v2=v2_reject("Invalid type: io.kestra.plugin.core.flow.Removed"))
    assert c11.classify(r, []) == "rejected"
    r = rec(v2=v2_reject("Invalid type: io.kestra.core.tasks.Old"))
    assert c11.classify(r, []) == "rejected"


def test_one_installed_group_among_missing_ones_is_rejection():
    r = rec(v2=v2_reject("Invalid type: io.kestra.plugin.aws.s3.Upload",
                         "Invalid type: io.kestra.plugin.slack.Gone"))
    assert c11.classify(r, INSTALLED) == "rejected"


def test_other_error_next_to_missing_group_is_rejection():
    r = rec(v2=v2_reject("Invalid type: io.kestra.plugin.aws.s3.Upload", "id: must not be null"))
    assert c11.classify(r, INSTALLED) == "rejected"


def test_broken_input_wins_over_v2_result():
    for v2 in (OK_V2, v2_reject("x: bad"), v2_reject("Invalid type: io.kestra.plugin.aws.s3.Upload")):
        assert c11.classify(rec(v1=v1_reject(), v2=v2), INSTALLED) == "excluded_broken_input"


def test_transport_failure_is_error():
    down = {"status": None, "response": None, "error": "URLError('refused')"}
    assert c11.classify(rec(v2=down), INSTALLED) == "error"
    assert c11.classify(rec(v1=down), INSTALLED) == "error"


def test_non_2xx_and_odd_bodies_are_errors_never_accepted():
    for bad in ({"status": 500, "response": "oops", "error": None},
                {"status": 200, "response": [], "error": None},
                {"status": 200, "response": {"message": "x"}, "error": None},
                {"status": 200, "response": None, "error": None}):
        assert c11.classify(rec(v2=bad), INSTALLED) == "error"
        assert c11.classify(rec(v1=bad), INSTALLED) == "error"


def test_multi_document_file_rejected_if_any_document_is():
    v2 = {"status": 200, "response": [{"index": 0, "errors": []},
                                      {"index": 1, "errors": [{"detail": "x: bad"}]}], "error": None}
    assert c11.classify(rec(v2=v2), INSTALLED) == "rejected"


def test_group_of():
    assert c11.group_of("io.kestra.plugin.slack.SlackIncomingWebhook") == "io.kestra.plugin.slack"
    assert c11.group_of("io.kestra.plugin.notifications.slack.SlackExecution") == "io.kestra.plugin.notifications"


def test_invalid_types_from_v1_constraints_text():
    text = "Validation error: Invalid type: io.kestra.plugin.aws.s3.Upload\nCould not resolve type id 'x'"
    assert c11.invalid_types(v1_reject(text)) == ["io.kestra.plugin.aws.s3.Upload"]


def test_installed_types_collects_cls_and_aliases_from_every_list():
    plugin = {"group": "g", "tasks": [{"cls": "a.B", "aliases": ["a.Old"]}], "triggers": [{"cls": "a.T"}],
              "guides": ["x"], "name": "n"}
    assert c11.installed_types([plugin]) == ["a.B", "a.Old", "a.T"]


def test_v2_incompatible_marker_in_check_output():
    assert c11.has_v2_incompatible("\x1b[33m⚠ f.yaml\x1b[0m\n\x1b[31m  ✗ id uses X (removed)\x1b[0m\n")
    assert not c11.has_v2_incompatible("\x1b[33m  ⚠ advisory only\x1b[0m\n")
    assert not c11.has_v2_incompatible("\x1b[31m✗ f.yaml: parse error\x1b[0m\n")
    assert not c11.has_v2_incompatible("")


def test_count_a_all_classes_and_warned_split():
    records = [
        rec(path="a"),
        rec(path="b", v2=v2_reject("x: bad"), warned=True),
        rec(path="c", v2=v2_reject("x: bad")),
        rec(path="d", v2=v2_reject("Invalid type: io.kestra.plugin.aws.s3.Upload")),
        rec(path="e", v1=v1_reject()),
        rec(path="f", v2={"status": 500, "response": "x", "error": None}),
    ]
    got = c11.count_a(records, INSTALLED)
    assert got["n"] == 6
    assert (got["accepted"], got["rejected"], got["excluded_plugin_missing"],
            got["excluded_broken_input"], got["error"]) == (1, 2, 1, 1, 1)
    assert (got["rejected_warned"], got["rejected_silent"]) == (1, 1)
    assert [d["path"] for d in got["details"]] == ["b", "c", "d", "e", "f"]
    assert got["details"][0]["warned"] is True


def test_count_a_counts_install_notice_among_accepted():
    v2 = {"status": 200, "response": [{"index": 0, "errors": [],
                                       "infos": ["Invalid type: a.B. ... will be installed automatically ..."]}],
          "error": None}
    got = c11.count_a([rec(v2=v2)], INSTALLED)
    assert got["accepted"] == 1 and got["accepted_with_install_notice"] == 1


def test_count_a_empty_pool():
    got = c11.count_a([], INSTALLED)
    assert got["n"] == 0 and got["rejected"] == got["accepted"] == got["error"] == 0
    assert got["details"] == []


def test_join_requires_every_pool_row(tmp_path):
    pool = [{"path": "a", "rewritten": True, "check_log": ""}, {"path": "b", "rewritten": True, "check_log": ""},
            {"path": "c", "rewritten": False, "check_log": ""}]
    v1 = {"installed_types": [], "flows": {"a": OK_V1}}
    v2 = {"installed_types": [], "flows": {"a": OK_V2}}
    with pytest.raises(SystemExit, match="b"):
        c11.join(pool, v1, v2)
    v1["flows"]["b"], v2["flows"]["b"] = OK_V1, OK_V2
    assert [r["path"] for r in c11.join(pool, v1, v2)] == ["a", "b"]


def test_count_cli_writes_json(tmp_path, capsys):
    pool = [{"path": "a", "rewritten": True, "check_log": "", "matches_committed_output": True}]
    files = {"pool.json": pool,
             "c11a-v1.json": {"installed_types": [], "flows": {"a": OK_V1}},
             "c11a-v2.json": {"installed_types": INSTALLED, "flows": {"a": OK_V2}}}
    for name, data in files.items():
        (tmp_path / name).write_text(json.dumps(data))
    c11.main(["count", str(tmp_path / "c11a-v1.json"), str(tmp_path / "c11a-v2.json"),
              str(tmp_path / "pool.json"), "--out", str(tmp_path / "c11a-count.json")])
    out = json.loads((tmp_path / "c11a-count.json").read_text())
    assert out["counts"]["n"] == 1 and out["counts"]["accepted"] == 1
    assert "| accepted | 1 |" in capsys.readouterr().out


def test_pool_command_builds_rows(tmp_path):
    corpus, work, dest = tmp_path / "corpus", tmp_path / "work", tmp_path / "dest"
    for rel, body in (("input-flows/a/x.yaml", "old"), ("input-flows/b.yaml", "same")):
        (corpus / rel).parent.mkdir(parents=True, exist_ok=True)
        (corpus / rel).write_text(body)
    (corpus / "output-flows/a").mkdir(parents=True)
    (corpus / "output-flows/a/x.yaml").write_text("new")
    for n, (rel, out) in enumerate((("a/x.yaml", "new"), ("b.yaml", "same"))):
        folder = work / str(n)
        (folder / "out").mkdir(parents=True)
        (folder / "path").write_text(rel + "\n")
        (folder / "stderr.log").write_text("warn\nexit=0\n")
        (folder / "check.log").write_text("")
        (folder / "out" / "o.yaml").write_text(out)
    c11.main(["pool", "--corpus", str(corpus), "--work", str(work), "--dest", str(dest)])
    rows = json.loads((dest / "pool.json").read_text())
    assert [(r["path"], r["rewritten"], r["matches_committed_output"], r["exit"]) for r in rows] == [
        ("a/x.yaml", True, True, 0), ("b.yaml", False, False, 0)]
    assert (dest / "inputs/a/x.yaml").read_text() == "old" and (dest / "outputs/a/x.yaml").read_text() == "new"
    assert not (dest / "inputs/b.yaml").exists()

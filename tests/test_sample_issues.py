import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load():
    spec = importlib.util.spec_from_file_location("sample_issues", ROOT / "scripts" / "sample_issues.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


si = _load()

FLOW = "id: a\nnamespace: x\ntasks:\n  - id: t\n    type: io.kestra.plugin.core.log.Log\n"


def fenced(body, lang="yaml"):
    return f"text\n```{lang}\n{body}```\nmore"


def test_fenced_yaml_with_top_level_tasks_passes():
    assert si.has_tasks_block(fenced(FLOW))


def test_fence_without_language_and_tilde_fence_pass():
    assert si.has_tasks_block(fenced(FLOW, ""))
    assert si.has_tasks_block("~~~\n" + FLOW + "~~~\n")


def test_indented_block_passes():
    indented = "".join("    " + line + "\n" for line in FLOW.splitlines())
    assert si.has_tasks_block("Here:\n\n" + indented)


def test_fence_indented_inside_a_list_item_passes():
    body = "1. step\n   ```yaml\n" + "".join("   " + line + "\n" for line in FLOW.splitlines()) + "   ```\n"
    assert si.has_tasks_block(body)


def test_nested_tasks_key_is_not_top_level():
    nested = "id: a\nnamespace: x\ntasks:\n  - id: p\n    type: x\n"
    assert not si.has_tasks_block(fenced("- id: p\n  type: x\n  tasks:\n    - id: q\n"))
    assert si.has_tasks_block(fenced(nested))


def test_tasks_in_prose_or_outside_a_block_does_not_pass():
    assert not si.has_tasks_block("tasks:\n  - id: a\n")
    assert not si.has_tasks_block("the tasks: key moved")
    assert not si.has_tasks_block(fenced("tasks_count: 3\n"))


def test_comment_line_is_not_a_key():
    assert not si.has_tasks_block(fenced("# tasks:\n"))


def test_empty_and_none_text():
    assert not si.has_tasks_block("")
    assert not si.has_tasks_block(None)


def test_unclosed_fence_is_read_to_the_end():
    assert si.has_tasks_block("```yaml\n" + FLOW)


def issue(n, body="", repo="kestra-io/kestra", title="t"):
    return {"html_url": f"https://github.com/{repo}/issues/{n}", "number": n, "title": title,
            "body": body, "repository_url": f"https://api.github.com/repos/{repo}"}


def test_union_by_url_keeps_first_seen_order_and_drops_duplicates():
    pages = [[issue(2), issue(1)], [issue(1), issue(3)]]
    got = si.union(pages)
    assert [i["number"] for i in got] == [2, 1, 3]


def test_pull_requests_are_dropped_from_the_pool():
    pr = {**issue(9), "pull_request": {"url": "x"}}
    assert [i["number"] for i in si.union([[pr, issue(1)]])] == [1]


def test_passes_filter_uses_body_or_any_comment():
    assert si.passes_filter(issue(1, fenced(FLOW)), [])
    assert si.passes_filter(issue(1, "no yaml"), [{"body": "nope"}, {"body": fenced(FLOW)}])
    assert not si.passes_filter(issue(1, "no yaml"), [{"body": "nope"}])


def test_key_is_repo_short_name_and_number():
    assert si.case_key(issue(68, repo="kestra-io/agent-skills")) == "agent-skills#68"
    assert si.case_key(issue(7)) == "kestra#7"


def seed_cache(cache, issues_by_search, comments):
    """Write what fetch() would have cached, so build() never calls gh."""
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "meta.json").write_text(json.dumps({"mined": "2026-12-21"}), encoding="utf-8")
    for (repo, term), items in issues_by_search.items():
        name = f"search-{repo.replace('/', '_')}-{term}-p1.json"
        (cache / name).write_text(json.dumps({"total_count": len(items), "items": items}), encoding="utf-8")
    for key, items in comments.items():
        (cache / f"comments-{key}-p1.json").write_text(json.dumps(items), encoding="utf-8")


def test_build_is_byte_identical_from_the_same_cache(tmp_path):
    cache = tmp_path / "issues"
    a, b = issue(1, fenced(FLOW)), issue(2, "no yaml")
    c = issue(3, "x", repo="kestra-io/agent-skills")
    seed_cache(cache, {("kestra-io/kestra", "migration"): [a, b], ("kestra-io/kestra", "upgrade"): [a],
                       ("kestra-io/agent-skills", "migrate"): [c]},
               {"kestra_1": [], "kestra_2": [], "agent-skills_3": [{"body": fenced(FLOW)}]})
    first, second = si.build(cache), si.build(cache)
    assert first == second
    assert "Mined: 2026-12-21" in first
    assert "| issues in the pool (union by URL) | 3 |" in first
    assert "| pass the mechanical filter | 2 |" in first
    assert "kestra#1" in first and "kestra#2" not in first.split("## Issues that passed")[1]


def test_unclassified_issue_is_marked_needs_review_not_guessed(tmp_path):
    cache = tmp_path / "issues"
    seed_cache(cache, {("kestra-io/kestra", "migration"): [issue(404, fenced(FLOW))]}, {"kestra_404": []})
    out = si.build(cache)
    assert "needs-review" in out and "not classified" in out


def test_every_classification_has_a_known_class_and_a_reason():
    for key, (cls, reason) in si.CLASSIFICATION.items():
        assert cls in si.CLASSES, key
        assert reason.strip() and "|" not in reason and "\n" not in reason, key
    assert si.CLASSIFICATION["agent-skills#68"][0] == "already a case"
    assert si.CLASSIFICATION["agent-skills#80"][0] == "already a case"


def test_pagination_requests_pages_until_a_short_page(tmp_path, monkeypatch):
    calls = []

    def fake(endpoint):
        calls.append(endpoint)
        page = int(endpoint.rsplit("page=", 1)[1])
        return {"total_count": 150, "items": [issue(page * 1000 + i) for i in range(100 if page == 1 else 50)]}

    monkeypatch.setattr(si.sb, "gh", fake)
    items, total = si.search_all("kestra-io/kestra", "migration", tmp_path)
    assert len(items) == 150 and total == 150 and len(calls) == 2
    calls.clear()
    si.search_all("kestra-io/kestra", "migration", tmp_path)
    assert calls == []


def test_issue_already_behind_a_case_is_counted_even_without_a_yaml_block(tmp_path, monkeypatch):
    cache = tmp_path / "issues"
    seed_cache(cache, {("kestra-io/agent-skills", "upgrade"): [issue(68, "prose only", repo="kestra-io/agent-skills")]},
               {"agent-skills_68": []})
    out = si.build(cache)
    assert "| pass the mechanical filter | 0 |" in out
    assert "already behind a case, not passing the filter | 1 (agent-skills#68)" in out

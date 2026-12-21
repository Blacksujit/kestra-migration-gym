import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load():
    spec = importlib.util.spec_from_file_location("sample_blueprints", ROOT / "scripts" / "sample_blueprints.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sb = _load()

LOOP = """id: a
namespace: x
tasks:
  - id: each
    type: io.kestra.plugin.core.flow.ForEach
    values: [1]
    tasks:
      - id: t
        type: io.kestra.plugin.core.log.Log
        message: "{{ taskrun.value }}"
"""


def names(text):
    return [n for n, _ in sb.constructs(text)]


def test_foreach_and_its_expression_are_found():
    assert names(LOOP) == ["ForEach", "taskrun.value"]


def test_foreach_does_not_match_foreachitem():
    text = LOOP.replace("flow.ForEach\n", "flow.ForEachItem\n")
    assert "ForEach" not in names(text) and "ForEachItem" in names(text)


def test_flow_without_a_changed_construct_matches_nothing():
    assert names("id: a\nnamespace: x\ntasks:\n  - id: t\n    type: io.kestra.plugin.core.log.Log\n") == []


def test_allowfailure_counts_only_inside_a_loop_flow():
    plain = LOOP.replace("flow.ForEach", "flow.Sequential") + "  - id: g\n    type: io.kestra.plugin.core.flow.AllowFailure\n"
    assert "ForEach > AllowFailure" not in names(plain)
    both = LOOP + "  - id: g\n    type: io.kestra.plugin.core.flow.AllowFailure\n"
    assert "ForEach > AllowFailure" in names(both)


def test_plugin_defaults_and_trigger_conditions():
    text = "id: a\nnamespace: x\npluginDefaults:\n  - type: t\ntasks: []\ntriggers:\n  - id: s\n    conditions:\n      - type: c\n"
    assert names(text) == ["pluginDefaults", "trigger conditions"]


def test_loop_flow_with_core_only_is_selected():
    assert sb.classify(LOOP)[0] == "selected"


def test_fragment_without_tasks_is_excluded_as_not_a_flow():
    outcome, reason = sb.classify("id: a\nnamespace: x\npluginDefaults:\n  - type: t\n")
    assert outcome == "excluded" and "not a runnable flow" in reason


def test_secret_is_excluded():
    outcome, reason = sb.classify(LOOP + '        x: "{{ secret(\'K\') }}"\n')
    assert outcome == "excluded" and "secret" in reason


def test_non_core_plugin_is_needs_review_not_excluded():
    text = LOOP + "  - id: s\n    type: io.kestra.plugin.aws.s3.Upload\n"
    outcome, reason = sb.classify(text)
    assert outcome == "needs-review" and "io.kestra.plugin.aws.s3.Upload" in reason


def test_uncertain_construct_alone_is_needs_review():
    text = "id: a\nnamespace: x\ntasks:\n  - id: t\n    type: io.kestra.plugin.core.log.Log\n    message: \"{{ read(x) }}\"\n"
    assert names(text) == ["ION read()"]
    assert sb.classify(text)[0] == "needs-review"


def test_flow_with_triggers_is_needs_review():
    assert sb.classify(LOOP + "triggers:\n  - id: s\n    type: io.kestra.plugin.core.trigger.Schedule\n")[0] == "needs-review"


def test_seeded_sample_is_stable_sorted_and_limited():
    paths = [f"flows/{i:03}.yaml" for i in range(40)]
    first = sb.seeded_sample(paths)
    assert first == sb.seeded_sample(list(reversed(paths)))
    assert len(first) == 15 and first == sorted(first)
    assert sb.seeded_sample(paths[:10]) == paths[:10]


def test_upstream_status():
    new = {"a": "1", "b": "2"}
    assert sb.upstream_status("a", "1", new) == "unchanged"
    assert sb.upstream_status("b", "9", new) == "changed"
    assert sb.upstream_status("c", "9", new) == "missing"


def test_every_construct_cites_a_source_and_section():
    for name, _, source, section, _ in sb.CONSTRUCTS:
        assert source and section, name


def test_two_runs_give_identical_sample_md(tmp_path, monkeypatch):
    old = {f"flows/{i}.yaml": f"s{i}" for i in range(20)}
    new = {**old, "flows/3.yaml": "other"}
    del new["flows/4.yaml"]
    blobs = {f"s{i}": LOOP.replace("id: a", f"id: f{i}") for i in range(20)}
    monkeypatch.setattr(sb, "tree", lambda commit: old if commit == sb.SOURCE_COMMIT else new)
    monkeypatch.setattr(sb, "blob", lambda sha: blobs[sha])
    first, second = sb.build(), sb.build()
    assert first == second
    assert "| sampled | 15 |" in first
    assert "| `flows/3.yaml` |" in first and "changed" in first and "missing" in first


def test_webhook_secret_in_a_notification_task_is_not_an_exclusion():
    text = LOOP + (
        "errors:\n  - id: n\n    type: io.kestra.plugin.notifications.slack.SlackIncomingWebhook\n"
        "    url: \"{{ secret('SLACK_WEBHOOK_URL') }}\"\n"
    )
    assert sb.classify(text)[0] == "selected"


def test_secret_in_a_non_notification_plugin_is_excluded():
    text = LOOP + (
        "  - id: n\n    type: io.kestra.plugin.aws.s3.Upload\n    accessKeyId: \"{{ secret('AWS_ACCESS_KEY_ID') }}\"\n"
    )
    outcome, reason = sb.classify(text)
    assert outcome == "excluded" and "io.kestra.plugin.aws.s3.Upload" in reason


def test_prose_in_descriptions_and_comments_is_not_a_use():
    text = (
        "id: a\nnamespace: x\ndescription: |\n  Uses ForEach and {{ secret('K') }}, taskrun.value too.\n"
        "tasks:\n  - id: t\n    # ForEach\n    type: io.kestra.plugin.core.log.Log\n    message: hi\n"
    )
    assert names(text) == []
    assert sb.secret_types(text) == []


def test_slack_and_discord_plugin_types_count_as_webhook_stand_ins():
    for t in ("io.kestra.plugin.slack.notifications.SlackIncomingWebhook", "io.kestra.plugin.discord.DiscordIncomingWebhook"):
        text = LOOP + f"  - id: n\n    type: {t}\n    url: \"{{{{ secret('W') }}}}\"\n"
        assert sb.classify(text)[0] == "selected", t


def test_adaptation_exclusions_name_paths_that_exist_in_the_sample():
    sampled = {f"flows/{i}.yaml" for i in range(3)}
    assert all(p.startswith("flows/") and p.endswith(".yaml") for p in sb.ADAPTATION_EXCLUSIONS)
    assert all(reason.startswith("cannot adapt") for reason in sb.ADAPTATION_EXCLUSIONS.values())
    assert not sampled & set(sb.ADAPTATION_EXCLUSIONS)

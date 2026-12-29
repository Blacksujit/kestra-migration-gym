import pathlib

import yaml

WORKFLOWS = pathlib.Path(__file__).parents[1] / ".github/workflows"
ON_TAGS = {"check.yml", "probe.yml"}  # they test the command itself, so a release should run them


def test_a_tag_does_not_start_the_experiments():
    """GitHub ignores path filters when a tag is pushed: v0.1.0 started every experiment again. A push with a branch
    filter and no tag filter does not run for tags."""
    started = set()
    for path in WORKFLOWS.glob("*.yml"):
        # YAML 1.1 reads the key `on` as true.
        events = yaml.safe_load(path.read_text(encoding="utf-8"))[True]
        push = events.get("push") or {}
        if "push" in events and ("branches" not in push or "tags" in push):
            started.add(path.name)
    assert started == ON_TAGS


def test_the_experiments_still_run_on_every_branch():
    for path in WORKFLOWS.glob("*.yml"):
        if path.name in ON_TAGS:
            continue
        push = yaml.safe_load(path.read_text(encoding="utf-8"))[True]["push"]
        assert push["branches"] == ["**"], path.name
        assert f".github/workflows/{path.name}" in push["paths"], path.name

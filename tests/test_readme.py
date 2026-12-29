"""The tables and the shown output in the README and docs come from committed records."""
import json
import pathlib
import re

import pytest

from kmgym import check
from kmgym.compare import compare_runs

ROOT = pathlib.Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"


def records(folder):
    return [json.loads((RESULTS / folder / f"{v}.json").read_text(encoding="utf-8")) for v in ("v1", "v2")]


def read(page):
    return (ROOT / page).read_text(encoding="utf-8")


def test_the_table_of_variants_matches_the_committed_results():
    rows, broken = compare_runs(*records("2026-12-21_run50784414100"))
    assert not broken
    assert "\n".join(rows) in read("docs/results.md")


@pytest.mark.parametrize("page, run", [
    ("README.md", "2026-12-29_run52541148743/record/alert_v2_unbracketed"),
    ("docs/guide.md", "2026-12-28_run52278303470/dbt_test_after_run/v2_observed_kestra_migrate")])
def test_the_shown_output_is_the_recorded_one(page, run):
    same, lines = check.verdict(*records(run))
    assert not same
    assert "```\n" + "\n".join(line.rstrip() for line in lines) + "\n\nverdict: different\n```" in read(page)


@pytest.mark.parametrize("page", ["README.md", "docs/guide.md", "docs/results.md"])
def test_links_to_files_in_the_repo_work(page):
    text = read(page)
    links = re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r'(?:src|srcset)="([^"]+)"', text)
    files = [link.split("#")[0] for link in links if not link.startswith(("http", "#"))]
    assert files and not [file for file in files if not ((ROOT / page).parent / file).exists()]

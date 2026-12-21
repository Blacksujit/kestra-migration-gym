import json
import pathlib

from kmgym.compare import compare_runs

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUN = ROOT / "results" / "2026-12-21_run50784414100"


def test_readme_table_matches_committed_results():
    old, new = (json.loads((RUN / f"{v}.json").read_text(encoding="utf-8")) for v in ("v1", "v2"))
    rows, broken = compare_runs(old, new)
    assert not broken
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "\n".join(rows) in readme

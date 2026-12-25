import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load():
    spec = importlib.util.spec_from_file_location("mutation", ROOT / "scripts" / "mutation.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_every_mutant_still_matches_compare_py_exactly_once():
    # A stale mutant would otherwise be a silent no-op; the script also checks this when it runs.
    text = (ROOT / "src" / "kmgym" / "compare.py").read_text(encoding="utf-8")
    mutants = _load().MUTANTS
    assert len(mutants) == 13
    for mid, _, old, new in mutants:
        assert text.count(old) == 1, mid
        assert old != new, mid


def test_the_committed_mutation_file_has_no_survivor():
    files = sorted((ROOT / "results" / "mutation").glob("*.md"))
    assert files
    rows = [ln for ln in files[-1].read_text(encoding="utf-8").splitlines() if ln.startswith("| M")]
    assert len(rows) == 13
    assert all(ln.split("|")[3].strip() == "yes" for ln in rows)

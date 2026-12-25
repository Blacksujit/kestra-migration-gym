"""The counts in papers/search/README.md come from the committed records."""
import json
from pathlib import Path

SEARCH = Path(__file__).resolve().parent.parent / "papers" / "search"
DATA = json.loads((SEARCH / "records.json").read_text(encoding="utf-8"))
SCREEN = json.loads((SEARCH / "screening.json").read_text(encoding="utf-8"))
README = (SEARCH / "README.md").read_text(encoding="utf-8")
KNOWN = {"2605.29054", "2505.09569", "2602.22518", "2604.18027", "2604.19667"}


def test_counts_match_the_readme():
    kept, read = SCREEN["title_screen_kept"], SCREEN["full_text_read"]
    assert DATA["rows"] == sum(c["read"] for c in DATA["counts"].values()) == 961
    assert len(DATA["records"]) == 813
    assert len(set(kept)) == len(kept) == 99
    assert set(read) <= set(kept) and len(read) == 2
    for n in (961, 813, 99, 2):
        assert f"| {n} |" in README


def test_record_numbers_point_at_their_records():
    assert [r["n"] for r in DATA["records"]] == list(range(1, 814))


def test_known_item_recall_is_two_of_five():
    assert {r["arxiv"] for r in DATA["records"]} & KNOWN == {"2605.29054", "2602.22518"}

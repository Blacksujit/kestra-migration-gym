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
    assert set(read) <= set(kept) and len(read) == 5
    for n in (961, 813, 99, 5):
        assert f"| {n} |" in README


def test_record_numbers_point_at_their_records():
    assert [r["n"] for r in DATA["records"]] == list(range(1, 814))


def test_known_item_recall_is_two_of_five():
    assert {r["arxiv"] for r in DATA["records"]} & KNOWN == {"2605.29054", "2602.22518"}


def due_for_full_text():
    """Rule 4 of the protocol: A is yes and at least two of B, C, D are yes or unclear."""
    marks = {int(n): m["A-E"] for n, m in SCREEN["abstract_screen"].items()}
    return {n for n, m in marks.items() if m[0] == "y" and sum(c != "n" for c in m[1:4]) >= 2}


def test_every_kept_title_has_an_abstract_mark():
    assert [int(n) for n in SCREEN["abstract_screen"]] == SCREEN["title_screen_kept"]
    for mark in SCREEN["abstract_screen"].values():
        assert len(mark["A-E"]) == 5 and set(mark["A-E"]) <= set("ynu") and mark["why"]


def test_full_text_count_follows_the_rule():
    due = due_for_full_text()
    assert len(due) == 47 and "| 47 |" in README
    assert set(SCREEN["full_text_read"]) <= due


def test_every_due_text_is_accounted_for_once():
    searched, missing = SCREEN["full_text_searched"], SCREEN["full_text_not_obtained"]
    noted_in_papers = [483, 488]
    groups = [*SCREEN["full_text_read"], *map(int, searched), *map(int, missing), *noted_in_papers]
    assert len(groups) == len(set(groups)) and set(groups) == due_for_full_text()
    assert len(searched) == 25 and "not read in full | 25 |" in README
    assert len(missing) == 15 and "not obtained | 15 |" in README
    verdicts = SCREEN["full_text_verdicts"]
    assert {146, 174} | set(map(int, verdicts)) == set(SCREEN["full_text_read"])
    for v in [*searched.values(), *verdicts.values()]:
        assert len(v["A-E"]) == 5 and set(v["A-E"]) <= set("ypnu") and v["why"]
        assert v["A-E"] != "yyyyy"

"""The paper may cite only ledger rows that hold, and its tables must follow from the ledger and the recorded runs."""
import json
import re
from pathlib import Path

from kmgym.ablation import ablate, render

ROOT = Path(__file__).resolve().parent.parent
PAPER = (ROOT / "paper" / "paper.md").read_text(encoding="utf-8")
RUN = ROOT / "results" / "2026-12-21_run50784414100"
CLAIM = r"C\d+(?:\([ab]\))?(?:-K\d)?"


def _ledger():
    rows = {}
    for line in (ROOT / "paper" / "CLAIMS.md").read_text(encoding="utf-8").splitlines():
        match = re.match(rf"\| ({CLAIM}) \|", line)
        if match:
            rows[match.group(1)] = line
    return rows


def _cited():
    groups = re.findall(rf"\[({CLAIM}(?:, {CLAIM})*)\]", PAPER)
    return {claim for group in groups for claim in group.split(", ")}


def test_every_cited_claim_is_proven_or_supported():
    ledger = _ledger()
    assert _cited()
    for claim in _cited():
        assert claim in ledger, claim
        assert ledger[claim].rstrip(" |").endswith(("proven", "supported")), claim


def test_every_ledger_claim_is_used():
    assert set(_ledger()) == _cited()


def test_ablation_table_matches_the_recorded_runs():
    old, new = (json.loads((RUN / f"{v}.json").read_text(encoding="utf-8")) for v in ("v1", "v2"))
    lines = render(ablate(old, new))
    assert "\n".join(lines[: lines.index("")]) in PAPER


def test_corpus_counts_match_the_ledger():
    ledger = _ledger()
    rows = re.findall(r"^\| [^|]+ \| (\d+) \| (\d+) \| \[(C11\(b\)-K\d)\] \|$", PAPER, re.M)
    assert len(rows) == 4
    for tested, same, claim in rows:
        if claim == "C11(b)-K4":
            assert (tested, same) == ("1", "1") and "n = 1 flow" in ledger[claim]
        elif claim == "C11(b)-K2":  # the ledger counts the flows that never fire
            assert f"{int(tested) - int(same)} of {tested} flows" in ledger[claim]
        else:
            assert f"{same} of {tested}" in ledger[claim]


def test_every_cited_run_is_in_the_ledger():
    ledger = "\n".join(_ledger().values())
    runs = set(re.findall(r"\b5\d{10}\b", PAPER))
    assert runs
    assert all(run in ledger for run in runs)


def test_mutation_count_matches_the_latest_table():
    table = sorted((ROOT / "results" / "mutation").glob("*.md"))[-1].read_text(encoding="utf-8")
    n = len(re.findall(r"^\| M\d+ \|", table, re.M))
    assert f"{n} of {n} mutants killed" in table
    assert f"| {n} weakened graders |" in PAPER


def test_figures_exist_and_are_images():
    assert "```mermaid" not in PAPER  # shown as raw code wherever GitHub's diagram frame is blocked
    figures = re.findall(r"^!\[.+\]\((figures/.+\.png)\)$", PAPER, re.M)
    assert len(figures) == 2
    for name in figures:
        assert (ROOT / "paper" / name).read_bytes().startswith(b"\x89PNG")


def test_figure_2_matches_the_text():
    svg = (ROOT / "paper" / "figures" / "figure2.svg").read_text(encoding="utf-8")
    alt = re.search(r"^!\[(.+)\]\(figures/figure2\.png\)$", PAPER, re.M).group(1)
    rows = re.findall(r"^\| [^|]+ \| (\d+) \| (\d+) \| \[C11\(b\)-K\d\] \|$", PAPER, re.M)
    assert re.findall(r">(\d+) of (\d+) same<", svg) == [(same, tested) for tested, same in rows]
    assert re.findall(r"(\d+) of (\d+)", alt) == [(same, tested) for tested, same in rows]
    total, rewritten = re.search(r"Of (\d+) files, the tool rewrites (\d+)", PAPER).groups()
    accepted, rejected, left_out = re.search(r"accepts (\d+) and rejects (\d+), and (\d+) were left out", PAPER).groups()
    assert re.findall(r">(\d+)(?: test flows| rewritten)?<", svg) == [total, rewritten, accepted, rejected, left_out]
    assert f"Of {total} test flows the tool rewrites {rewritten}" in alt
    assert f"{accepted} accepted, {rejected} rejected, {left_out} left out" in alt

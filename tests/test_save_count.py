"""C16: which original corpus flows each version saves, counted again from the records of CI run 52311311980.
The warnings come from kestra-migrate 2.6.14 --check in run 50894621701."""
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / "results" / "2026-12-28_run52311311980"
POOL = ROOT / "results" / "2026-12-21_run50894621701" / "c11a" / "pool.json"
RED_MARK = re.compile(r"^\x1b\[31m {2}✗ (.*)$", re.M)
# cause -> how 2.1.1 words it in its reply, how the tool words it in its warning
CAUSES = {
    "pluginDefaults": (r'Unrecognized field "pluginDefaults"', "flow-level `pluginDefaults` is removed"),
    "ForEach": (r"Invalid type: io\.kestra\.plugin\.core\.flow\.ForEach\b", "io.kestra.plugin.core.flow.ForEach (removed"),
    "conditions": (r'Unrecognized field "conditions"', "HasRetryAttempt condition, which has no 2.0 equivalent"),
}


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


OLD, NEW = (_load(RUN / f"save-{v}.json") for v in ("v1", "v2"))
TOOL = {row["path"]: row for row in _load(POOL)}


def _saved(row):
    return row["save"][0] == 200


def _group(rewritten):
    """The flows of one group that 1.3.52 saves, and those of them that 2.1.1 refuses."""
    base = [p for p, row in TOOL.items() if row["rewritten"] is rewritten and _saved(OLD[p])]
    return base, [p for p in base if not _saved(NEW[p])]


def _causes(path):
    reply = json.dumps(NEW[path]["save"][1]).replace('\\"', '"')
    return [cause for cause, (error, _) in CAUSES.items() if re.search(error, reply)]


def test_the_records_are_complete():
    assert set(OLD) == set(NEW) == set(TOOL) and len(TOOL) == 413
    assert not any("error" in row for row in [*OLD.values(), *NEW.values()])
    assert {row["save"][0] for row in [*OLD.values(), *NEW.values()]} <= {200, 422}


def test_the_counts():
    assert Counter(row["rewritten"] for row in TOOL.values()) == {True: 126, False: 287}
    assert [len(flows) for flows in _group(rewritten=True)] == [122, 108]
    assert [len(flows) for flows in _group(rewritten=False)] == [274, 51]


def test_the_tool_marks_every_flow_it_leaves_alone_and_2x_refuses():
    _, refused = _group(rewritten=False)
    found = Counter()
    for path in refused:
        [cause] = _causes(path)
        found[cause] += 1
        assert any(CAUSES[cause][1] in mark for mark in RED_MARK.findall(TOOL[path]["check_log"])), path
    assert found == {"pluginDefaults": 27, "ForEach": 22, "conditions": 2}


def test_validate_and_save_agree():
    def valid(row):
        status, documents = row["validate"]
        return status == 200 and not any(d.get("constraints") or d.get("errors") for d in documents)

    for records in (OLD, NEW):
        assert [p for p, row in records.items() if valid(row) != _saved(row)] == []


def test_the_ledger_and_the_paper_state_these_counts():
    ledger = (ROOT / "paper" / "CLAIMS.md").read_text(encoding="utf-8")
    [row] = [line for line in ledger.splitlines() if line.startswith("| C16 |")]
    paper = (ROOT / "paper" / "paper.md").read_text(encoding="utf-8")
    (base, refused), (alone, marked) = (map(len, _group(rewritten)) for rewritten in (True, False))
    assert f"{base} save unchanged on 1.3.52; 2.1.1 refuses {refused} of these and saves {base - refused}" in row
    assert f"{alone} save on 1.3.52, and 2.1.1 refuses {marked} of these" in row
    assert f"For {refused} of the {base} flows" in paper

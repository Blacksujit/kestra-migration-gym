"""Compare every 2.x variant with the original 1.3 flow. Exits 1 if a case breaks its expectation."""
import json
import sys

# End states that no 2.1.1 migration can keep. Pinned exactly, so a Kestra upgrade that changes one fails here.
# allow_failure: https://github.com/kestra-io/kestra/issues/22705 (Loop loses the WARNING of an iteration)
KNOWN_STATE_CHANGES = {"allow_failure": "SUCCESS"}


def compare_runs(old, new):
    """Return (report_lines, broken) for the given run data.

    `old` and `new` are dictionaries mapping case/variant names to lists of
    run records. A run record has at least ``outcome``, ``save_status`` and
    ``effects`` keys.
    """
    rows = []
    broken = False
    rows.append("| case | variant | 2.x saves it | state 1.3 / 2.x | same effects | same order |")
    rows.append("|---|---|---|---|---|---|")
    for name, runs in new.items():
        case, variant = name.split("/")
        reference = old[f"{case}/v1"]
        if len({json.dumps([r["outcome"], r.get("effects")]) for r in reference}) != 1:
            rows.append(f"| {case} | {variant} | reference is not deterministic | | | |")
            broken = True
            continue
        want = reference[0]
        if not want.get("effects"):
            rows.append(f"| {case} | {variant} | reference had no effects: {want['outcome']} | | | |")
            broken = True
            continue
        saved = all(r["save_status"] < 300 for r in runs)
        same_set = all(sorted(r.get("effects", [])) == sorted(want["effects"]) for r in runs)
        same_order = all(r.get("effects") == want["effects"] for r in runs)
        states = "/".join(sorted({r["outcome"] for r in runs}))
        rows.append(
            f"| {case} | {variant} | {saved} | {want['outcome']} / {states} | {same_set} | {same_order} |"
        )
        good = variant.startswith("v2_good")
        if good and not (saved and same_order and states == KNOWN_STATE_CHANGES.get(case, want["outcome"])):
            broken = True
        if not good and same_order and states == want["outcome"]:
            broken = True  # the harness failed to notice a wrong migration
    return rows, broken


def main():
    old, new = (json.load(open(path)) for path in sys.argv[1:3])
    rows, broken = compare_runs(old, new)
    for row in rows:
        print(row)
    sys.exit(broken)


if __name__ == "__main__":
    main()

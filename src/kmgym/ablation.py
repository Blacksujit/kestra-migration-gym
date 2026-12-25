"""Score recorded runs with five graders, each adding one check, to see which checks matter.

G4 is the real grader (kmgym.compare). The others are weaker on purpose. Pure functions of the run
dicts; only main() does I/O. Input validation is compare's, so bad data raises GradingError here too.
"""
import sys
from collections import Counter

from kmgym.compare import KNOWN_STATE_CHANGES, GradingError, _load, _timed_out, _validate


def _usable_reference(reference):
    """The reference record every grader above G0 compares against, or None if it cannot be trusted.

    Same rule as compare_runs: every run must have ended, repeats must agree and the flow must have done something.
    """
    if any(_timed_out(r) for r in reference):
        return None
    if len({(r["outcome"], tuple(r.get("effects") or ())) for r in reference}) != 1:
        return None
    return reference[0] if reference[0].get("effects") else None


def g0_saves(case, want, runs):
    """Accept when every run saved."""
    return all(r["save_status"] < 300 for r in runs)


def g1_same_state(case, want, runs):
    """G0 and every end state equals the 1.3 end state."""
    return g0_saves(case, want, runs) and all(r["outcome"] == want["outcome"] for r in runs)


def g2_pinned_state(case, want, runs):
    """G0 and every end state equals the pinned state if one exists, else the 1.3 end state."""
    expected = KNOWN_STATE_CHANGES.get(case, want["outcome"])
    return g0_saves(case, want, runs) and all(r["outcome"] == expected for r in runs)


def g3_same_effect_set(case, want, runs):
    """G2 and every run made the same effects as 1.3, in any order (a multiset)."""
    return g2_pinned_state(case, want, runs) and all(Counter(r.get("effects", [])) == Counter(want["effects"]) for r in runs)


def g4_same_effect_order(case, want, runs):
    """G2 and every run made the same effects as 1.3, in the same order. This is kmgym.compare."""
    return g2_pinned_state(case, want, runs) and all(r.get("effects") == want["effects"] for r in runs)


GRADERS = {
    "G0": g0_saves,
    "G1": g1_same_state,
    "G2": g2_pinned_state,
    "G3": g3_same_effect_set,
    "G4": g4_same_effect_order,
}


def ablate(old, new):
    """Return {"verdicts": {variant: {grader: accepted}}, "counts": {grader: {...}}}.

    A bad variant is caught when the grader rejects it; a good variant is wrongly rejected when it does.
    Raises GradingError on malformed input.
    """
    _validate(old, new)
    verdicts = {}
    for name, runs in new.items():
        case, variant = name.split("/")
        want = _usable_reference(old[f"{case}/v1"])
        verdicts[name] = {
            gid: (g(case, want, runs) if want is not None or gid == "G0" else False) for gid, g in GRADERS.items()
        }
    counts = {}
    for gid in GRADERS:
        bad = [n for n in new if n.split("/")[1].startswith("v2_bad")]
        good = [n for n in new if n.split("/")[1].startswith("v2_good")]
        counts[gid] = {
            "bad_caught": sum(not verdicts[n][gid] for n in bad),
            "bad_total": len(bad),
            "good_rejected": sum(not verdicts[n][gid] for n in good),
            "good_total": len(good),
        }
    return {"verdicts": verdicts, "counts": counts}


def render(result):
    """Two markdown tables: counts per grader, then accept/reject per variant."""
    lines = ["| grader | bad caught | good wrongly rejected |", "|---|---|---|"]
    for gid, c in result["counts"].items():
        lines.append(f"| {gid} | {c['bad_caught']}/{c['bad_total']} | {c['good_rejected']}/{c['good_total']} |")
    lines += ["", "| case | variant | " + " | ".join(GRADERS) + " |", "|---|---|" + "---|" * len(GRADERS)]
    for name, v in result["verdicts"].items():
        case, variant = name.split("/")
        lines.append(f"| {case} | {variant} | " + " | ".join("accept" if v[g] else "reject" for g in GRADERS) + " |")
    return lines


def main():
    """Exit codes: 0 printed, 2 invalid data or usage."""
    try:
        if len(sys.argv) != 3:
            raise GradingError("usage: python -m kmgym.ablation OLD.json NEW.json")
        old, new = (_load(path) for path in sys.argv[1:3])
        lines = render(ablate(old, new))
    except GradingError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(2)
    print("\n".join(lines))


if __name__ == "__main__":
    main()

"""Compare every 2.x variant with the original 1.3 flow. Exits 1 if a case breaks its expectation."""
import json
import re
import sys

# End states that no 2.1.1 migration can keep. Pinned exactly, so a Kestra upgrade that changes one fails here.
# allow_failure: https://github.com/kestra-io/kestra/issues/22705 (Loop loses the WARNING of an iteration)
KNOWN_STATE_CHANGES = {"allow_failure": "SUCCESS"}

# probe.py returns these without an "effects" key because the flow never ran.
NEVER_RAN = {"REJECTED", "NOT_STARTED"}
_VARIANT = re.compile(r"^v2_(good|bad)(_[A-Za-z0-9]+)*$")
# Output whose verdict is a result, not an expectation: reported, never graded.
_OBSERVED = re.compile(r"^v2_observed(_[A-Za-z0-9]+)*$")


class GradingError(ValueError):
    """The run data cannot be graded (bad name or malformed record). Never graded as a pass or a fail."""


def _split(name, kind):
    parts = name.split("/") if isinstance(name, str) else []
    if len(parts) != 2 or not all(parts):
        raise GradingError(f"{kind} key {name!r} must be '<case>/<variant>' with exactly one slash")
    return parts


def _check_records(name, runs):
    if not isinstance(runs, list):
        raise GradingError(f"{name}: runs must be a list, got {type(runs).__name__}")
    for i, r in enumerate(runs):
        where = f"{name} run {i}"
        if not isinstance(r, dict):
            raise GradingError(f"{where}: record must be an object, got {type(r).__name__}")
        if not isinstance(r.get("outcome"), str) or not r["outcome"]:
            raise GradingError(f"{where}: 'outcome' must be a non-empty string, got {r.get('outcome')!r}")
        if r["outcome"] == "ERROR" or "error" in r:
            raise GradingError(f"{where}: harness error, not a result: {r.get('error', r['outcome'])}")
        status = r.get("save_status")
        if not isinstance(status, int) or isinstance(status, bool):
            raise GradingError(f"{where}: 'save_status' must be an int, got {status!r}")
        effects = r.get("effects")
        if "effects" not in r and r["outcome"] in NEVER_RAN:
            continue
        if not isinstance(effects, list) or not all(isinstance(e, str) for e in effects):
            raise GradingError(f"{where}: 'effects' must be a list of strings, got {effects!r}")


def _check_negative(name, runs, expected):
    """`negative` is the sub-run whose upstream must not fire: present on every record of a case, or on none."""
    for i, r in enumerate(runs):
        where = f"{name} run {i}"
        if ("negative" in r) != expected:
            raise GradingError(f"{where}: 'negative' must be on every record of the case or on none")
        if not expected:
            continue
        negative = r["negative"]
        if not isinstance(negative, dict):
            raise GradingError(f"{where}: 'negative' must be an object, got {type(negative).__name__}")
        if not isinstance(negative.get("outcome"), str) or not negative["outcome"]:
            raise GradingError(f"{where}: negative 'outcome' must be a non-empty string, got {negative.get('outcome')!r}")
        if negative["outcome"] == "ERROR":
            raise GradingError(f"{where}: negative: harness error, not a result")
        if "effects" not in negative and negative["outcome"] in NEVER_RAN:
            continue
        effects = negative.get("effects")
        if not isinstance(effects, list) or not all(isinstance(e, str) for e in effects):
            raise GradingError(f"{where}: negative 'effects' must be a list of strings, got {effects!r}")


def _fired(negative):
    return bool(negative.get("effects")) or negative["outcome"] not in NEVER_RAN | {"NOT_TRIGGERED"}


def _timed_out(record):
    """The probe stopped waiting, so the record is incomplete. K2 joins several end states with '+'."""
    outcomes = [record["outcome"], record.get("negative", {}).get("outcome", "")]
    return any("TIMEOUT" in outcome.split("+") for outcome in outcomes)


def _validate(old, new):
    if not isinstance(old, dict) or not isinstance(new, dict):
        raise GradingError("old and new must each be a JSON object of case/variant -> runs")
    for name, runs in old.items():
        _, variant = _split(name, "reference")
        if variant != "v1":
            raise GradingError(f"reference key {name!r}: variant must be 'v1', got {variant!r}")
        _check_records(name, runs)
    for name, runs in new.items():
        case, variant = _split(name, "variant")
        if not (_VARIANT.match(variant) or _OBSERVED.match(variant)):
            raise GradingError(f"{name}: variant {variant!r} must match {_VARIANT.pattern} or {_OBSERVED.pattern}")
        if f"{case}/v1" not in old:
            raise GradingError(f"{name}: no reference '{case}/v1' in old")
        _check_records(name, runs)
    with_negative = {name.split("/")[0]: any("negative" in r for r in runs) for name, runs in old.items()}
    for name, runs in [*old.items(), *new.items()]:
        _check_negative(name, runs, with_negative[name.split("/")[0]])


def compare_runs(old, new):
    """Return (report_lines, broken) for the given run data.

    `old` and `new` are dictionaries mapping case/variant names to lists of
    run records. A run record has at least ``outcome``, ``save_status`` and
    ``effects`` keys. Raises GradingError on malformed input.
    """
    _validate(old, new)
    rows = []
    broken = False
    verdicts = []
    rows.append("| case | variant | 2.x saves it | state 1.3 / 2.x | same effects | same order |")
    rows.append("|---|---|---|---|---|---|")
    for name, runs in new.items():
        case, variant = name.split("/")
        observed = bool(_OBSERVED.match(variant))
        reference = old[f"{case}/v1"]
        if any(_timed_out(r) for r in [*reference, *runs]):
            rows.append(f"| {case} | {variant} | time limit reached, no result | | | |")
            broken = broken or not observed
            continue
        if len({json.dumps([r["outcome"], r.get("effects")]) for r in reference}) != 1:
            rows.append(f"| {case} | {variant} | reference is not deterministic | | | |")
            broken = broken or not observed
            continue
        want = reference[0]
        if not want.get("effects"):
            rows.append(f"| {case} | {variant} | reference had no effects: {want['outcome']} | | | |")
            broken = broken or not observed
            continue
        if any(r["negative"]["outcome"] != "NOT_TRIGGERED" or r["negative"].get("effects") for r in reference if "negative" in r):
            rows.append(f"| {case} | {variant} | negative upstream fired on the reference | | | |")
            broken = True
            continue
        saved = all(r["save_status"] < 300 for r in runs)
        same_set = all(sorted(r.get("effects", [])) == sorted(want["effects"]) for r in runs)
        same_order = all(r.get("effects") == want["effects"] for r in runs)
        states = "/".join(sorted({r["outcome"] for r in runs}))
        rows.append(
            f"| {case} | {variant} | {saved} | {want['outcome']} / {states} | {same_set} | {same_order} |"
        )
        fired = any(_fired(r["negative"]) for r in runs if "negative" in r)
        if fired:
            verdicts.append(f"negative fired: {case}/{variant}")
        if observed:
            same = saved and same_order and states == want["outcome"] and not fired
            verdicts.append(f"observed: {case}/{variant}: {'same' if same else 'different'}")
            continue
        good = variant.startswith("v2_good")
        if good and not (saved and same_order and states == KNOWN_STATE_CHANGES.get(case, want["outcome"])):
            broken = True
        if good and fired:
            broken = True
        if not fired:  # a bad variant that differs only in the negative was noticed
            if not good and same_order and states == want["outcome"]:
                broken = True  # the harness failed to notice a wrong migration
    return rows + verdicts, broken


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        raise GradingError(f"cannot read {path}: {e}") from e


def main():
    """Exit codes: 0 all cases fine, 1 a case is broken, 2 invalid data."""
    try:
        if len(sys.argv) != 3:
            raise GradingError("usage: python -m kmgym.compare OLD.json NEW.json")
        old, new = (_load(path) for path in sys.argv[1:3])
        rows, broken = compare_runs(old, new)
    except GradingError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(2)
    for row in rows:
        print(row)
    sys.exit(1 if broken else 0)


if __name__ == "__main__":
    main()

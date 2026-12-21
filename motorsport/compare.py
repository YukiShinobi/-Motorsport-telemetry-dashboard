"""Compare local review folders from different drivers in the same historical session."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median

from .verify import verify


def load(folder):
    folder = Path(folder)
    verify(folder)
    batch = json.loads((folder / "batch.json").read_text(encoding="utf8"))
    rows = json.loads((folder / "review.json").read_text(encoding="utf8"))["laps"]
    if any("pace_exclusions" not in row or "times_ms" not in row["sectors"] for row in rows):
        raise ValueError("reconvert with stints and weather for sector comparison")
    return batch["sessionId"], {r["lap"]: r for r in rows}


def group(row):
    return row["tyre"]["compound"], row["weather"]["rainfall"]


def ideal_laps(rows):
    """Keep the contributing lap for each sector. Never combine rain and dry records."""
    groups = defaultdict(list)
    for row in rows.values():
        if not row["pace_exclusions"]:
            groups[group(row)].append(row)
    results = []
    for (compound, rain), laps in sorted(groups.items()):
        splits = [min((r["sectors"]["times_ms"][i], r["lap"]) for r in laps) for i in range(3)]
        best, lap = min((r["time_ms"], r["lap"]) for r in laps)
        results.append(dict(compound=compound, rainfall=rain, best_ms=best, best_lap=lap,
                            composite_ms=sum(t for t, _ in splits),
                            sectors=[dict(time_ms=t, lap=n) for t, n in splits]))
    return results


def compare(baseline, candidate):
    a, left = load(baseline)
    b, right = load(candidate)
    if a == b or a.rsplit("-", 1)[0] != b.rsplit("-", 1)[0]:
        raise ValueError("choose distinct drivers from the same session")
    pairs, excluded = [], []
    for lap in sorted(left.keys() | right.keys()):
        x, y = left.get(lap), right.get(lap)
        reasons = {}
        for name, row in (("baseline", x), ("candidate", y)):
            if not row:
                reasons[name] = ["missing"]
            elif row["pace_exclusions"]:
                reasons[name] = row["pace_exclusions"]
        if not reasons and group(x) != group(y):
            reasons["pair"] = ["different_compound_or_rainfall"]
        if reasons:
            excluded.append(dict(lap=lap, reasons=reasons))
            continue
        deltas = [t - s for s, t in zip(x["sectors"]["times_ms"], y["sectors"]["times_ms"])]
        compound, rainfall = group(x)
        delta = y["time_ms"] - x["time_ms"]
        pairs.append(dict(lap=lap, compound=compound, rainfall=rainfall, delta_ms=delta,
                          sector_delta_ms=deltas, residual_ms=delta - sum(deltas)))
    return dict(baseline=a, candidate=b, pairs=pairs, excluded=excluded,
                median_delta_ms=median(p["delta_ms"] for p in pairs) if pairs else None,
                composites={a: ideal_laps(left), b: ideal_laps(right)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(compare(args.baseline, args.candidate), indent=2))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

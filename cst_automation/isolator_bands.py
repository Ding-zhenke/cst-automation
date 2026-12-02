"""Offline sampled isolator bandwidth from direction-resolved carrier exports."""

import argparse
import csv
from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
from typing import Mapping, Optional, Sequence, Tuple

if __package__:
    from .curves import contiguous_bands
else:  # Standalone skill bundle ships curves.py alongside this file.
    from curves import contiguous_bands


_FREQ_TOL_GHZ = 1e-9
_COLUMNS = ("RF_GHz", "S11dB", "S22dB", "S21dB", "S12dB")
_METRICS = ("iso", "s11", "s22", "il")
_RANK_BY = ("bandwidth", "mean-il", "max-il")


@dataclass(frozen=True)
class Sweep:
    """One complete declared linear grid, its measured dB rows and source label."""

    start_ghz: float
    stop_ghz: float
    step_ghz: float
    rows: Sequence[Mapping]
    source: str = ""

    @classmethod
    def from_csv(cls, path, start_ghz, stop_ghz, step_ghz):
        """Read a UTF-8 CSV with the five columns listed in the skill."""
        with Path(path).open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            header = reader.fieldnames or []
            if len(set(header)) != len(header) or not set(_COLUMNS).issubset(header):
                raise ValueError(f"{path}: expected unique columns including {_COLUMNS}")
            return cls(start_ghz, stop_ghz, step_ghz, list(reader), str(path))


@dataclass(frozen=True)
class BandCriteria:
    """Port direction is S21 (1 to 2) or S12 (2 to 1). Limits use signed dB."""

    direction: str
    anchor_ghz: float
    min_iso_db: float
    max_s11_db: float
    max_s22_db: float
    max_il_db: Optional[float] = None
    strict: Tuple[str, ...] = ()

    def __post_init__(self):
        if self.direction not in ("S12", "S21"):
            raise ValueError("direction must be S12 or S21")
        limits = [self.anchor_ghz, self.min_iso_db, self.max_s11_db, self.max_s22_db]
        if self.max_il_db is not None:
            limits.append(self.max_il_db)
        if not all(math.isfinite(value) for value in limits):
            raise ValueError("anchor and limits must be finite")
        if set(self.strict).difference(_METRICS):
            raise ValueError(f"strict metric names must come from {_METRICS}")
        if "il" in self.strict and self.max_il_db is None:
            raise ValueError("strict il requires max_il_db")

    def failed_limits(self, point):
        """Return all failing metrics, including equality at a strict limit."""
        margins = {"iso": point["iso_db"] - self.min_iso_db,
                   "s11": self.max_s11_db - point["s11_db"],
                   "s22": self.max_s22_db - point["s22_db"]}
        if self.max_il_db is not None:
            margins["il"] = self.max_il_db - point["il_db"]
        return [key for key, margin in margins.items()
                if margin < 0 or (margin == 0 and key in self.strict)]


def _validated_points(sweep, criteria):
    start, stop, step = sweep.start_ghz, sweep.stop_ghz, sweep.step_ghz
    if not all(math.isfinite(v) for v in (start, stop, step)) or (
            stop < start or step <= 2 * _FREQ_TOL_GHZ):
        raise ValueError(f"{sweep.source}: invalid GHz start/stop/step")
    if not sweep.rows or abs(start + (len(sweep.rows) - 1) * step - stop) > _FREQ_TOL_GHZ:
        raise ValueError(f"{sweep.source}: row count disagrees with declared axis")

    parsed = []
    for index, row in enumerate(sweep.rows, 1):
        try:
            values = [float(row[key]) for key in _COLUMNS]
        except (KeyError, ValueError, TypeError) as exc:
            raise ValueError(f"{sweep.source}: invalid row {index}: {exc}") from exc
        if not all(math.isfinite(value) for value in values):
            raise ValueError(f"{sweep.source}: non-finite row {index}")
        parsed.append(values)
    points = []
    for i, (freq, s11, s22, s21, s12) in enumerate(sorted(parsed)):
        nominal = start + i * step
        if abs(freq - nominal) > _FREQ_TOL_GHZ:
            raise ValueError(f"{sweep.source}: expected {nominal:g} GHz, found {freq:g}")
        passed, blocked = (s21, s12) if criteria.direction == "S21" else (s12, s21)
        point = dict(freq_ghz=nominal, iso_db=passed - blocked, il_db=-passed,
                     s11_db=s11, s22_db=s22, s21_db=s21, s12_db=s12)
        if not math.isfinite(point["iso_db"]):
            raise ValueError(f"{sweep.source}: signed isolation overflow at {freq:g} GHz")
        point["failed"] = criteria.failed_limits(point)
        points.append(point)
    return points


def _merge_sweeps(sweeps, criteria, tolerance_db):
    """Check each grid and compare all coincident rows before selecting the finest."""
    if not sweeps:
        raise ValueError("supply a base sweep")
    if not math.isfinite(tolerance_db) or tolerance_db < 0:
        raise ValueError("overlap_tolerance_db must be finite and nonnegative")
    base = sweeps[0]
    samples = []
    for index, sweep in enumerate(sweeps):
        points = _validated_points(sweep, criteria)
        if sweep.start_ghz < base.start_ghz - _FREQ_TOL_GHZ or (
                sweep.stop_ghz > base.stop_ghz + _FREQ_TOL_GHZ):
            raise ValueError(f"{sweep.source}: refinement outside base sweep")
        samples.extend((p["freq_ghz"], index, p) for p in points)
    samples.sort(key=lambda item: item[:2])
    groups = []
    for item in samples:
        if not groups or item[0] - groups[-1][0][0] > _FREQ_TOL_GHZ:
            groups.append([])
        groups[-1].append(item)

    overlap_points = 0
    max_delta = 0.0
    shared_with_earlier = set()
    merged = []
    for group in groups:
        if len(group) > 1:
            overlap_points += 1
            indices = sorted(item[1] for item in group)
            shared_with_earlier.update(indices[1:])
            points = [item[2] for item in group]
            for key in ("s11_db", "s22_db", "s21_db", "s12_db", "iso_db"):
                values = [p[key] for p in points]
                delta = max(values) - min(values)
                if delta > tolerance_db:
                    raise ValueError(f"overlap at {group[0][0]:g} GHz: {key} differs by {delta:g} dB")
                max_delta = max(max_delta, delta)
            if any(p["failed"] != points[0]["failed"] for p in points[1:]):
                raise ValueError(f"overlap at {group[0][0]:g} GHz: threshold verdict differs")
        # Equal-resolution replicates retain the first input. All verdicts agree.
        merged.append(min(group, key=lambda item: (sweeps[item[1]].step_ghz, item[1]))[2])
    for index in range(1, len(sweeps)):
        if index not in shared_with_earlier:
            raise ValueError(f"{sweeps[index].source}: no common sample with earlier sweeps")
    return merged, overlap_points, max_delta


def analyze_isolator_band(sweeps: Sequence[Sweep], criteria: BandCriteria, *,
                          overlap_tolerance_db: float = 0.01) -> dict:
    """Measure the sampled joint band containing the measured anchor frequency."""
    points, overlaps, delta = _merge_sweeps(sweeps, criteria, overlap_tolerance_db)
    anchors = [p for p in points if abs(p["freq_ghz"] - criteria.anchor_ghz) <= _FREQ_TOL_GHZ]
    if len(anchors) != 1:
        raise ValueError(f"expected one measured anchor at {criteria.anchor_ghz:g} GHz")
    anchor = anchors[0]
    report = dict(criteria=asdict(criteria), anchor=anchor, band=None,
                  sources=[dict(source=s.source, start_ghz=s.start_ghz, stop_ghz=s.stop_ghz,
                                step_ghz=s.step_ghz, samples=len(s.rows)) for s in sweeps],
                  samples=len(points), overlap_points=overlaps, max_overlap_delta_db=delta,
                  overlap_tolerance_db=overlap_tolerance_db)
    if anchor["failed"]:
        return report

    freqs = [p["freq_ghz"] for p in points]
    bands = contiguous_bands(freqs, [int(not p["failed"]) for p in points],
                             criterion="above", threshold_db=1)
    band = next(b for b in bands if b["fmin_ghz"] <= anchor["freq_ghz"] <= b["fmax_ghz"])
    a, b = freqs.index(band["fmin_ghz"]), freqs.index(band["fmax_ghz"])
    inside = points[a:b + 1]
    width = band["bandwidth_ghz"]
    integral = math.fsum((left["il_db"] + right["il_db"]) / 2 *
                         (right["freq_ghz"] - left["freq_ghz"])
                         for left, right in zip(inside, inside[1:]))
    report["band"] = dict(
        fmin_ghz=freqs[a], fmax_ghz=freqs[b], bandwidth_ghz=width, samples=len(inside),
        mean_il_db=integral / width if width else inside[0]["il_db"],
        max_il_db=max(p["il_db"] for p in inside),
        min_iso_db=min(p["iso_db"] for p in inside),
        max_s11_db=max(p["s11_db"] for p in inside),
        max_s22_db=max(p["s22_db"] for p in inside),
        lower_neighbor=points[a - 1] if a else None,
        upper_neighbor=points[b + 1] if b + 1 < len(points) else None,
    )
    return report


def rank_candidates(candidates: Mapping[str, Sequence[Sweep]], criteria: BandCriteria,
                    *, overlap_tolerance_db: float = 0.01, rank_by: str = "bandwidth") -> list:
    """Rank candidates measured on a shared base grid, with optional local refinements."""
    if rank_by not in _RANK_BY:
        raise ValueError(f"rank_by must be one of {_RANK_BY}")
    bases = {}
    for name, sweeps in candidates.items():
        if not sweeps:
            raise ValueError(f"{name}: supply a base sweep")
        bases[name] = sweeps[0]
    if len(bases) > 1:
        for field in ("start_ghz", "stop_ghz", "step_ghz"):
            limits = [(getattr(base, field), name) for name, base in bases.items()]
            low, low_name = min(limits)
            high, high_name = max(limits)
            if not math.isclose(low, high, abs_tol=_FREQ_TOL_GHZ, rel_tol=0):
                raise ValueError(f"incomparable base grids: {field} is {low!r} for {low_name!r} "
                                 f"and {high!r} for {high_name!r}")
        if len({len(base.rows) for base in bases.values()}) != 1:
            raise ValueError("incomparable base grids: different base sample counts")
    reports = [dict(candidate=name, rank_by=rank_by, **analyze_isolator_band(
        sweeps, criteria, overlap_tolerance_db=overlap_tolerance_db))
        for name, sweeps in candidates.items()]

    def key(report):
        band = report["band"]
        if band is None:
            return (1, 0, 0, report["candidate"])
        width_key = -band["bandwidth_ghz"]
        if rank_by == "bandwidth":
            return (0, width_key, band["mean_il_db"], report["candidate"])
        loss = band["mean_il_db"] if rank_by == "mean-il" else band["max_il_db"]
        return (0, loss, width_key, report["candidate"])

    return sorted(reports, key=key)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sweep", nargs=5, action="append", required=True,
                        metavar=("CANDIDATE", "START", "STOP", "STEP", "CSV"),
                        help="linear grid in GHz; give the base first, then its refinements")
    parser.add_argument("--direction", choices=("S21", "S12"), required=True)
    for name in ("anchor-ghz", "min-iso-db", "max-s11-db", "max-s22-db"):
        parser.add_argument("--" + name, type=float, required=True)
    parser.add_argument("--max-il-db", type=float)
    parser.add_argument("--strict", nargs="+", choices=_METRICS, default=[])
    parser.add_argument("--overlap-tolerance-db", default=0.01, type=float)
    parser.add_argument("--rank-by", choices=_RANK_BY, default="bandwidth",
                        help="maximize width, or minimize mean/maximum insertion loss within the joint band")
    args = parser.parse_args(argv)
    try:
        criteria = BandCriteria(args.direction, args.anchor_ghz, args.min_iso_db,
                                args.max_s11_db, args.max_s22_db, args.max_il_db, tuple(args.strict))
        candidates = {}
        for name, start, stop, step, path in args.sweep:
            sweep = Sweep.from_csv(path, float(start), float(stop), float(step))
            candidates.setdefault(name, []).append(sweep)
        result = rank_candidates(candidates, criteria, overlap_tolerance_db=args.overlap_tolerance_db,
                                 rank_by=args.rank_by)
    except (ValueError, OSError, csv.Error) as exc:
        parser.exit(2, f"{parser.prog}: {exc}\n")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

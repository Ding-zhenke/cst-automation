from dataclasses import replace
import json

import pytest

from cst_automation.isolator_bands import BandCriteria, Sweep, analyze_isolator_band, main, rank_candidates


SPEC = BandCriteria("S12", 12, 20, -15, -15, strict=("s11", "s22"))


def row(freq, loss=2, iso=22, s11=-18, s22=-20):
    return dict(RF_GHz=freq, S12dB=-loss, S21dB=-loss - iso, S11dB=s11, S22dB=s22)


def test_direction_and_each_comparison_at_equality():
    sweep = Sweep(12, 12, 1, [row(12, loss=4, iso=20, s11=-15, s22=-15)])
    spec = replace(SPEC, max_il_db=4, strict=())
    result = analyze_isolator_band([sweep], spec)
    assert result["band"]["bandwidth_ghz"] == 0
    assert result["band"]["mean_il_db"] == 4
    assert result["band"]["lower_neighbor"] is result["band"]["upper_neighbor"] is None
    for metric in ("iso", "s11", "s22", "il"):
        strict = analyze_isolator_band([sweep], replace(spec, strict=(metric,)))
        assert strict["band"] is None
        assert strict["anchor"]["failed"] == [metric]
    reverse = analyze_isolator_band([sweep], replace(spec, direction="S21"))
    assert reverse["anchor"]["iso_db"] == -20
    assert reverse["anchor"]["il_db"] == 24
    assert reverse["anchor"]["failed"] == ["iso", "il"]


def test_local_dip_breaks_band_and_reports_all_adjacent_failures():
    base = Sweep(10, 14, 1, [row(14, s11=-14), row(13), row(12), row(11), row(10)])
    dip = Sweep(11, 12, 0.25, [row(11), row(11.25), row(11.5, iso=17, s22=-15),
                                row(11.75), row(12)])
    report = analyze_isolator_band([base, dip], SPEC)
    assert (report["samples"], report["overlap_points"], report["max_overlap_delta_db"]) == (8, 2, 0)
    band = report["band"]
    assert (band["fmin_ghz"], band["fmax_ghz"], band["bandwidth_ghz"]) == (11.75, 13, 1.25)
    assert (band["lower_neighbor"]["freq_ghz"], band["lower_neighbor"]["failed"]) == (11.5, ["iso", "s22"])
    assert (band["upper_neighbor"]["freq_ghz"], band["upper_neighbor"]["failed"]) == (14, ["s11"])


def test_frequency_mean_and_overlap_selection():
    base = Sweep(10, 12, 1, [row(10, loss=0), row(11, loss=12.004), row(12, loss=2)])
    fine = Sweep(11, 12, 0.5, [row(11, loss=12), row(11.5, loss=8), row(12, loss=2)])
    result = analyze_isolator_band([base, fine], SPEC)
    assert result["max_overlap_delta_db"] == pytest.approx(0.004)
    assert result["band"]["mean_il_db"] == pytest.approx((6 + 5 + 2.5) / 2)
    assert result["band"]["max_il_db"] == 12


@pytest.mark.parametrize(("sweep", "message"), [
    (Sweep(11, 13, 1, [row(11), row(13)]), "row count"),
    (Sweep(11, 13, 1, [row(11), row(11), row(13)]), "expected 12"),
    (Sweep(11, 13, 1, [row(11), row(12), row(13, s11=float("nan"))]), "non-finite"),
    (Sweep(11, 13, 0, []), "invalid GHz"),
])
def test_incomplete_or_invalid_axis_rejected(sweep, message):
    with pytest.raises(ValueError, match=message):
        analyze_isolator_band([sweep], SPEC)


def test_no_interpolation_or_unverified_stitching():
    base = Sweep(10, 12, 1, [row(10), row(11), row(12)])
    with pytest.raises(ValueError, match="measured anchor"):
        analyze_isolator_band([base], replace(SPEC, anchor_ghz=11.5))
    with pytest.raises(ValueError, match="no common sample"):
        analyze_isolator_band([base, Sweep(10.25, 10.75, .25, [row(10.25), row(10.5), row(10.75)])], SPEC)
    with pytest.raises(ValueError, match="outside base"):
        analyze_isolator_band([base, Sweep(12, 13, 1, [row(12), row(13)])], SPEC)
    with pytest.raises(ValueError, match="differs by"):
        analyze_isolator_band([base, Sweep(11, 11, 1, [row(11, s22=-21)])], SPEC)
    with pytest.raises(ValueError, match="threshold verdict differs"):
        analyze_isolator_band([Sweep(12, 12, 1, [row(12, s11=-15.001)]),
                               Sweep(12, 12, .1, [row(12, s11=-15)])], SPEC)


def test_rank_width_then_loss_and_handle_failed_anchor():
    def candidate(losses, iso=22):
        return [Sweep(10, 12, 1, [row(f, loss, iso=iso) for f, loss in zip((10, 11, 12), losses)])]

    candidates = {"wide": candidate([10, 4, 4]), "small": candidate([8, 8, 6]),
                  "failed": candidate([1, 1, 1], iso=0)}
    ranked = rank_candidates(candidates, SPEC)
    assert [r["candidate"] for r in ranked] == ["wide", "small", "failed"]
    capped = rank_candidates(candidates, replace(SPEC, max_il_db=8))
    assert [r["candidate"] for r in capped] == ["small", "wide", "failed"]
    assert capped[1]["band"]["lower_neighbor"]["failed"] == ["il"]


def test_cli_reads_bom_csv_and_recomputes_signed_quantities(tmp_path, capsys):
    path = tmp_path / "carrier.csv"
    path.write_text("RF_GHz,S11dB,S22dB,S21dB,S12dB,ISO,IL\n12,-18,-18,-29,-4,0,0\n",
                    encoding="utf-8-sig")
    main(["--sweep", "c", "12", "12", "1", str(path), "--direction", "S12",
          "--anchor-ghz", "12", "--min-iso-db", "20", "--max-s11-db", "-15", "--max-s22-db", "-15",
          "--rank-by", "max-il"])
    report, = json.loads(capsys.readouterr().out)
    assert report["rank_by"] == "max-il"
    assert report["anchor"]["iso_db"] == 25
    assert report["band"]["mean_il_db"] == 4


@pytest.mark.parametrize(("objective", "expected"), [
    ("bandwidth", ["wide", "low_mean", "low_peak"]),
    ("mean-il", ["low_mean", "low_peak", "wide"]),
    ("max-il", ["low_peak", "low_mean", "wide"]),
])
def test_ranking_switches_with_requested_objective(objective, expected):
    candidates = {
        "wide": [Sweep(10, 12, 1, [row(10, 12), row(11, 6), row(12, 6)])],
        "low_mean": [Sweep(10, 12, 1, [row(10, iso=0), row(11, 0), row(12, 8)])],
        "low_peak": [Sweep(10, 12, 1, [row(10, iso=0), row(11, 6), row(12, 6)])],
    }
    reports = rank_candidates(candidates, SPEC, rank_by=objective)
    assert [r["candidate"] for r in reports] == expected
    assert all(r["rank_by"] == objective for r in reports)


@pytest.mark.parametrize("objective", ["mean-il", "max-il"])
def test_equal_loss_prefers_width_then_failed_anchor_last(objective):
    candidates = {
        "a_short": [Sweep(11, 12, 1, [row(11, iso=0), row(12)])],
        "z_wide": [Sweep(11, 12, 1, [row(11), row(12)])],
        "failed": [Sweep(11, 12, 1, [row(11, iso=0), row(12, iso=0)])],
    }
    reports = rank_candidates(candidates, SPEC, rank_by=objective)
    assert [r["candidate"] for r in reports] == ["z_wide", "a_short", "failed"]


@pytest.mark.parametrize(("start", "stop", "step", "field"), [
    (11, 12, 1, "start_ghz"), (10, 13, 1, "stop_ghz"), (10, 12, .5, "step_ghz"),
])
def test_ranking_refuses_incomparable_base_axes(start, stop, step, field):
    base = Sweep(10, 12, 1, [row(10), row(11), row(12)])
    other = Sweep(start, stop, step, [row(start + i * step)
                                      for i in range(round((stop - start) / step) + 1)])
    with pytest.raises(ValueError, match=f"incomparable base grids: {field}"):
        rank_candidates({"a": [base], "b": [other]}, SPEC)


def test_comparable_base_axes_allow_roundoff_and_different_local_refinements():
    base = Sweep(10, 12, 1, [row(10), row(11), row(12)])
    shifted = replace(base, start_ghz=10 + 5e-10, stop_ghz=12 + 5e-10)
    fine = Sweep(11, 12, .5, [row(11), row(11.5), row(12)])
    reports = rank_candidates({"a": [base], "b": [shifted, fine]}, SPEC)
    assert {r["candidate"]: r["samples"] for r in reports} == {"a": 3, "b": 4}

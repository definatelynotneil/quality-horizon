import numpy as np
import pandas as pd

from qhorizon.signals import methods


def test_special_cause_outside_limits_is_concern_when_higher_is_worse():
    v = [10] * 11 + [20]
    sc = methods.special_cause(v, 10, 1, "lower_is_better")
    assert sc["labels"][-1] == "concern"
    assert sc["rules"]["outside"][-1]


def test_shift_of_seven_flags_improvement():
    v = [10, 11, 9, 10, 11, 9, 10] + [8.5] * 7
    sc = methods.special_cause(v, 10, 1, "lower_is_better", shift_run=7)
    assert all(sc["rules"]["shift"][-7:])
    assert sc["labels"][-1] == "improvement"


def test_shift_of_six_is_not_flagged_with_rule_of_seven():
    v = [10, 11, 9, 10, 11, 9, 10] + [8.5] * 6
    sc = methods.special_cause(v, 10, 1, "lower_is_better", shift_run=7)
    assert not any(sc["rules"]["shift"])


def test_trend_of_seven_rising_points():
    v = [10, 9, 10, 9, 10, 9, 10, 11, 12, 13, 14, 15]  # 9 -> 15 is 7 rising points
    sc = methods.special_cause(v, 12, 5, "higher_is_better", trend_run=7)
    assert all(sc["rules"]["trend"][-7:])
    assert sc["labels"][-1] == "improvement"


def test_ties_break_a_trend():
    v = [1, 2, 3, 3, 4, 5, 6]
    sc = methods.special_cause(v, 3.5, 10, "higher_is_better", trend_run=5)
    assert not any(sc["rules"]["trend"])


def test_two_of_three_beyond_two_sigma():
    v = [0, 0.5, -0.5, 0, 2.5, 0.2, 2.4]
    sc = methods.special_cause(v, 0, 1, "lower_is_better")
    assert sc["rules"]["two_of_three"][4] and sc["rules"]["two_of_three"][6]
    assert not sc["rules"]["two_of_three"][5]
    assert sc["labels"][-1] == "concern"


def test_xmr_screens_large_moving_ranges():
    v = [10, 11, 10, 11, 10, 11, 30, 11, 10, 11, 10, 11]
    screened = methods.xmr(v, "lower_is_better", screen_outliers=True)
    raw = methods.xmr(v, "lower_is_better", screen_outliers=False)
    assert screened["upper"][0] < raw["upper"][0]


def test_xmr_needs_minimum_points():
    assert methods.xmr([1, 2, 3], "lower_is_better")["state"] == "unassessed"


def test_laney_matches_prototype_for_waht():
    """The HTML prototype reported sigma_z 4.894 and centre 15.92% for WAHT."""
    from qhorizon import config
    df = pd.read_csv(config.ROOT / "data/raw/ecds_12hr/ecds_12hr_providers.csv")
    w = df[df["org_code"] == "RWP"].sort_values("month")
    out = methods.laney_p(w["k"], w["n"], "lower_is_better", baseline_points=24)
    assert abs(out["centre"] - 0.15921) < 1e-4
    assert abs(out["sigma_z"] - 4.8942) < 1e-3


def test_funnel_flags_clear_outlier():
    rng = np.random.default_rng(1)
    n = rng.integers(2000, 20000, 60)
    k = rng.binomial(n, 0.10)
    peers = pd.DataFrame({"numerator": k, "denominator": n})
    bad = methods.funnel_proportion(peers, 3000, 10000, "lower_is_better")
    ok = methods.funnel_proportion(peers, 1000, 10000, "lower_is_better")
    assert bad["state"] == "adverse"
    assert ok["state"] == "within"


def test_assurance():
    assert methods.assurance(0.5, 0.6, 0.7, "higher_is_better") == "consistently passing"
    assert methods.assurance(0.8, 0.6, 0.7, "higher_is_better") == "consistently failing"
    assert methods.assurance(0.65, 0.6, 0.7, "higher_is_better") == "hit and miss"


def test_comparator_gap_never_adverse():
    assert methods.comparator_gap(0.5, 0.9, "higher_is_better")["state"] == "watch"


def test_funnel_rate_flags_high_rate():
    import pandas as pd
    from qhorizon.signals import methods
    rng = np.random.default_rng(1)
    e = rng.uniform(5e4, 3e5, 120)
    k = rng.poisson(e * 2e-4)
    peers = pd.DataFrame({"numerator": k, "denominator": e})
    hi = methods.funnel_rate(peers, 120, 2e5, "lower_is_better")
    mid = methods.funnel_rate(peers, 40, 2e5, "lower_is_better")
    assert hi["state"] == "adverse" and mid["state"] == "within"
    assert abs(hi["p0"] - 20) < 2  # per 100,000

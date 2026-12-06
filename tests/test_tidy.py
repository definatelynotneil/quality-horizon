import pandas as pd
from qhorizon.adapters.tidy import comparators


def test_comparator_pools_counts_and_falls_back_to_median():
    d = pd.DataFrame({
        "indicator_id": ["a", "a", "b", "b", "b"], "period_end": ["2026-01-31"] * 5,
        "peer_group": [""] * 5, "value": [0.5, 0.1, 60, 70, 80],
        "numerator": [5, 10, None, None, None], "denominator": [10, 100, None, None, None]})
    c = comparators(d).set_index("indicator_id")
    assert abs(c.loc["a", "comparator_value"] - 15 / 110) < 1e-9 and c.loc["a", "comparator_label"] == "England"
    assert c.loc["b", "comparator_value"] == 70 and c.loc["b", "comparator_label"] == "Peer median"

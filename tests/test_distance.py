import numpy as np
import pandas as pd

from qhorizon import distance as D


def test_effective_number_bounds():
    assert D.effective_number(np.eye(4)) == 4
    assert abs(D.effective_number(np.ones((4, 4))) - 1) < 1e-9


def test_breadth_null_uses_available_only():
    ids = list("abcd")
    c = pd.DataFrame(np.eye(4), index=ids, columns=ids)
    c.loc["a", "b"] = c.loc["b", "a"] = 0.9
    narrow = D.breadth(["a", "b"], ids, c, draws=200)
    wide = D.breadth(["c", "d"], ids, c, draws=200)
    assert narrow["effective_n"] < wide["effective_n"]
    assert narrow["pct_narrower"] == 0.0


def test_shared_denominator_does_not_create_correlation():
    rng = np.random.default_rng(0)
    rows = []
    for org in range(40):
        for m in range(24):
            den = 1000 * (1 + 0.3 * rng.standard_normal())  # denominator wobbles, shared
            for ind in ("x", "y"):
                k = rng.poisson(20)
                rows.append({"indicator_id": ind, "org_code": str(org), "period_end": f"2025-{m % 12 + 1:02d}-28",
                             "value": k / den * 1000, "numerator": k, "denominator": den})
    t = pd.DataFrame(rows)
    t["period_end"] = pd.to_datetime(t["period_end"]) + pd.to_timedelta((np.arange(len(t)) // 2 // 12 % 2) * 365, "D")
    pol, units = {"x": "lower_is_better", "y": "lower_is_better"}, {"x": "rate", "y": "rate"}
    r = D.residuals(D.panel(t, pol, units))
    w = r.pivot_table(index=["org_code", "month"], columns="indicator_id", values="resid")
    assert abs(w.corr().loc["x", "y"]) < 0.15

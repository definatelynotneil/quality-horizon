"""Data from Palantir Foundry, mapped onto the app's observation table.

Foundry hands data over as a ``pyarrow.Table`` (from the ``%%sql -o`` magic or
``Dataset.get(alias).read_table(format="arrow")``). This adapter turns one into
a pandas DataFrame and renames its columns to the ones in
:mod:`qhorizon.schema`, using ``config/foundry.yaml``. Nothing about the
Foundry data model is assumed here: every column name lives in that file.

Where the table comes from (``source.kind`` in ``config/foundry.yaml``):

* ``table``   a table handed over in Python with :func:`set_table` (notebooks, tests)
* ``dataset`` a Foundry dataset alias, read with ``foundry.transforms.Dataset``
* ``file``    a Parquet or CSV file, e.g. a sample saved from a notebook

In a notebook, :func:`check` shows how a table maps before the app is run.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import yaml

from qhorizon.adapters import register
from qhorizon.adapters.tidy import comparators
from qhorizon.schema import empty_observations

_TABLE = None  # set by set_table()


def set_table(table) -> None:
    """Hand the adapter a pyarrow.Table or pandas DataFrame (used when source.kind is "table")."""
    global _TABLE
    _TABLE = table


def to_pandas(table) -> pd.DataFrame:
    """Accept a pyarrow.Table, anything with .to_pandas(), or a DataFrame."""
    if isinstance(table, pd.DataFrame):
        return table.copy()
    if hasattr(table, "to_pandas"):
        return table.to_pandas()
    raise TypeError(f"Expected a pyarrow.Table or pandas DataFrame, got {type(table).__name__}")


def load_mapping(root: Path) -> dict:
    path = Path(root) / "config" / "foundry.yaml"
    return yaml.safe_load(path.read_text()) or {}


def read_source(mapping: dict, root: Path):
    src = mapping.get("source") or {}
    kind = src.get("kind", "file")
    if kind == "table":
        if _TABLE is None:
            raise RuntimeError("source.kind is 'table' but nothing was passed to qhorizon.adapters.foundry.set_table()")
        return _TABLE
    if kind == "dataset":
        from foundry.transforms import Dataset  # only exists inside Foundry
        return Dataset.get(src["dataset_alias"]).read_table(format="arrow")
    if kind == "file":
        path = Path(root) / src["file"]
        if not path.exists():
            raise FileNotFoundError(f"Foundry sample file not found: {path}")
        if path.suffix == ".parquet":
            import pyarrow.parquet as pq
            return pq.read_table(path)
        return pd.read_csv(path)
    raise ValueError(f"source.kind must be table, dataset or file, not {kind!r}")


def _rename(df: pd.DataFrame, mapping: dict) -> pd.DataFrame:
    """Rename source columns to app columns; unmapped app columns are left for conform() to add."""
    cols = {k: v for k, v in (mapping.get("columns") or {}).items() if v}
    missing = [v for v in cols.values() if v not in df.columns]
    if missing:
        raise KeyError(f"config/foundry.yaml names columns that are not in the table: {missing}. "
                       f"The table has: {list(df.columns)}")
    out = pd.DataFrame({app: df[src] for app, src in cols.items()})
    return out


def _unpivot(df: pd.DataFrame, mapping: dict) -> pd.DataFrame:
    """Wide layout: one column per indicator -> one row per indicator."""
    wide = mapping.get("wide_indicators") or {}
    keep = [v for k, v in (mapping.get("columns") or {}).items() if v and k not in ("indicator_id", "value")]
    long = df.melt(id_vars=keep, value_vars=list(wide), var_name="_ind", value_name="_val")
    long["_ind"] = long["_ind"].map(wide)
    cols = dict(mapping.get("columns") or {})
    cols["indicator_id"], cols["value"] = "_ind", "_val"
    return _rename(long, {"columns": cols})


def to_observations(table, mapping: dict, ctx) -> dict:
    """Map a Foundry table onto ``{"observations", "peers"}`` as other adapters return."""
    df = to_pandas(table)
    df = _unpivot(df, mapping) if mapping.get("layout") == "wide" else _rename(df, mapping)
    if "indicator_id" not in df or "org_code" not in df or "period_end" not in df:
        raise KeyError("config/foundry.yaml must map org_code, indicator_id and period_end (or set layout: wide)")

    codes = {str(k): str(v) for k, v in (mapping.get("indicator_codes") or {}).items()}
    df["indicator_id"] = df["indicator_id"].astype(str).map(lambda s: codes.get(s, s))
    aliases = ctx.org_alias_map()
    aliases.update({str(k): str(v) for k, v in (mapping.get("org_codes") or {}).items()})
    df["org_code"] = df["org_code"].astype(str).str.strip().map(lambda s: aliases.get(s, s))

    for c in ("period_start", "period_end"):
        if c in df:
            df[c] = pd.to_datetime(df[c])
    if "period_start" not in df:
        df["period_start"] = df["period_end"]
    if "period_label" not in df:
        df["period_label"] = df["period_end"].dt.strftime("%b %Y")
    for c in ("value", "numerator", "denominator"):
        df[c] = pd.to_numeric(df[c], errors="coerce") if c in df else float("nan")
    scale = float(mapping.get("value_scale", 1) or 1)
    df["value"] = df["value"] * scale
    df["value"] = df["value"].fillna(df["numerator"] / df["denominator"])
    if "peer_group" not in df:
        df["peer_group"] = ""
    df["peer_group"] = df["peer_group"].fillna("").astype(str)
    if "org_name" not in df:
        df["org_name"] = df["org_code"]
    df["source"] = df["source"] if "source" in df else (mapping.get("source_label") or "Foundry")

    df = df[df["indicator_id"].isin(ctx.indicators["id"])]

    # Funnel peers: every organisation with counts, in scope or not.
    peers = df.dropna(subset=["numerator", "denominator"])[
        ["indicator_id", "period_end", "org_code", "org_name", "numerator", "denominator", "peer_group"]]

    obs = df[df["org_code"].isin(ctx.org_codes)].copy()
    if mapping.get("compute_comparator", True) and "comparator_value" not in obs and len(obs):
        comp = comparators(df)
        rates = set(ctx.indicators.loc[ctx.indicators["unit"] == "rate", "id"])
        comp.loc[comp["indicator_id"].isin(rates) & (comp["comparator_label"] == "England"), "comparator_value"] *= 100000
        comp["comparator_label"] = comp["comparator_label"].replace(
            {"England": mapping.get("comparator_label", "All organisations in the data")})
        obs = obs.merge(comp, on=["indicator_id", "period_end", "peer_group"], how="left")
    return {"observations": obs if len(obs) else empty_observations(), "peers": peers}


@register("foundry")
def load(ctx) -> dict:
    mapping = load_mapping(ctx.root)
    return to_observations(read_source(mapping, ctx.root), mapping, ctx)


def check(table, root: Path | None = None) -> pd.DataFrame:
    """Print how a table maps onto the app, for use in a notebook.

    >>> from qhorizon.adapters import foundry
    >>> foundry.check(query)          # query is the pyarrow.Table from %%sql -o query
    """
    from qhorizon import config

    ctx = config.load(root)
    mapping = load_mapping(ctx.root)
    schema = getattr(table, "schema", None)
    print("Columns in the table:")
    print(schema if schema is not None else to_pandas(table).dtypes.to_string())
    print(f"\nRows: {getattr(table, 'num_rows', None) or len(to_pandas(table))}")

    raw = to_pandas(table)
    cols = mapping.get("columns") or {}
    print("\nconfig/foundry.yaml column mapping:")
    for app, src in cols.items():
        state = "not set" if not src else ("OK" if src in raw.columns else "NOT IN TABLE")
        print(f"  {app:<16} <- {src or '':<30} {state}")
    try:
        out = to_observations(table, mapping, ctx)
    except (KeyError, ValueError, TypeError) as e:
        print(f"\nCannot map yet: {e}")
        return pd.DataFrame()

    df = _unpivot(raw, mapping) if mapping.get("layout") == "wide" else _rename(raw, mapping)
    codes = {str(k): str(v) for k, v in (mapping.get("indicator_codes") or {}).items()}
    ids = df["indicator_id"].astype(str).map(lambda s: codes.get(s, s))
    unknown = sorted(set(ids) - set(ctx.indicators["id"]))
    if unknown:
        print(f"\n{len(unknown)} indicator codes are not in config/indicators.yaml and will be dropped "
              f"(map them under indicator_codes, or add them to indicators.yaml): {unknown[:15]}")
    obs = out["observations"]
    print(f"\nObservations for organisations in scope: {len(obs)} "
          f"({obs['org_code'].nunique() if len(obs) else 0} organisations, "
          f"{obs['indicator_id'].nunique() if len(obs) else 0} indicators)")
    print(f"Peer rows for funnel plots: {len(out['peers'])}")
    return obs

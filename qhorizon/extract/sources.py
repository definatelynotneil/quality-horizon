"""One extractor per published source. Each takes the folder of raw downloads
and returns a tidy table for every England provider it can find."""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

from qhorizon.extract import month_from_text, monthly, tidy, title_period, with_header

EXTRACTORS = {}


def extractor(name):
    def wrap(fn):
        EXTRACTORS[name] = fn
        return fn
    return wrap


def _num(s):
    return pd.to_numeric(pd.Series(s).astype(str).str.replace(",", "").str.strip()
                         .replace({"*": None, "-": None, "": None, "nan": None}), errors="coerce")


# --------------------------------------------------------------------------- A&E (monthly sitrep CSVs)
@extractor("ae_monthly")
def ae_monthly(folder: Path) -> pd.DataFrame:
    """A&E 4-hour performance (A01) and 12-hour trolley waits from decision to admit (A03)."""
    out = []
    files = [f for f in folder.glob("*.csv") if re.search(r"(Monthly-AE|CSV)", f.name) and "QMCO" not in f.name
             and "SHMI" not in f.name]
    for f in files:
        df = pd.read_csv(f, dtype=str, encoding="latin-1")
        if "Org Code" not in df.columns or "Period" not in df.columns:
            continue
        df = df.loc[:, ~df.columns.str.startswith("Unnamed")]
        period = month_from_text(df["Period"].dropna().iloc[0])
        att = [c for c in df.columns if c.startswith("A&E attendances")]
        over = [c for c in df.columns if c.startswith("Attendances over 4hrs")]
        adm = [c for c in df.columns if c.startswith("Emergency admissions via A&E")]
        dta12 = next(c for c in df.columns if "12+ hrs from DTA" in c)
        num = {c: _num(df[c]).fillna(0).to_numpy() for c in att + over + adm + [dta12]}
        total = sum(num[c] for c in att)
        within = total - sum(num[c] for c in over)
        admissions = sum(num[c] for c in adm)
        type1 = num[next(c for c in att if c.endswith("Type 1") and "Booked" not in c)]
        for i, code in enumerate(df["Org Code"].str.strip()):
            if code.upper() == "TOTAL":   # England total row, not a provider
                continue
            base = dict(org_code=code, org_name=str(df["Org name"].iloc[i]).strip(), **monthly(period),
                        peer_group="type1" if type1[i] > 0 else "no_type1",
                        source="NHS England A&E attendances and emergency admissions", source_file=f.name)
            if total[i] > 0:
                out.append({**base, "indicator_id": "ae_4hr", "numerator": within[i], "denominator": total[i],
                            "value": within[i] / total[i]})
            if admissions[i] > 0:
                out.append({**base, "indicator_id": "ae_12hr_dta", "numerator": num[dta12][i],
                            "denominator": admissions[i], "value": num[dta12][i] / admissions[i]})
    df = tidy(out)
    # a month can arrive twice (original and revised): keep the revised/latest file
    return df.sort_values("source_file").drop_duplicates(["indicator_id", "org_code", "period_end"], keep="last")


# --------------------------------------------------------------------------- Diagnostics DM01
@extractor("dm01")
def dm01(folder: Path) -> pd.DataFrame:
    out = []
    for f in folder.glob("*Diagnostics*Provider*.xls*"):
        raw = pd.read_excel(f, sheet_name="Provider", header=None)
        period = month_from_text(title_period(raw))
        df = with_header(raw, "Provider Code").dropna(subset=["Provider Code"])
        n, k = _num(df["Total Waiting List"]), _num(df["Number waiting 6+ Weeks"])
        for code, name, nn, kk in zip(df["Provider Code"], df["Provider Name"], n, k):
            if nn and nn > 0:
                out.append(dict(indicator_id="dm01_6wk", org_code=str(code).strip(), org_name=name, **monthly(period),
                                numerator=kk, denominator=nn, value=kk / nn,
                                source="NHS England diagnostic waiting times (DM01)", source_file=f.name))
    return tidy(out)


# --------------------------------------------------------------------------- RTT incomplete pathways
@extractor("rtt")
def rtt(folder: Path) -> pd.DataFrame:
    out = []
    for f in folder.glob("Incomplete-Provider*.xls*"):
        raw = pd.read_excel(f, sheet_name="Provider", header=None)
        period = month_from_text(title_period(raw))
        df = with_header(raw, "Provider Code")
        df = df[df["Treatment Function Code"] == "C_999"]
        n = _num(df["Total number of incomplete pathways"])
        w18, w52 = _num(df["Total within 18 weeks"]), _num(df["Total 52 plus weeks"])
        for code, name, nn, a, b in zip(df["Provider Code"], df["Provider Name"], n, w18, w52):
            if not nn or nn <= 0:
                continue
            base = dict(org_code=str(code).strip(), org_name=name, **monthly(period), denominator=nn,
                        source="NHS England RTT waiting times", source_file=f.name)
            out.append({**base, "indicator_id": "rtt_18wk", "numerator": a, "value": a / nn})
            out.append({**base, "indicator_id": "rtt_52wk", "numerator": b, "value": b / nn})
    return tidy(out)


# --------------------------------------------------------------------------- Cancer waiting times
@extractor("cancer")
def cancer(folder: Path) -> pd.DataFrame:
    ids = {"FDS": "cwt_fds", "31D": "cwt_31d", "62D": "cwt_62d"}
    frames = []
    for f in sorted(folder.glob("*Monthly-Time-Series*.xlsx")):
        raw = pd.read_excel(f, sheet_name="Provider Level Performance", header=None)
        hdr = next(i for i, r in raw.iterrows() if "Standard" in r.values)
        months = raw.iloc[hdr - 1]
        data = raw.iloc[hdr + 1:]
        data = data[(data[5] == "ALL CANCERS") & data[4].isin(ids) & (data[1] != "Total")]
        for col, label in months.items():
            if not isinstance(label, str) or not re.match(r"[A-Z][a-z]{2}-\d{4}", label):
                continue
            period = month_from_text(label)
            tot, within = _num(data[col]), _num(data[col + 1])
            frames.append(pd.DataFrame({
                "indicator_id": data[4].map(ids).to_numpy(), "org_code": data[1].astype(str).str.strip().to_numpy(),
                "org_name": data[3].to_numpy(), **{k: v for k, v in monthly(period).items()},
                "numerator": within.to_numpy(), "denominator": tot.to_numpy(),
                "provisional": "Provisional" in f.name, "source": "NHS England cancer waiting times",
                "source_file": f.name}))
    df = pd.concat(frames, ignore_index=True)
    df = df[df["denominator"] > 0]
    df["value"] = df["numerator"] / df["denominator"]
    df = tidy(df)
    return df.sort_values("source_file").drop_duplicates(["indicator_id", "org_code", "period_end"], keep="last")


# --------------------------------------------------------------------------- SHMI
@extractor("shmi")
def shmi(folder: Path) -> pd.DataFrame:
    bands = {1: "Higher than expected", 2: "As expected", 3: "Lower than expected"}
    out = []
    for f in folder.glob("Historical_trust_level_SHMI*.csv"):
        df = pd.read_csv(f, dtype=str, encoding="utf-8-sig")
        for _, r in df.iterrows():
            start, end = r["TIME_PERIOD"].split("_")
            p0, p1 = month_from_text(start[:3] + " " + start[3:]), month_from_text(end[:3] + " " + end[3:])
            band = pd.to_numeric(r["SHMI_BANDING"], errors="coerce")
            out.append(dict(indicator_id="shmi", org_code=r["PROVIDER_CODE"], org_name=r["PROVIDER_NAME"],
                            period_start=p0.start_time, period_end=p1.end_time.normalize(),
                            period_label=f"{p0.strftime('%b %Y')} – {p1.strftime('%b %Y')}",
                            value=pd.to_numeric(r["SHMI_VALUE"], errors="coerce"),
                            numerator=pd.to_numeric(r["OBSERVED"], errors="coerce"),
                            denominator=pd.to_numeric(r["EXPECTED"], errors="coerce"),
                            published_band=bands.get(band, ""), source="NHS England Digital SHMI",
                            source_file=f.name, _pub=r["PUBLICATION_MONTH"]))
    df = pd.DataFrame(out)
    df = df.drop_duplicates(["org_code", "period_end"], keep="last").drop(columns="_pub")
    return tidy(df)


# --------------------------------------------------------------------------- KH03 beds
def _kh03(folder: Path) -> pd.DataFrame:
    rows = []
    for f in folder.glob("*.xlsx"):
        if not re.search(r"(Overnight)", f.name):
            continue
        raw = pd.read_excel(f, sheet_name="NHS Trust by Sector", header=None)
        h = next(i for i, r in raw.iterrows() if "Org Code" in r.values)
        hdr = [str(c).strip() for c in raw.iloc[h]]
        data = raw.iloc[h + 1:]
        ga = [i for i, c in enumerate(hdr) if c == "General & Acute"]
        tot = [i for i, c in enumerate(hdr) if c == "Total"]
        code_i, name_i, year_i, end_i = hdr.index("Org Code"), hdr.index("Org Name"), hdr.index("Year"), hdr.index("Period End")
        for _, r in data.iterrows():
            code = r.iloc[code_i]
            if not isinstance(code, str) or not code.strip():
                continue
            fy, end_month = str(r.iloc[year_i]), str(r.iloc[end_i]).strip().lower()
            start_year = int(fy[:4])
            mon = {"june": 6, "september": 9, "december": 12, "march": 3}[end_month]
            q_end = pd.Period(year=start_year + (1 if mon == 3 else 0), month=mon, freq="M")
            rows.append(dict(org_code=code.strip(), org_name=r.iloc[name_i], quarter_end=q_end,
                             avail_ga=pd.to_numeric(r.iloc[ga[0]], errors="coerce"),
                             occ_ga=pd.to_numeric(r.iloc[ga[1]], errors="coerce"),
                             occ_total=pd.to_numeric(r.iloc[tot[1]], errors="coerce"),
                             source_file=f.name))
    df = pd.DataFrame(rows)
    return df.sort_values("source_file").drop_duplicates(["org_code", "quarter_end"], keep="last")


@extractor("kh03")
def kh03(folder: Path) -> pd.DataFrame:
    """General and acute overnight bed occupancy by quarter (A07)."""
    k = _kh03(folder)
    k = k[k["avail_ga"] > 0]
    out = []
    for _, r in k.iterrows():
        q = r["quarter_end"]
        out.append(dict(indicator_id="kh03_ga_occupancy", org_code=r["org_code"], org_name=r["org_name"],
                        period_start=(q - 2).start_time, period_end=q.end_time.normalize(),
                        period_label=f"Quarter to {q.strftime('%b %Y')}", numerator=r["occ_ga"],
                        denominator=r["avail_ga"], value=r["occ_ga"] / r["avail_ga"],
                        source="NHS England bed availability and occupancy (KH03)", source_file=r["source_file"]))
    return tidy(out)


# --------------------------------------------------------------------------- UKHSA infections
HCAI = {"MRSA": "hcai_mrsa", "MSSA": "hcai_mssa", "E-coli": "hcai_ecoli", "Klebsiella": "hcai_kleb",
        "P-aeruginosa": "hcai_paer", "CDI": "hcai_cdi"}


@extractor("hcai")
def hcai(folder: Path) -> pd.DataFrame:
    """Trust-apportioned cases per 100,000 occupied bed-days. Bed-days come from KH03
    (average occupied overnight beds in the quarter × days in the month); months outside
    KH03 coverage use the nearest quarter."""
    beds = _kh03(folder)
    frames = []
    for f in sorted(folder.glob("*monthly-table*.ods")):
        key = next(k for k in HCAI if f.name.lower().startswith(k.lower()))
        x = pd.ExcelFile(f, engine="odf")
        t = pd.read_excel(x, sheet_name=next(s for s in x.sheet_names if s.startswith("Table_2")), header=3)
        t = t[t["Organisation type"] == "NHS acute trust"]
        metrics = ["Hospital-onset, healthcare-associated"]
        if key == "CDI":
            metrics.append("Community-onset, healthcare-associated")
        t = t[t["Metric"].isin(metrics)]
        g = t.groupby(["Organisation code", "Organisation name", "Year", "Month"], as_index=False)["Figure"].sum()
        g["indicator_id"], g["source_file"] = HCAI[key], f.name
        frames.append(g)
    df = pd.concat(frames, ignore_index=True)
    df = df.sort_values("source_file").drop_duplicates(["indicator_id", "Organisation code", "Year", "Month"], keep="last")
    df["period"] = [pd.Period(year=int(y), month=int(m), freq="M") for y, m in zip(df["Year"], df["Month"])]
    # bed-days
    qmap = {}
    for _, b in beds.iterrows():
        qmap.setdefault(b["org_code"], []).append((b["quarter_end"], b["occ_total"]))
    denoms = []
    for code, p in zip(df["Organisation code"], df["period"]):
        qs = qmap.get(code)
        if not qs:
            denoms.append(np.nan)
            continue
        q_end = min(qs, key=lambda q: abs((q[0] - p).n - 1))  # quarter containing or nearest to the month
        denoms.append(q_end[1] * p.days_in_month)
    df["denominator"] = denoms
    out = pd.DataFrame({
        "indicator_id": df["indicator_id"], "org_code": df["Organisation code"], "org_name": df["Organisation name"],
        "period_start": [p.start_time for p in df["period"]], "period_end": [p.end_time.normalize() for p in df["period"]],
        "period_label": [p.strftime("%b %Y") for p in df["period"]], "numerator": df["Figure"],
        "denominator": df["denominator"], "source": "UKHSA mandatory HCAI surveillance", "source_file": df["source_file"],
    })
    out["value"] = out["numerator"] / out["denominator"] * 100000
    return tidy(out)


# --------------------------------------------------------------------------- Friends and Family Test
@extractor("fft")
def fft(folder: Path) -> pd.DataFrame:
    out = []
    for f in folder.glob("*.xlsm"):
        if "(1)" in f.name:
            continue
        name = f.name.lower()
        kind = "fft_ae" if re.search(r"(-ae-|accident|_ae_)", name) else "fft_ip"
        period = month_from_text(name.replace("sept", "sep"))
        raw = pd.read_excel(f, sheet_name="Trusts", header=None)
        h = next(i for i, r in raw.iterrows() if "Trust Code" in r.values)
        hdr = list(raw.iloc[h])
        sub = list(raw.iloc[h + 1])
        ci, ri = hdr.index("Trust Code"), hdr.index("Total Responses")
        vg, gd = sub.index("Very Good"), sub.index("Good")
        for _, r in raw.iloc[h + 2:].iterrows():
            code = r.iloc[ci]
            n = pd.to_numeric(r.iloc[ri], errors="coerce")
            if not isinstance(code, str) or not n or n <= 0:
                continue
            pos = pd.to_numeric(r.iloc[vg], errors="coerce") + pd.to_numeric(r.iloc[gd], errors="coerce")
            out.append(dict(indicator_id=kind, org_code=code.strip(), org_name=r.iloc[ci + 1], **monthly(period),
                            numerator=pos, denominator=n, value=pos / n,
                            source="NHS England Friends and Family Test", source_file=f.name))
    df = tidy(out)
    return df.drop_duplicates(["indicator_id", "org_code", "period_end"], keep="last")


# --------------------------------------------------------------------------- Cancelled operations
@extractor("qmco")
def qmco(folder: Path) -> pd.DataFrame:
    """Cancelled operations not treated within 28 days, as a share of last-minute cancellations (B10)."""
    out = []
    for f in folder.glob("QMCO*.csv"):
        df = pd.read_csv(f, dtype=str)
        for _, r in df.iterrows():
            start_year = int(re.match(r"(\d{4})", r["Year"]).group(1))
            mon = MON[r["Period Name"].strip().upper()]
            q = pd.Period(year=start_year + (1 if mon == 3 else 0), month=mon, freq="M")
            n, k = pd.to_numeric(r["Cancelled Operations"]), pd.to_numeric(r["Breaches Of Standard"])
            if n and n > 0:
                out.append(dict(indicator_id="qmco_28day", org_code=r["Org Code"].strip(), org_name=r["Org Name"],
                                period_start=(q - 2).start_time, period_end=q.end_time.normalize(),
                                period_label=f"Quarter to {q.strftime('%b %Y')}", numerator=k, denominator=n,
                                value=k / n, source="NHS England cancelled elective operations", source_file=f.name))
    df = tidy(out)
    return df.sort_values("source_file").drop_duplicates(["org_code", "period_end"], keep="last")


MON = {"JUNE": 6, "SEPTEMBER": 9, "DECEMBER": 12, "MARCH": 3}


# --------------------------------------------------------------------------- NHS Staff Survey
NSS = {  # indicator: (column stem, is a proportion with _n column)
    "nss_raising_concerns": ("q20a", True),
    "nss_engagement": ("theme_engagement", False),
    "nss_recommend_care": ("q25d", True),
    "nss_bullying_colleagues": ("q14c", True),
    "nss_bullying_managers": ("q14b", True),
}


@extractor("staff_survey")
def staff_survey(folder: Path) -> pd.DataFrame:
    out = []
    for f in folder.glob("NSS-Benchmark*.xlsx"):
        sheets = pd.read_excel(f, sheet_name=None)
        for group, df in sheets.items():
            if "org_id" not in df.columns:
                continue
            for iid, (stem, prop) in NSS.items():
                for year in range(2021, 2031):
                    col = f"{stem}_{year}"
                    if col not in df.columns:
                        continue
                    n = df[f"{stem}_n_{year}"] if prop and f"{stem}_n_{year}" in df.columns else None
                    for i, r in df.iterrows():
                        v = pd.to_numeric(r[col], errors="coerce")
                        if pd.isna(v):
                            continue
                        nn = pd.to_numeric(n.iloc[i], errors="coerce") if n is not None else np.nan
                        out.append(dict(indicator_id=iid, org_code=str(r["org_id"]).strip(), org_name=r["org_name"],
                                        period_start=pd.Timestamp(year, 9, 1), period_end=pd.Timestamp(year, 12, 31),
                                        period_label=f"{year} survey", value=v,
                                        numerator=v * nn if prop else np.nan, denominator=nn if prop else np.nan,
                                        peer_group=group, source="NHS Staff Survey", source_file=f.name))
    return tidy(out)


# --------------------------------------------------------------------------- CQC latest ratings
CQC_SCORE = {"Inadequate": 1, "Requires improvement": 2, "Good": 3, "Outstanding": 4}
CQC_KEY_QUESTIONS = {"Safe": "cqc_safe", "Effective": "cqc_effective", "Caring": "cqc_caring",
                     "Responsive": "cqc_responsive", "Well-led": "cqc_well_led"}


@extractor("cqc_ratings")
def cqc_ratings(folder: Path) -> pd.DataFrame:
    """Trust-level CQC ratings (J01) from the monthly "Latest ratings" .ods.

    Overall: Service = Overall, Domain = Overall; for trusts rated under CQC's new
    approach the overall rating sits under Service = Well-led, Domain = Overall.
    The latest publication wins. When CQC published two different ratings on the
    same date (the README says to check the website), the band is left blank so the
    measure shows as unassessed rather than guessing.
    """
    from qhorizon.extract.ods_stream import read_sheet
    files = sorted(folder.glob("*Latest_ratings*.ods"))
    if not files:
        return tidy([])
    f = files[-1]
    df = read_sheet(f, "Providers")
    code = df["Provider ODS Code"].where(df["Provider ODS Code"].notna() & (df["Provider ODS Code"] != "-"),
                                         df["Provider ID"])
    df = df.assign(org_code=code.astype(str).str.strip(),
                   date=pd.to_datetime(df["Publication Date"], errors="coerce"))
    df = df[df["Report Type"] == "Provider"]
    svc, dom = df["Service / Population Group"], df["Domain"]
    overall = df[(dom == "Overall") & svc.isin(["Overall", "Well-led"])].assign(indicator_id="cqc_overall")
    keyq = df[(svc == "Overall") & dom.isin(list(CQC_KEY_QUESTIONS))]
    keyq = keyq.assign(indicator_id=keyq["Domain"].map(CQC_KEY_QUESTIONS))
    d = pd.concat([overall, keyq])
    d = d[d["date"] == d.groupby(["indicator_id", "org_code"])["date"].transform("max")]
    clash = d.groupby(["indicator_id", "org_code"])["Latest Rating"].transform("nunique") > 1
    d = d.drop_duplicates(["indicator_id", "org_code"])
    rating = d["Latest Rating"].where(~clash.loc[d.index], "")
    out = pd.DataFrame({
        "indicator_id": d["indicator_id"], "org_code": d["org_code"], "org_name": d["Provider Name"],
        "period_start": d["date"], "period_end": d["date"],
        "period_label": "Published " + d["date"].dt.strftime("%d %b %Y")
        + np.where(d["Inherited Rating (Y/N)"] == "Y", " (inherited)", ""),
        "value": rating.map(CQC_SCORE), "published_band": rating.fillna(""),
        "source": "CQC latest ratings", "source_file": f.name})
    return tidy(out)

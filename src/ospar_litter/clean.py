"""Cleaning for the OSPAR beach-litter export.

The main entry point is `clean_surveys(raw)`. It returns one row per 100 m
survey with typed columns, the target `total_items`, and per-material totals.
It also returns a log of what each step changed, which the notebook prints.
"""
import re

import numpy as np
import pandas as pd

from .items import fishing_columns, standardise_items
from .config import (
    FISHING_CODES, LEGACY_EXCLUDED, LEGACY_ITEM_GROUPS, MATERIAL_GROUPS, MONTH_TO_SEASON,
    PELLETS_COL, PERIOD_TO_SEASON, PII_COLS, POLLUTANT_CODES, REMARKS_COL,
    SENTINEL_VALUES, SUBCODE_PARENT,
)

ITEM_RE = re.compile(r"^(?P<material>[^:]+):\s*(?P<name>.+?)\s*\[(?P<code>\d+)\]$")
DMS_RE = re.compile(
    r"""^\s*(?P<deg>\d+(?:\.\d+)?)\s*°\s*(?P<min>\d+(?:\.\d+)?)?\s*'?\s*
        (?P<sec>\d+(?:\.\d+)?)?\s*(?:"|''|′′|″)?\s*(?P<hem>[NSEWnsew])\s*$""",
    re.VERBOSE,
)
DDM_RE = re.compile(
    r"^\s*(?P<deg>\d+)\s*°\s*(?P<min>\d+)[,.](?P<frac>\d+)\s*(?:''|\"|′′|″)?\s*(?P<hem>[NSEWnsew])\s*$"
)


# --------------------------------------------------------------------------
# Column catalogue
# --------------------------------------------------------------------------
def item_catalogue(columns) -> pd.DataFrame:
    """One row per litter column with its material, OSPAR code and role.

    role is one of:
      base      - counted in the survey total (incl. old-protocol codes 200-210)
      subcode   - split of a parent item (already included in the parent)
      pollutant - wax / other pollutants (not an item count)
      excluded  - old-protocol faeces codes (207, 208), not litter
      pellets   - Yes/No flag
      remarks   - free text
    """
    rows = []
    for col in columns:
        m = ITEM_RE.match(col)
        if not m:
            continue
        code = int(m["code"])
        material = m["material"].strip()
        if col == PELLETS_COL:
            role = "pellets"
        elif col == REMARKS_COL:
            role = "remarks"
        elif code in SUBCODE_PARENT:
            role = "subcode"
        elif code in POLLUTANT_CODES:
            role = "pollutant"
        elif code in LEGACY_EXCLUDED:
            role = "excluded"
        elif code in LEGACY_ITEM_GROUPS or material in MATERIAL_GROUPS:
            role = "base"          # counted in the total (incl. old-protocol codes)
        else:
            role = "unknown"
        rows.append({
            "column": col, "material": material, "name": m["name"], "code": code,
            "role": role,
            "material_group": LEGACY_ITEM_GROUPS.get(code, MATERIAL_GROUPS.get(material)),
            "parent_code": SUBCODE_PARENT.get(code),
            "old_protocol_code": code in LEGACY_ITEM_GROUPS,
        })
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------
# Small parsers
# --------------------------------------------------------------------------
def dms_to_decimal(value) -> float:
    """Convert a coordinate like 54°47'26.68"N (or 51°33'8.253''N) to decimal
    degrees. Plain decimal numbers are passed through. Returns NaN if the
    string cannot be parsed."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return np.nan
    s = str(value).strip()
    try:
        return float(s.replace(",", "."))
    except ValueError:
        pass
    m = DMS_RE.match(s)
    if not m:
        # Degrees + decimal minutes written with a comma, e.g. 66°25,872''N
        m2 = DDM_RE.match(s)
        if not m2:
            return np.nan
        deg = float(m2["deg"])
        minutes = float(f"{m2['min']}.{m2['frac']}")
        if minutes >= 60:
            return np.nan
        dec = deg + minutes / 60
        return -dec if m2["hem"].upper() in ("S", "W") else dec
    deg = float(m["deg"])
    minutes = float(m["min"] or 0)
    seconds = float(m["sec"] or 0)
    if minutes >= 60 or seconds >= 60:
        return np.nan
    dec = deg + minutes / 60 + seconds / 3600
    return -dec if m["hem"].upper() in ("S", "W") else dec


def survey_year(dates: pd.Series) -> pd.Series:
    """OSPAR survey year: December surveys count toward the next year."""
    return dates.dt.year + (dates.dt.month == 12).astype(int)


# --------------------------------------------------------------------------
# Main cleaning function
# --------------------------------------------------------------------------
def clean_surveys(raw: pd.DataFrame):
    """Return (clean_df, item_df, catalogue, log).

    clean_df  - one row per survey: metadata, target, material totals, flags
    item_df   - the base item counts (one column per OSPAR code), same index
    catalogue - output of item_catalogue()
    log       - dict of counts describing what each step changed
    """
    log = {}
    df = raw.copy()
    log["rows_raw"] = len(df)

    # 1. Drop personal data about volunteers.
    df = df.drop(columns=[c for c in PII_COLS if c in df.columns])

    # 2. Item columns -> numbers; sentinel codes -> NaN.
    cat = item_catalogue(df.columns)
    numeric_cols = cat.loc[cat.role.isin(["base", "subcode", "pollutant", "excluded"]), "column"]
    items = df[numeric_cols].apply(pd.to_numeric, errors="coerce")
    log["non_numeric_item_cells"] = int((items.isna() & df[numeric_cols].notna()).sum().sum())
    sentinel_mask = items.isin(SENTINEL_VALUES)
    log["sentinel_cells"] = int(sentinel_mask.sum().sum())
    items = items.mask(sentinel_mask)
    log["negative_cells_after_sentinels"] = int((items < 0).sum().sum())
    items = items.mask(items < 0)

    by_code = {r.code: r.column for r in cat.itertuples()}
    base = cat[cat.role == "base"]

    # 3. Sub-code consistency. The parent should equal the sum of its
    #    children. When the children add up to more, the parent was
    #    under-filled, so we use the children's sum.
    base_counts = items[base.column].copy()
    children = cat[cat.role == "subcode"].groupby("parent_code")["column"].apply(list)
    n_fixed = pd.Series(0, index=df.index)
    for parent_code, child_cols in children.items():
        pcol = by_code.get(parent_code)
        if pcol is None:
            continue
        child_sum = items[child_cols].sum(axis=1, min_count=1)
        fix = child_sum.notna() & (child_sum > base_counts[pcol].fillna(0))
        base_counts.loc[fix, pcol] = child_sum[fix]
        n_fixed += fix.astype(int)
    log["rows_with_parent_lt_children"] = int((n_fixed > 0).sum())
    log["missing_base_item_cells"] = int(base_counts.isna().sum().sum())

    # 4. Build the survey-level table.
    out = pd.DataFrame(index=df.index)
    out["survey_id"] = pd.to_numeric(df["Survey ID"], errors="coerce").astype("Int64")
    out["beach_id"] = df["Beach ID"].str.strip()
    out["beach_name"] = df["Beach name"].str.strip()
    out["country"] = df["Country"].str.strip()
    out["region"] = df["Region"].str.strip()

    lat = pd.concat([df["100m Start N/S"].map(dms_to_decimal),
                     df["100m End N/S"].map(dms_to_decimal)], axis=1)
    lon = pd.concat([df["100m Start E/W"].map(dms_to_decimal),
                     df["100m End E/W"].map(dms_to_decimal)], axis=1)
    out["lat"] = lat.mean(axis=1)
    out["lon"] = lon.mean(axis=1)
    log["rows_unparseable_coordinates"] = int(out[["lat", "lon"]].isna().any(axis=1).sum())
    # A beach's 100 m section is fixed, so a coordinate that could not be
    # parsed in one survey is filled from the same beach's other surveys.
    for c in ["lat", "lon"]:
        out[c] = out[c].fillna(out.groupby("beach_id")[c].transform("median"))
    log["rows_missing_coordinates_after_fill"] = int(out[["lat", "lon"]].isna().any(axis=1).sum())
    out["coords_missing"] = out[["lat", "lon"]].isna().any(axis=1)   # missing-value flag

    out["survey_date"] = pd.to_datetime(df["Survey date"], format="%d/%m/%Y", errors="coerce")
    log["unparseable_dates"] = int(out["survey_date"].isna().sum())
    out["survey_year"] = survey_year(out["survey_date"])
    out["month"] = out["survey_date"].dt.month
    out["period"] = pd.to_numeric(df["Period"], errors="coerce").astype("Int64")
    # Season from the scheduled period; extra surveys (period -1) use the month.
    out["season"] = out["period"].map(PERIOD_TO_SEASON)
    out["season"] = out["season"].fillna(out["month"].map(MONTH_TO_SEASON))
    out["extra_survey"] = out["period"].eq(-1)
    # Before ~2012 most surveys are dated the 1st of a month: the real day was
    # not recorded. Flag them; for these rows only the month is reliable.
    out["date_approx"] = out["survey_date"].dt.day.eq(1)

    out["diverted"] = df["Divert from the predetermined 100 metres?"].str.strip().eq("Yes")
    remarks = df.get(REMARKS_COL, pd.Series("", index=df.index)).fillna("")
    divert_note = df["Divert specify"].fillna("")
    notes = remarks + " | " + divert_note
    # Surveys where the count was scaled up from a sub-sample or from a
    # section that was not 100 m long. These are real but less precise.
    out["extrapolated"] = notes.str.contains(
        r"recalculat|multipl|replica|transect|extrapolat", case=False, regex=True)
    out["remark_no_litter"] = remarks.str.contains("no litter", case=False)
    pellets = df.get(PELLETS_COL, pd.Series(np.nan, index=df.index)).str.strip()
    # Values are "Yes", "No", "0" and blank. "0" only appears before 2011 (an
    # unticked box: "no pellets" or "not checked"), so it is treated as blank.
    out["pellets_seen"] = pellets.map({"Yes": 1.0, "No": 0.0})
    out["pellets_missing"] = out["pellets_seen"].isna()               # missing-value flag

    # Target and composition.
    out["total_items"] = base_counts.sum(axis=1, min_count=1)
    for group in sorted(base.material_group.unique()):
        cols = base.loc[base.material_group == group, "column"]
        out[f"n_{group}"] = base_counts[cols].sum(axis=1)
    fishing_cols = base.loc[base.code.isin(FISHING_CODES), "column"]
    out["n_fishing"] = base_counts[fishing_cols].sum(axis=1)
    old_cols = base.loc[base.old_protocol_code, "column"]
    out["n_old_codes"] = base_counts[old_cols].sum(axis=1)
    out["uses_old_codes"] = out["n_old_codes"].gt(0)   # survey recorded with the pre-2010 form
    # A total of 0 is possible (Arctic beaches, beaches cleaned daily), but a
    # zero with no remark at all may be an empty form. Flag it.
    out["suspect_empty"] = out["total_items"].eq(0) & remarks.str.strip().eq("")
    log["zero_total_surveys"] = int(out["total_items"].eq(0).sum())
    log["zero_total_without_remark"] = int(out["suspect_empty"].sum())

    pol = cat[cat.role == "pollutant"]
    for r in pol.itertuples():
        out[f"pollutant_{r.code}"] = items[r.column]

    out["remarks"] = remarks          # kept for auditing only, never a feature
    out["divert_note"] = divert_note  # kept for auditing only, never a feature

    item_df = base_counts.rename(columns={r.column: f"item_{r.code}" for r in base.itertuples()})

    # 5. Duplicates.
    #  a) same beach surveyed twice on the same day
    log["duplicate_beach_date_rows"] = int(out.duplicated(["beach_id", "survey_date"]).sum())
    #  b) same beach, different date, but all ~110 item counts identical.
    #     That is almost impossible by chance, so it is a copy-pasted entry.
    #     We keep the earlier survey and drop the later copy. (Zero-litter
    #     surveys are excluded from this check: two empty beaches are legit.)
    order = out.sort_values(["beach_id", "survey_date"]).index
    out = out.loc[order]
    item_df = item_df.loc[order]
    key = item_df.copy()
    key["beach_id"] = out["beach_id"].values
    copy_dup = key.duplicated(keep="first") & out["total_items"].gt(0).values
    log["copied_duplicate_surveys_dropped"] = int(copy_dup.sum())
    out = out.loc[~copy_dup.values].reset_index(drop=True)
    item_df = item_df.loc[~copy_dup.values].reset_index(drop=True)

    # 6. One set of item names for all years: merge pre-2010 codes into the
    #    modern ones (old plastic pieces split by size) and use readable names.
    item_df, out["pieces_imputed"] = standardise_items(item_df, out, cat)
    out["n_fishing"] = item_df[fishing_columns(cat)].sum(axis=1)
    log["surveys_with_imputed_piece_sizes"] = int(out["pieces_imputed"].sum())
    log["rows_clean"] = len(out)
    return out, item_df, cat, log

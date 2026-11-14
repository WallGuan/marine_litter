"""Standardise item columns: merge pre-2010 codes into modern ones and give
every item a readable name (e.g. "Plastic: Rope [31]" -> plastic_rope)."""
import numpy as np
import pandas as pd

from .config import FISHING_CODES, MATERIAL_GROUPS

# old code -> modern code with the same meaning
OLD_TO_MODERN = {
    200: 32,  # old rope, small -> Plastic: String
    201: 31,  # old rope, large -> Plastic: Rope
    203: 25,  # old gloves -> Plastic: Gloves
    204: 62,  # old cartons -> Paper: Tetrapak (drink cartons)
    205: 84,  # old oil drums, new -> Metal: Oil (drums)
    206: 84,  # old oil drums, old -> Metal: Oil (drums)
    210: 59,  # old cloth rope -> Cloth: Other
}
OLD_PIECES = 202                 # old plastic pieces: size unknown
PIECE_SIZES = [117, 46, 47]      # modern pieces: small (0-2.5 cm), medium (2.5-50 cm), large (>50 cm)
SHARE_YEARS = (2010, 2016)       # years used to learn the size split (training years only)


def readable_name(material, name):
    """"Plastic", "Rope" -> plastic_rope ("Plastic_small" -> plastic_small, not plastic_plastic_small)."""
    group = MATERIAL_GROUPS[material]
    name = name.lower()
    if name.startswith(group + "_"):
        return name
    return f"{group}_{name}"


def piece_size_shares(item_df, surveys):
    """Share of small/medium/large plastic pieces for every survey's beach,
    learned from 2010-2016. Falls back to the region, then to all beaches."""
    cols = [f"item_{c}" for c in PIECE_SIZES]
    in_years = surveys["survey_year"].between(*SHARE_YEARS)
    modern = item_df.loc[in_years, cols]

    def to_shares(counts):
        return counts.div(counts.sum(axis=1), axis=0)

    beach = to_shares(modern.groupby(surveys.loc[in_years, "beach_id"]).sum())
    region = to_shares(modern.groupby(surveys.loc[in_years, "region"]).sum())
    overall = modern.sum() / modern.sum().sum()

    shares = beach.reindex(surveys["beach_id"]).set_axis(surveys.index)
    by_region = region.reindex(surveys["region"]).set_axis(surveys.index)
    shares = shares.fillna(by_region).fillna(overall)
    return shares


def split_whole(n, shares):
    """Split n items by the given shares into whole numbers that add up to n."""
    exact = n * np.asarray(shares)
    whole = np.floor(exact)
    left = int(round(n - whole.sum()))
    biggest_rest = np.argsort(-(exact - whole))
    whole[biggest_rest[:left]] += 1
    return whole


def standardise_items(item_df, surveys, catalogue):
    """Return (item_df with readable modern names, pieces_imputed flag)."""
    item_df = item_df.copy()
    # make sure every column we use exists (some exports may lack a few)
    needed = list(OLD_TO_MODERN) + list(OLD_TO_MODERN.values()) + [OLD_PIECES] + PIECE_SIZES
    added = []
    for code in needed:
        if f"item_{code}" not in item_df:
            item_df[f"item_{code}"] = 0
            added.append(f"item_{code}")

    # 1. old codes with a clear modern match: add them to the modern column
    for old, new in OLD_TO_MODERN.items():
        item_df[f"item_{new}"] += item_df[f"item_{old}"]

    # 2. old plastic pieces: split by the beach's own small/medium/large shares
    pieces = item_df[f"item_{OLD_PIECES}"]
    pieces_imputed = pieces > 0
    shares = piece_size_shares(item_df, surveys)
    size_cols = [f"item_{c}" for c in PIECE_SIZES]
    for i in item_df.index[pieces_imputed]:
        item_df.loc[i, size_cols] += split_whole(pieces[i], shares.loc[i])

    # 3. drop the old columns, then use readable names
    old_cols = [f"item_{c}" for c in list(OLD_TO_MODERN) + [OLD_PIECES]]
    item_df = item_df.drop(columns=old_cols)
    names = {}
    for r in catalogue[catalogue["role"] == "base"].itertuples():
        if r.material in MATERIAL_GROUPS:
            names[f"item_{r.code}"] = readable_name(r.material, r.name)
    item_df = item_df.rename(columns=names)
    item_df = item_df.drop(columns=[c for c in added if c in item_df]) # helper columns not in this export
    return item_df, pieces_imputed


def fishing_columns(catalogue):
    """Readable names of the modern fishing-related items."""
    cols = []
    for r in catalogue[catalogue["role"] == "base"].itertuples():
        if r.code in FISHING_CODES and r.material in MATERIAL_GROUPS:
            cols.append(readable_name(r.material, r.name))
    return cols

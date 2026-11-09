"""Constants describing the OSPAR beach-litter export format.

Every litter column in the export is named "<Material>: <Name> [<OSPAR code>]",
e.g. "Plastic: Bags [2]". The rules below say how each code is used when we
build the survey total. They were derived from the 2019 and 2020 exports and
are checked again in the MS2 notebook.
"""
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = REPO_ROOT / "data" / "raw"
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
FIG_DIR = REPO_ROOT / "reports" / "figures"

EXPORT_PAGE = "https://beachlitter.ospar.org/survey/export"

# Metadata columns as they appear in the export.
META_COLS = [
    "RefNo", "Beach ID", "Beach name", "Country", "Region",
    "100m Start N/S", "100m End N/S", "100m Start E/W", "100m End E/W",
    "1km Start N/S", "1km End N/S", "1km Start E/W", "1km End E/W",
    "Survey entered by", "Email", "Survey ID", "Survey date", "Period",
    "Divert from the predetermined 100 metres?", "Divert specify",
]

# Personal data about the volunteers who entered the survey. Not needed for
# the question, so it is dropped as the first cleaning step.
PII_COLS = ["Survey entered by", "Email"]

# Newer OSPAR protocols split some items into sub-codes (e.g. plastic vs EPS
# foam). In the export the parent column already contains the sum of its
# children, so adding both would double count. Child code -> parent code.
SUBCODE_PARENT = {
    610: 6, 620: 6,          # food containers: plastic / EPS
    211: 21, 212: 21,        # cups: plastic / EPS
    341: 34, 342: 34,        # fish boxes: plastic / EPS
    1171: 117, 1172: 117,    # pieces 0-2.5 cm: plastic / EPS
    461: 46, 462: 46,        # pieces 2.5-50 cm: plastic / EPS
    471: 47, 472: 47,        # pieces > 50 cm: plastic / EPS
    321: 32, 322: 32,        # string & cord / dolly rope
    331: 33, 332: 33,        # tangled string / tangled dolly rope
    981: 98, 982: 98,        # cotton buds: plastic / cardboard stick
    931: 93,                 # glass jars (sub-item of "other glass")
}

# Paraffin/wax and "other pollutants". These hold non-integer values (and a
# -99 placeholder), so they are not item counts like the rest. Kept as
# separate features and excluded from the item total.
POLLUTANT_CODES = {108, 109, 110, 111}

# "Survey: Old_*" (codes 200-210) are the OLD protocol's item codes. Until
# 2009 many countries recorded rope and plastic pieces here instead of in the
# modern codes (31, 32, 46, 117), so about a third of all items before 2010
# sit in these columns. They are real litter counts and must be in the total.
# Old code -> material group.
LEGACY_ITEM_GROUPS = {
    200: "plastic",   # rope, small
    201: "plastic",   # rope, large
    202: "plastic",   # plastic pieces
    203: "plastic",   # gloves
    204: "paper",     # cartons
    205: "metal",     # oil drums, new
    206: "metal",     # oil drums, old
    210: "cloth",     # cloth rope
}
# Human (207) and animal (208) faeces are not litter items: excluded.
LEGACY_EXCLUDED = {207, 208}
LEGACY_CODES = set(LEGACY_ITEM_GROUPS) | LEGACY_EXCLUDED

PELLETS_COL = "Survey: Pellets [998]"   # Yes/No: were plastic pellets seen
REMARKS_COL = "Survey: Remarks [999]"   # free text written after the survey

# Values that mean "missing" rather than a real count.
SENTINEL_VALUES = [-99, -999, -9999]

# Material prefix in the column name -> material group for composition
# features.
MATERIAL_GROUPS = {
    "Plastic": "plastic", "Rubber": "rubber", "Cloth": "cloth",
    "Paper": "paper", "Wood": "wood", "Metal": "metal", "Glass": "glass",
    "Pottery": "pottery", "San": "sanitary", "Med": "medical",
    "Faeces": "faeces",
}

# Items mainly from fishing and aquaculture (approximate list, based on the
# OSPAR item descriptions). Used for a "fishing share" composition feature.
FISHING_CODES = {
    26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 114, 115, 116,
    71, 80, 87, 95, 119,
    200, 201, 210,          # old-protocol rope codes
}

# OSPAR survey periods. A survey year runs from December to November, so a
# December survey belongs to the following year.
PERIOD_TO_SEASON = {1: "winter", 2: "spring", 3: "summer", 4: "autumn"}
MONTH_TO_SEASON = {
    12: "winter", 1: "winter", 2: "winter",
    3: "spring", 4: "spring", 5: "spring",
    6: "summer", 7: "summer", 8: "summer",
    9: "autumn", 10: "autumn", 11: "autumn",
}

"""Data-quality validator: surfaces dataset issues instead of silently fixing them.

Usage: uv run python -m app.validate
"""
from __future__ import annotations

import pandas as pd

from app.data import DataStore, get_store

SKU_GROUPS = {
    "Saffola Gold replenishment": {"P006", "P007"},
    "Saffola Oats cross-sell": {"P009", "P010", "P011"},
    "Livon / Set Wet personal care cross-sell": {"P012", "P013", "P014", "P015"},
}


def validate(s: DataStore) -> list[dict]:
    issues: list[dict] = []

    def add(sev, code, msg, n=None):
        issues.append({"severity": sev, "code": code, "message": msg, "count": n})

    # Referential integrity
    bad_r = set(s.history.Retailer_ID) - set(s.retailers.index)
    bad_p = set(s.history.SKU_ID) - set(s.products.index)
    bad_d = set(s.retailers.Distributor_ID) - set(s.inventory.Distributor_ID)
    if bad_r or bad_p or bad_d:
        add("ERROR", "REF_INTEGRITY", f"Unknown retailers {bad_r}, SKUs {bad_p}, distributors {bad_d}")

    # Language consistency between masters
    lang = s.retailers.Preferred_Language.compare(s.prefs.Preferred_Language) if len(s.retailers) == len(s.prefs) else None
    if lang is not None and len(lang):
        add("WARN", "LANG_MISMATCH", "Preferred_Language differs between Retailer_Master and Retailer_Preferences", len(lang))

    # Do-not-call
    dnc = s.prefs[s.prefs.Do_Not_Call_Flag.str.lower() == "yes"].index.tolist()
    add("INFO", "DNC", f"Do-not-call retailers excluded from dialling: {dnc}"
        + (" (R001 is the 'Sharma ji' of the brief's sample script)" if "R001" in dnc else ""), len(dnc))

    # Duplicate names
    dup = s.retailers.Retailer_Name[s.retailers.Retailer_Name.duplicated(keep=False)]
    add("WARN", "DUP_NAMES", f"{dup.nunique()} retailer names shared by {len(dup)} outlets; identify by contact ID, not name", len(dup))

    # Cross-sell label vs history
    hist = s.history.groupby("Retailer_ID").SKU_ID.apply(set)
    contradict = 0
    for rid, label in s.prefs.Cross_Sell_Opportunity.items():
        h = hist.get(rid, set())
        if label in SKU_GROUPS and label != "Saffola Gold replenishment" and h & SKU_GROUPS[label]:
            contradict += 1
        elif label == "Saffola Gold replenishment" and not (h & SKU_GROUPS[label]):
            contradict += 1
        elif label == "Parachute 200 ml to 500 ml trade-up" and "P002" not in h:
            contradict += 1
    add("WARN", "CROSS_SELL_LABEL", "Cross_Sell_Opportunity contradicts purchase history; label used as a hint only", contradict)

    # README claims vs actual counts
    if len(s.inventory) != 100:
        add("INFO", "README_COUNT", f"README says 100 inventory rows; found {len(s.inventory)}", len(s.inventory))
    if len(s.scenarios) != 20:
        add("INFO", "SCENARIO_COUNT", f"Brief says 20 call scenarios; found {len(s.scenarios)}", len(s.scenarios))

    # Stock status consistency
    inv = s.inventory
    bad_status = inv[((inv.Available_Stock_Units == 0) != (inv.Stock_Status.str.lower() == "out of stock"))]
    if len(bad_status):
        add("WARN", "STOCK_STATUS", "Stock_Status inconsistent with Available_Stock_Units", len(bad_status))
    add("INFO", "OOS", "Distributor-SKU pairs out of stock", int((inv.Available_Stock_Units == 0).sum()))

    # History rows referencing OOS stock
    hx = s.history.merge(s.retailers[["Distributor_ID"]], left_on="Retailer_ID", right_index=True)
    hx["stock"] = [s.available(d, k) for d, k in zip(hx.Distributor_ID, hx.SKU_ID)]
    add("INFO", "HISTORY_OOS", "Purchase-history SKUs currently out of stock at the mapped distributor", int((hx.stock == 0).sum()))

    # As-of date
    implied = (pd.to_datetime(s.history.Order_Date) + pd.to_timedelta(s.history.Days_Since_Last_Order, "D")).dt.date.unique()
    add("INFO", "AS_OF", f"Order_Date + Days_Since_Last_Order implies as-of {list(map(str, implied))}; using {s.as_of}")

    # Preferred brands never bought
    brand_hist = s.history.merge(s.products[["Brand"]], left_on="SKU_ID", right_index=True).groupby("Retailer_ID").Brand.apply(set)
    never = sum(1 for rid in s.prefs.index if set(s.retailer(rid)["Preferred_Brands_List"]) - brand_hist.get(rid, set()))
    add("INFO", "PREF_BRAND_UNBOUGHT", "Retailers whose preferred brands include ones never bought (used as cross-sell signal)", never)

    add("INFO", "UNIT_CONVERSION", "No box/case conversion supplied: agent must clarify 'boxes' in pieces")
    return issues


if __name__ == "__main__":
    for i in validate(get_store()):
        n = f" [{i['count']}]" if i["count"] is not None else ""
        print(f"{i['severity']:5} {i['code']:20}{n} {i['message']}")

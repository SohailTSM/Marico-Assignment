"""Business engines (deliverable C). Pure, deterministic and explainable.

- replenishment(): which SKUs are due, and how much to suggest
- cross_sell(): one contextual new-SKU / trade-up suggestion
- call_brief(): everything the agent needs before dialling
- call_queue(): who to call today and when (excludes do-not-call)
"""
from __future__ import annotations

import math
from datetime import datetime, time, timedelta

from app.data import DataStore

BUFFER_FRACTION = 0.25   # safety cover as a share of the retailer's purchase cycle
MIN_BUFFER_DAYS = 3
MAX_SWING = 1.5          # suggestion stays within [last/1.5, max(last,prev)*1.5] unless stock forces lower
MAX_PITCH_SKUS = 4       # keep calls short: at most 4 SKUs pitched proactively
BASKET_STRETCH = 1.3     # stop adding SKUs once basket reaches 1.3x typical order value

CROSS_SELL_LABEL_SKUS = {
    "Saffola Gold replenishment": ["P006", "P007"],
    "Saffola Oats cross-sell": ["P009", "P010", "P011"],
    "Livon / Set Wet personal care cross-sell": ["P012", "P013", "P014", "P015"],
    "Parachute 200 ml to 500 ml trade-up": ["P001"],
}


def replenishment(s: DataStore, retailer_id: str) -> dict:
    r = s.retailer(retailer_id)
    dist = r["Distributor_ID"]
    cycle = int(r["Purchase_Frequency_Days"])
    buffer = max(MIN_BUFFER_DAYS, round(cycle * BUFFER_FRACTION))
    lines = []
    for h in s.retailer_history(retailer_id).itertuples():
        p = s.product(h.SKU_ID)
        rate = h.Average_Monthly_Quantity_Units / 30.0
        est_left = max(0.0, h.Last_Order_Quantity_Units - rate * h.Days_Since_Last_Order)
        # signed cover: negative = days the SKU has probably been out of stock at the shop
        cover_days = (h.Last_Order_Quantity_Units - rate * h.Days_Since_Last_Order) / rate if rate else 999
        raw_need = rate * (cycle + buffer) - est_left
        due = cover_days < cycle  # will run out before the next expected order
        lo = max(p["MOQ_Units"], math.floor(h.Last_Order_Quantity_Units / MAX_SWING))
        hi = math.ceil(max(h.Last_Order_Quantity_Units, h.Previous_Order_Quantity_Units) * MAX_SWING)
        suggested = int(min(max(math.ceil(raw_need), lo), hi)) if due else 0
        avail = s.available(dist, h.SKU_ID)
        capped = min(suggested, avail)
        cover_txt = f"~{cover_days:.0f} days cover" if cover_days >= 0 else f"likely out for ~{-cover_days:.0f} days"
        reason = (f"est. {est_left:.0f} left ({cover_txt}) vs {cycle}-day cycle; "
                  f"avg {h.Average_Monthly_Quantity_Units}/month, last {h.Last_Order_Quantity_Units}, "
                  f"prev {h.Previous_Order_Quantity_Units}")
        if due and capped < suggested:
            reason += f"; capped to distributor stock {avail}"
        lines.append({
            "sku_id": h.SKU_ID, "name": p["Display_Name"], "brand": p["Brand"],
            "last_qty": int(h.Last_Order_Quantity_Units), "prev_qty": int(h.Previous_Order_Quantity_Units),
            "avg_monthly": int(h.Average_Monthly_Quantity_Units), "days_since": int(h.Days_Since_Last_Order),
            "est_left": round(est_left, 1), "cover_days": round(cover_days, 1), "due": due,
            "suggested_qty": capped, "unconstrained_qty": suggested,
            "stock": avail, "stock_status": s.stock_status(dist, h.SKU_ID),
            "price": int(p["Distributor_Billing_Price_INR"]), "reason": reason,
        })
    # Rank: most urgent (lowest cover) first, then by value of the suggestion
    lines.sort(key=lambda x: (not x["due"], x["cover_days"], -x["suggested_qty"] * x["price"]))

    pitch, oos_due, basket = [], [], 0
    cap = float(r["Typical_Order_Value_INR"]) * BASKET_STRETCH
    for ln in lines:
        if not ln["due"]:
            continue
        if ln["stock"] <= 0:
            ln["alternatives"] = substitutes(s, dist, ln["sku_id"])
            oos_due.append(ln)
            continue
        if len(pitch) < MAX_PITCH_SKUS and (basket < cap or not pitch):
            pitch.append(ln)
            basket += ln["suggested_qty"] * ln["price"]
    return {"lines": lines, "pitch": pitch, "oos_due": oos_due, "pitch_value": basket,
            "typical_order_value": int(r["Typical_Order_Value_INR"]), "cycle_days": cycle}


def substitutes(s: DataStore, dist: str, sku_id: str, k: int = 2) -> list[dict]:
    """In-stock alternatives for an OOS SKU: same product other pack, then same category/brand."""
    p = s.product(sku_id)
    out = []
    for cand in s.products.itertuples():
        if cand.SKU_ID == sku_id or s.available(dist, cand.SKU_ID) <= 0:
            continue
        score = (3 if cand.Product_Name == p["Product_Name"] else 0) + (2 if cand.Category == p["Category"] else 0) \
            + (1 if cand.Brand == p["Brand"] else 0)
        if score >= 2:
            out.append((score, cand.SKU_ID))
    out.sort(reverse=True)
    return [{"sku_id": k_, "name": s.product(k_)["Display_Name"], "stock": s.available(dist, k_)} for _, k_ in out[:k]]


def cross_sell(s: DataStore, retailer_id: str) -> list[dict]:
    """Rank SKUs the retailer has never bought (plus a pack trade-up). Return the best 2 (1 to pitch, 1 backup)."""
    r = s.retailer(retailer_id)
    dist = r["Distributor_ID"]
    bought = set(s.retailer_history(retailer_id).SKU_ID)
    peers = s.retailers[(s.retailers.Retailer_Segment == r["Retailer_Segment"]) &
                        (s.retailers.Retailer_ID != retailer_id)].index
    peer_hist = s.history[s.history.Retailer_ID.isin(peers)]
    penetration = peer_hist.groupby("SKU_ID").Retailer_ID.nunique() / max(1, len(peers))
    peer_median_avg = peer_hist.groupby("SKU_ID").Average_Monthly_Quantity_Units.median()
    label = r["Cross_Sell_Opportunity"]
    label_skus = CROSS_SELL_LABEL_SKUS.get(label, [])

    cands = []
    for sku in s.products.index:
        if sku in bought or s.stock_status(dist, sku) != "Available":
            continue  # never push a cross-sell on an OOS/low-stock SKU
        p = s.product(sku)
        score, why = 0.0, []
        if p["Brand"] in r["Preferred_Brands_List"]:
            score += 3; why.append(f"prefers {p['Brand']} but has never bought this")
        if sku in label_skus:
            score += 2; why.append(f"matches opportunity '{label}'")
        pen = float(penetration.get(sku, 0))
        score += 4 * pen
        why.append(f"{pen:.0%} of {r['Retailer_Segment']}-segment peers stock it")
        trial = max(int(p["MOQ_Units"]), round(float(peer_median_avg.get(sku, 4)) * 0.5))
        cands.append({"sku_id": sku, "name": p["Display_Name"], "score": round(score, 2),
                      "type": "cross-sell", "suggested_qty": min(trial, s.available(dist, sku)),
                      "price": int(p["Distributor_Billing_Price_INR"]), "why": "; ".join(why)})

    # Trade-up 200 ml -> 500 ml Parachute when 200 ml moves well and 500 ml is not bought
    if "P002" in bought and "P001" not in bought and s.stock_status(dist, "P001") == "Available":
        h = s.retailer_history(retailer_id).set_index("SKU_ID").loc["P002"]
        if h.Average_Monthly_Quantity_Units >= 6 or "trade-up" in label:
            cands = [c for c in cands if c["sku_id"] != "P001"]
            cands.append({"sku_id": "P001", "name": s.product("P001")["Display_Name"], "type": "trade-up",
                          "score": 6.0 + (2 if "trade-up" in label else 0),
                          "suggested_qty": min(max(2, round(h.Average_Monthly_Quantity_Units / 3)), s.available(dist, "P001")),
                          "price": 176, "why": f"sells {h.Average_Monthly_Quantity_Units}/month of 200 ml; 500 ml gives better value per ml"})
    cands.sort(key=lambda c: -c["score"])
    return cands[:2]


def call_brief(s: DataStore, retailer_id: str) -> dict:
    r = s.retailer(retailer_id)
    rep = replenishment(s, retailer_id)
    xs = cross_sell(s, retailer_id)
    return {
        "retailer": {k: r[k] for k in ["Retailer_ID", "Retailer_Name", "City", "State", "Preferred_Language",
                                       "Outlet_Type", "Retailer_Segment", "Distributor_ID", "Synthetic_Contact_ID",
                                       "Preferred_Calling_Window", "Preferred_Brands", "Purchase_Frequency_Days",
                                       "Typical_Order_Value_INR", "Cross_Sell_Opportunity"]},
        "do_not_call": r["Do_Not_Call"],
        "as_of": str(s.as_of),
        "replenishment": rep,
        "cross_sell": xs,
    }


def _window(w: str) -> tuple[time, time]:
    a, b = w.split("-")
    return time.fromisoformat(a), time.fromisoformat(b)


def call_queue(s: DataStore) -> list[dict]:
    """Prioritised list of who to call on the as-of day, with reasons. DNC retailers are listed but blocked."""
    rows = []
    for rid in s.retailers.index:
        r = s.retailer(rid)
        rep = replenishment(s, rid)
        due = [l for l in rep["lines"] if l["due"]]
        urgent = [l for l in due if l["cover_days"] <= 3]
        value = rep["pitch_value"]
        # urgency (share of due SKUs, weighted toward near-stockout) x value at stake
        urgency = (len(due) + len(urgent)) / max(1, len(rep["lines"]))
        score = round(urgency * math.log1p(value + float(r["Typical_Order_Value_INR"])), 3)
        start, _ = _window(r["Preferred_Calling_Window"])
        rows.append({
            "retailer_id": rid, "name": r["Retailer_Name"], "city": r["City"], "language": r["Preferred_Language"],
            "segment": r["Retailer_Segment"], "window": r["Preferred_Calling_Window"],
            "scheduled_at": datetime.combine(s.as_of, start).isoformat(timespec="minutes"),
            "due_skus": len(due), "near_stockout_skus": len(urgent), "pitch_value": value,
            "oos_due": len(rep["oos_due"]), "score": 0.0 if r["Do_Not_Call"] else score,
            "status": "BLOCKED: do-not-call" if r["Do_Not_Call"] else "QUEUED",
        })
    rows.sort(key=lambda x: (x["status"] != "QUEUED", -x["score"]))
    return rows

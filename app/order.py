"""Order state machine + call outcomes. All guardrails are enforced here, not in the prompt.

States: DRAFT -> READ_BACK -> CONFIRMED   (any edit after READ_BACK returns to DRAFT)
"""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app.data import DataStore

OUT_DIR = Path(__file__).resolve().parents[1] / "outputs"
AMBIGUOUS_UNITS = {"box", "case", "carton", "crate", "packet_of_unknown_size", "bundle", "peti", "patti"}
LARGE_ORDER_MULTIPLE = 3


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def persist(kind: str, record: dict) -> None:
    OUT_DIR.mkdir(exist_ok=True)
    with open(OUT_DIR / f"{kind}.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


UNIT_ALIASES = {"ml": "ml", "मिली": "ml", "एमएल": "ml", "l": "litre", "ltr": "litre", "litre": "litre", "liter": "litre",
                "litres": "litre", "लीटर": "litre", "g": "g", "gm": "g", "gram": "g", "ग्राम": "g", "kg": "kg", "किलो": "kg"}
SIZE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(ml|मिली|एमएल|ltr|litres|litre|liter|लीटर|l|kg|किलो|gm|gram|ग्राम|g)(?![a-z])", re.I)
BRAND_WORDS = {"Parachute": ["parachute", "पैराशूट", "பாராசூட்"], "Saffola": ["saffola", "सफोला", "சஃபோலா"],
               "Livon": ["livon", "लिवॉन"], "Set Wet": ["set wet", "setwet", "सेट वेट"], "Nihar": ["nihar", "निहार"]}


AFFIRM = re.compile(r"\b(haan|han|ha|yes|chahiye|want|need|send|give|yeah|ok|okay|theek|thik|sure|done|chalo|bhej|bhejo|de do|dedo|daal|dal do|"
                    r"add|rakh|kar do|kardo|same|wahi|vahi|confirm)\b|हाँ|हां|ठीक|भेज|डाल|रख|कर दो|चाहिए|ஆமா|சரி|ஓகே|அனுப்பு|போடு|வேணும்|வேண்டும்",
                    re.I)
NEGATE = re.compile(r"\b(nahi chahiye|nahin chahiye|mat|no thanks|don'?t|do not|not needed|zarurat nahi)\b|नहीं चाहिए|मत|"
                    r"ज़रूरत नहीं|வேண்டாம்|அவ்வளவுதான்", re.I)
GENERIC_NAME_WORDS = {"parachute", "saffola", "livon", "nihar", "wet"}


def brand_segment(said: str, brand: str) -> str | None:
    """Text from the first mention of `brand` up to the next mention of a different brand (None if not named)."""
    own = BRAND_WORDS.get(brand, [brand.lower()])
    starts = [said.find(w) for w in own if w in said]
    if not starts:
        return None
    start = min(starts)
    others = [i for b, ws in BRAND_WORDS.items() if b != brand for w in ws if (i := said.find(w, start + 1)) > start]
    return said[start:min(others)] if others else said[start:]


def ambiguous_reference(said: str, p: dict, products) -> list[str]:
    """If the retailer named p's brand without enough detail to pin one SKU, return the competing SKU names."""
    seg = brand_segment(said, p["Brand"])
    if seg is None:
        return []  # referenced from context; nothing to check against
    said = seg
    cands = products[products.Brand == p["Brand"]]
    variant_hits = [r.SKU_ID for r in cands.itertuples()
                    if any(w in said for w in re.findall(r"[a-z]+", r.Product_Name.lower())
                           if len(w) > 3 and w not in GENERIC_NAME_WORDS)]
    if variant_hits:
        cands = cands[cands.SKU_ID.isin(variant_hits)]
    sizes = sizes_in(said)
    if sizes:
        cands = cands[[next(iter(sizes_in(ps)), None) in sizes for ps in cands.Pack_Size]]
    if p["SKU_ID"] == "P006" and "gold" in said and not sizes:
        return []  # README: Saffola Gold is represented as 1-litre packs; pack size is read back aloud
    if len(cands) > 1 and p["SKU_ID"] in set(cands.SKU_ID):
        return [f"{r.Product_Name} {r.Pack_Size}" for r in cands.itertuples()]
    return []


def mentions_product(text: str, product: dict) -> bool:
    t = text.lower()
    words = [w for w in re.findall(r"[a-z]+", product["Product_Name"].lower()) if len(w) > 3]
    words += BRAND_WORDS.get(product["Brand"], [product["Brand"].lower()])
    return any(w in t for w in words)


def norm_size(num: str, unit: str) -> str:
    return f"{float(num):g} {UNIT_ALIASES.get(unit.lower(), unit.lower())}"


def sizes_in(text: str) -> set[str]:
    return {norm_size(n, u) for n, u in SIZE_RE.findall(text or "")}


def pack_litres(pack_size: str) -> float | None:
    p = pack_size.lower().replace(" ", "")
    if p.endswith("litre"):
        return float(p.removesuffix("litre"))
    if p.endswith("ml"):
        return float(p.removesuffix("ml")) / 1000
    return None


@dataclass
class CallSession:
    store: DataStore
    retailer_id: str
    call_id: str = field(default_factory=lambda: "CALL-" + uuid.uuid4().hex[:8].upper())
    started_at: str = field(default_factory=_now)
    lines: dict[str, dict] = field(default_factory=dict)  # sku -> {qty, source}
    status: str = "DRAFT"
    turn: int = 0                      # incremented on every retailer utterance
    read_back_turn: int | None = None
    identity_confirmed: bool = False
    order_record: dict | None = None
    events: list[dict] = field(default_factory=list)
    outcome: str | None = None
    language: str = ""
    ended: bool = False
    last_retailer_utterance: str = ""
    prev_retailer_utterance: str = ""
    cross_sell_nudged: bool = False
    spoken: list[str] = field(default_factory=list)  # agent replies so far (for "already suggested?" checks)
    ever_read_back: bool = False

    # ---------- helpers ----------
    @property
    def retailer(self) -> dict:
        return self.store.retailer(self.retailer_id)

    @property
    def dist(self) -> str:
        return self.retailer["Distributor_ID"]

    def _event(self, kind: str, **data) -> dict:
        ev = {"type": kind, "at": _now(), "call_id": self.call_id, "retailer_id": self.retailer_id,
              "distributor_id": self.dist, **data}
        self.events.append(ev)
        return ev

    def _invalidate_read_back(self) -> None:
        if self.status == "READ_BACK":
            self.status = "DRAFT"
        self.read_back_turn = None

    def history_qty(self, sku: str) -> int | None:
        h = self.store.retailer_history(self.retailer_id)
        row = h[h.SKU_ID == sku]
        return int(row.Last_Order_Quantity_Units.iloc[0]) if len(row) else None

    def summary(self) -> dict:
        items, total, units = [], 0, 0
        for sku, ln in self.lines.items():
            p = self.store.product(sku)
            price = int(p["Distributor_Billing_Price_INR"])
            items.append({"sku_id": sku, "product_name": p["Product_Name"], "pack_size": p["Pack_Size"],
                          "display_name": p["Display_Name"], "quantity": ln["qty"], "unit": p["Selling_Unit"],
                          "unit_price_inr": price, "line_value_inr": price * ln["qty"], "source": ln["source"]})
            total += price * ln["qty"]
            units += ln["qty"]
        return {"items": items, "total_value_inr": total, "total_units": units, "status": self.status}

    # ---------- tools (called by the LLM; every one validates) ----------
    def confirm_identity(self, is_correct_retailer: bool, note: str = "") -> dict:
        if not is_correct_retailer:
            self.outcome = "WRONG_PERSON"
            self._event("wrong_person", note=note)
            return {"ok": True, "instruction": "Apologise briefly, do NOT mention any order history, products or "
                                               "business details, and end the call politely."}
        self.identity_confirmed = True
        from app.engines import call_brief  # local import avoids cycle
        brief = call_brief(self.store, self.retailer_id)
        return {"ok": True, "call_brief": compact_brief(brief)}

    def check_stock(self, sku_id: str) -> dict:
        if sku_id not in self.store.products.index:
            return {"ok": False, "error": f"Unknown SKU {sku_id}. Use only SKUs from the catalogue."}
        p = self.store.product(sku_id)
        from app.engines import substitutes
        avail = self.store.available(self.dist, sku_id)
        res = {"ok": True, "product": p["Display_Name"], "available_units": avail,
               "stock_status": self.store.stock_status(self.dist, sku_id),
               "price_inr": int(p["Distributor_Billing_Price_INR"]), "mrp_inr": int(p["MRP_INR"])}
        if avail <= 0:
            res["in_stock_alternatives"] = substitutes(self.store, self.dist, sku_id)
        return res

    def set_item(self, sku_id: str, quantity: float, unit: str = "piece", source: str = "retailer_request") -> dict:
        if not self.identity_confirmed:
            return {"ok": False, "error": "Confirm the retailer's identity first."}
        if self.status == "CONFIRMED":
            return {"ok": False, "error": "Order already confirmed and placed; changes need a new call/human."}
        if sku_id not in self.store.products.index:
            return {"ok": False, "error": f"Unknown SKU {sku_id}. Ask the retailer to clarify the product."}
        p = self.store.product(sku_id)
        # Pack-size cross-check: if the retailer named this brand with explicit sizes, the SKU must match one
        said = self.last_retailer_utterance.lower()
        seg = brand_segment(said, p["Brand"])
        mentioned = sizes_in(seg or "")
        sku_size = next(iter(sizes_in(p["Pack_Size"])), None)
        if mentioned and sku_size and sku_size not in mentioned:
            return {"ok": False, "error": f"The retailer said {sorted(mentioned)} but {sku_id} is {p['Pack_Size']}. "
                                          f"Pick the SKU whose pack size matches what they said, or ask them."}
        # SKU ambiguity: brand named without enough variant/size detail -> clarify first
        competing = ambiguous_reference(said, p, self.store.products) if sku_id not in self.lines else []
        if competing:
            return {"ok": False, "error": f"Ambiguous: the retailer's words match several SKUs: {competing}. Ask which "
                                          f"one (variant / pack size) before adding."}
        # Consent check: an item not named now (or in their previous reply) needs an explicit acceptance/request
        if sku_id not in self.lines and not mentions_product(said, p):
            in_context = mentions_product(self.prev_retailer_utterance.lower(), p)
            if NEGATE.search(said) or not (AFFIRM.search(said) or in_context):
                return {"ok": False, "error": f"The retailer has not clearly asked for or accepted {p['Display_Name']} "
                                              f"in their last reply. Do not add it; ask them if unsure."}
        unit = (unit or "piece").lower().strip()
        if unit in AMBIGUOUS_UNITS:
            return {"ok": False, "error": f"'{unit}' has no defined conversion. Do NOT guess. Ask the retailer how many "
                                          f"pieces/packs of {p['Display_Name']} they mean."}
        qty = float(quantity)
        note = None
        if unit == "dozen":
            qty *= 12
            note = f"{quantity} dozen = {int(qty)} {p['Selling_Unit']}s; read this back."
        elif unit in ("litre", "liter", "litres", "l"):
            size = pack_litres(p["Pack_Size"])
            if not size:
                return {"ok": False, "error": f"{p['Display_Name']} is not sold by volume; ask for number of pieces."}
            packs = qty / size
            if abs(packs - round(packs)) > 1e-6:
                return {"ok": False, "error": f"{quantity} litres is not a whole number of {p['Pack_Size']} packs; clarify."}
            qty = round(packs)
            note = f"{quantity} litres = {int(qty)} x {p['Pack_Size']} packs. Confirm the pack size with the retailer."
        if qty != int(qty) or qty < 0:
            return {"ok": False, "error": "Quantity must be a whole number of selling units."}
        qty = int(qty)
        if qty == 0:
            return self.remove_item(sku_id)
        if qty < int(p["MOQ_Units"]):
            return {"ok": False, "error": f"Minimum order is {p['MOQ_Units']}."}
        avail = self.store.available(self.dist, sku_id)
        if avail <= 0:
            from app.engines import substitutes
            return {"ok": False, "error": f"{p['Display_Name']} is OUT OF STOCK at the distributor. Do not add it.",
                    "in_stock_alternatives": substitutes(self.store, self.dist, sku_id)}
        if qty > avail:
            return {"ok": False, "error": f"Only {avail} units of {p['Display_Name']} available. Tell the retailer and "
                                          f"ask whether to take {avail} now (rest on a follow-up) or revise."}
        prev = self.lines.get(sku_id, {}).get("qty")
        was_read_back = self.ever_read_back
        self.lines[sku_id] = {"qty": qty, "source": self.lines.get(sku_id, {}).get("source", source)}
        self._invalidate_read_back()
        self._event("order_line_set", sku_id=sku_id, quantity=qty, previous=prev)
        res = {"ok": True, "set": f"{p['Display_Name']} x {qty}", "previous_quantity": prev,
               "order": self.summary()}
        last = self.history_qty(sku_id)
        if last and qty > LARGE_ORDER_MULTIPLE * max(last, 3):
            res["warning"] = f"Unusually large vs last order ({last}). Double-check the quantity with the retailer."
        if note:
            res["note"] = note
        if was_read_back:
            res["instruction"] = ("Order changed after a read-back: call read_back_order now and read the FULL corrected "
                                  "order before asking for confirmation.")
        return res

    def remove_item(self, sku_id: str) -> dict:
        if self.status == "CONFIRMED":
            return {"ok": False, "error": "Order already confirmed."}
        if sku_id not in self.lines:
            return {"ok": False, "error": "That item is not in the order."}
        del self.lines[sku_id]
        self._invalidate_read_back()
        self._event("order_line_removed", sku_id=sku_id)
        res = {"ok": True, "order": self.summary()}
        if self.ever_read_back and self.lines:
            res["instruction"] = "Order changed: call read_back_order and read the FULL corrected order again."
        return res

    def read_back_order(self) -> dict:
        if not self.lines:
            return {"ok": False, "error": "The order is empty. Do not offer to place an empty order: ask once if they "
                                          "need anything; if not, close politely and end_call NO_ORDER."}
        # Deterministic nudge: one contextual cross-sell before the first read-back
        if not self.cross_sell_nudged and not any(l["source"] == "cross_sell" for l in self.lines.values()):
            self.cross_sell_nudged = True
            from app.engines import cross_sell
            cands = [c for c in cross_sell(self.store, self.retailer_id) if c["sku_id"] not in self.lines]
            said = " ".join(self.spoken).lower()
            already = any(c["name"].lower() in said for c in cands)
            if cands and not already:
                c = cands[0]
                return {"ok": False, "action_required": "cross_sell_first",
                        "instruction": f"Before reading back: unless you ALREADY suggested an extra product in this call, "
                                       f"make ONE short suggestion now: {c['name']} (suggest {c['suggested_qty']}, reason: "
                                       f"{c['why']}). Ask if they want it and STOP. Read back after they answer. If you "
                                       f"already suggested something, call read_back_order again.",
                        "candidate": c}
        self.status = "READ_BACK"
        self.ever_read_back = True
        self.read_back_turn = self.turn
        return {"ok": True, "instruction": "Read out EVERY line (product, pack size, quantity) and the total value, "
                                           "then ASK for explicit confirmation. Do not confirm in this turn.",
                "order": self.summary()}

    def register_spoken(self, reply: str) -> bool:
        """Record what the agent said. If it verbally read back the complete current order (every quantity and the
        exact total), treat that as a valid read-back even if the tool wasn't called. Returns True if so."""
        self.spoken.append(reply)
        if self.status != "DRAFT" or not self.lines:
            return False
        summ = self.summary()
        digits = re.sub(r"(?<=\d)[,\s](?=\d{3})", "", reply)
        nums = set(re.findall(r"\d+", digits))
        if str(summ["total_value_inr"]) in nums and all(str(it["quantity"]) in nums for it in summ["items"]):
            self.status = "READ_BACK"
            self.read_back_turn = self.turn
            self.ever_read_back = True
            self._event("verbal_read_back_verified", total=summ["total_value_inr"])
            return True
        return False

    def confirm_order(self, retailer_confirmation_words: str = "") -> dict:
        if self.status == "CONFIRMED":
            return {"ok": True, "already_confirmed": True, "order_id": self.order_record["order_id"]}
        if self.status != "READ_BACK" or self.read_back_turn is None:
            return {"ok": False, "error": "Read back the full order first (call read_back_order) and ask for confirmation."}
        if self.turn <= self.read_back_turn:
            return {"ok": False, "error": "You read back the order in this same turn. Wait for the retailer's explicit "
                                          "'yes' in their NEXT reply before confirming."}
        lines = [(sku, ln["qty"]) for sku, ln in self.lines.items()]
        try:
            self.store.reserve(self.dist, lines)
        except ValueError as e:
            self._invalidate_read_back()
            return {"ok": False, "error": f"Stock changed: {e}. Inform the retailer and revise."}
        r = self.retailer
        summ = self.summary()
        self.status = "CONFIRMED"
        self.order_record = {
            "order_id": "ORD-" + uuid.uuid4().hex[:8].upper(),
            "created_at": _now(), "channel": "AI_TELECALL", "call_id": self.call_id,
            "retailer_id": self.retailer_id, "retailer_name": r["Retailer_Name"], "city": r["City"],
            "distributor_id": self.dist, "language": self.language or r["Preferred_Language"],
            "lines": [{k: it[k] for k in ("sku_id", "product_name", "pack_size", "quantity", "unit",
                                          "unit_price_inr", "line_value_inr", "source")} for it in summ["items"]],
            "total_units": summ["total_units"], "total_value_inr": summ["total_value_inr"],
            "currency": "INR", "pricing_basis": "Distributor_Billing_Price_INR",
            "confirmation_status": "CONFIRMED", "confirmation_utterance": retailer_confirmation_words
            or self.last_retailer_utterance,
        }
        persist("orders", self.order_record)
        self.outcome = "ORDER_PLACED"
        self._event("order_confirmed", order_id=self.order_record["order_id"], total=summ["total_value_inr"])
        return {"ok": True, "order_id": self.order_record["order_id"], "total_value_inr": summ["total_value_inr"]}

    def schedule_callback(self, preferred_time: str, reason: str = "") -> dict:
        ev = self._event("callback", preferred_time=preferred_time, reason=reason,
                         preferred_window_on_file=self.retailer["Preferred_Calling_Window"])
        persist("callbacks", ev)
        if self.outcome != "ORDER_PLACED":
            self.outcome = "CALLBACK_SCHEDULED"
        return {"ok": True, "callback": preferred_time}

    def log_complaint(self, category: str, details: str) -> dict:
        ev = self._event("complaint", category=category, details=details,
                         ticket_id="CMP-" + uuid.uuid4().hex[:6].upper())
        persist("complaints", ev)
        return {"ok": True, "ticket_id": ev["ticket_id"],
                "instruction": "Share the ticket id, say a human from the distributor team will resolve it. "
                               "Do not promise refunds/credits."}

    def escalate_to_human(self, reason: str, urgency: str = "normal") -> dict:
        ev = self._event("escalation", reason=reason, urgency=urgency)
        persist("escalations", ev)
        if self.outcome not in ("ORDER_PLACED",):
            self.outcome = "ESCALATED"
        return {"ok": True, "instruction": "Tell the retailer a sales representative will call back; do not obstruct."}

    def set_do_not_call(self, reason: str = "") -> dict:
        ev = self._event("do_not_call", reason=reason)
        persist("do_not_call", ev)
        self.outcome = "DO_NOT_CALL"
        return {"ok": True, "instruction": "Confirm they will not be called again, apologise for the disturbance, end."}

    def record_market_insight(self, insight: str, competitor: str = "") -> dict:
        ev = self._event("market_insight", insight=insight, competitor=competitor)
        persist("insights", ev)
        return {"ok": True}

    def end_call(self, outcome: str, summary: str = "") -> dict:
        self.ended = True
        if not self.outcome or (self.outcome == "NO_ORDER" and outcome):
            self.outcome = outcome
        if self.status != "CONFIRMED" and self.lines:
            self._event("order_abandoned", unconfirmed_lines=self.summary()["items"])
        rec = {"call_id": self.call_id, "retailer_id": self.retailer_id, "distributor_id": self.dist,
               "started_at": self.started_at, "ended_at": _now(), "outcome": self.outcome or outcome,
               "order_id": (self.order_record or {}).get("order_id"), "turns": self.turn,
               "language": self.language, "summary": summary,
               "events": [e["type"] for e in self.events]}
        persist("calls", rec)
        return {"ok": True, "instruction": "Say a short goodbye only."}

    def snapshot(self) -> dict:
        return {"call_id": self.call_id, "retailer_id": self.retailer_id, "status": self.status,
                "identity_confirmed": self.identity_confirmed, "order": self.summary(),
                "order_record": self.order_record, "events": self.events, "outcome": self.outcome,
                "ended": self.ended, "turn": self.turn}


def compact_brief(b: dict) -> dict:
    """Trim the call brief to what the LLM needs (keeps the prompt small and focused)."""
    rep = b["replenishment"]
    return {
        "retailer": b["retailer"],
        "recommended_replenishment": [
            {k: l[k] for k in ("sku_id", "name", "last_qty", "prev_qty", "avg_monthly", "suggested_qty",
                               "stock", "stock_status", "price", "reason")} for l in rep["pitch"]],
        "due_but_out_of_stock": [{"sku_id": l["sku_id"], "name": l["name"], "last_qty": l["last_qty"],
                                  "alternatives": l.get("alternatives", [])} for l in rep["oos_due"]],
        "other_regular_items": [{"sku_id": l["sku_id"], "name": l["name"], "last_qty": l["last_qty"],
                                 "stock_status": l["stock_status"]}
                                for l in rep["lines"] if l not in rep["pitch"] and l not in rep["oos_due"]],
        "cross_sell_candidates": b["cross_sell"],
        "typical_order_value_inr": rep["typical_order_value"],
    }

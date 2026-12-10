"""Data layer: loads the synthetic workbook into an in-memory store.

Master data (retailers, products, history, preferences) is read-only.
Distributor stock is mutable: confirmed orders reserve stock from the shared
distributor pool.
"""
from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

load_dotenv()
ROOT = Path(__file__).resolve().parents[1]


@dataclass
class DataStore:
    retailers: pd.DataFrame
    products: pd.DataFrame
    history: pd.DataFrame
    inventory: pd.DataFrame
    prefs: pd.DataFrame
    scenarios: pd.DataFrame
    as_of: date
    stock: dict[tuple[str, str], int] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def clone(self) -> "DataStore":
        """Share read-only master data, copy the mutable stock (used for isolated test runs)."""
        return DataStore(self.retailers, self.products, self.history, self.inventory, self.prefs,
                         self.scenarios, self.as_of, dict(self.stock))

    # ---------- lookups ----------
    def retailer(self, retailer_id: str) -> dict:
        r = self.retailers.loc[retailer_id].to_dict()
        p = self.prefs.loc[retailer_id].to_dict()
        r.update({k: v for k, v in p.items() if k != "Preferred_Language"})
        r["Retailer_ID"] = retailer_id
        r["Preferred_Brands_List"] = [b.strip() for b in str(p["Preferred_Brands"]).split(",") if b.strip()]
        r["Do_Not_Call"] = str(p["Do_Not_Call_Flag"]).strip().lower() == "yes"
        return r

    def retailer_by_contact(self, contact_id: str) -> str | None:
        m = self.retailers.index[self.retailers["Synthetic_Contact_ID"] == contact_id]
        return m[0] if len(m) else None

    def product(self, sku_id: str) -> dict:
        d = self.products.loc[sku_id].to_dict()
        d["SKU_ID"] = sku_id
        d["Display_Name"] = f"{d['Product_Name']} {d['Pack_Size']}"
        return d

    def retailer_history(self, retailer_id: str) -> pd.DataFrame:
        return self.history[self.history["Retailer_ID"] == retailer_id]

    # ---------- stock ----------
    def available(self, distributor_id: str, sku_id: str) -> int:
        return self.stock.get((distributor_id, sku_id), 0)

    def stock_status(self, distributor_id: str, sku_id: str) -> str:
        q = self.available(distributor_id, sku_id)
        if q <= 0:
            return "Out of stock"
        return "Low stock" if q <= 15 else "Available"  # thresholds implied by the data (PLAN F11)

    def reserve(self, distributor_id: str, lines: list[tuple[str, int]]) -> None:
        """Atomically decrement stock for a confirmed order; raises if any line exceeds stock."""
        with self._lock:
            for sku, q in lines:
                if q > self.available(distributor_id, sku):
                    raise ValueError(f"Insufficient stock for {sku}: {self.available(distributor_id, sku)} left")
            for sku, q in lines:
                self.stock[(distributor_id, sku)] -= q


def load(path: str | Path | None = None) -> DataStore:
    path = Path(path or ROOT / os.getenv("DATA_FILE", "Marico_Synthetic_Data.xlsx"))
    sheets = pd.read_excel(path, sheet_name=None)
    strip = lambda df: df.apply(lambda s: s.str.strip() if s.dtype == object or str(s.dtype) == "str" else s)
    retailers = strip(sheets["Retailer_Master"]).set_index("Retailer_ID", drop=False)
    products = strip(sheets["Product_Master"]).set_index("SKU_ID", drop=False)
    history = strip(sheets["Purchase_History"])
    inventory = strip(sheets["Distributor_Inventory"])
    prefs = strip(sheets["Retailer_Preferences"]).set_index("Retailer_ID", drop=False)
    scenarios = strip(sheets["Call_Scenarios"])
    as_of = date.fromisoformat(os.getenv("AS_OF_DATE", "2026-11-20"))
    stock = {(r.Distributor_ID, r.SKU_ID): int(r.Available_Stock_Units) for r in inventory.itertuples()}
    return DataStore(retailers, products, history, inventory, prefs, scenarios, as_of, stock)


@lru_cache(maxsize=1)
def get_store() -> DataStore:
    return load()

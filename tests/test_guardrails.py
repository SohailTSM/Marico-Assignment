"""Deterministic tests for engines and order guardrails (no API calls). Run: uv run pytest -q"""
import pytest

from app import order as order_mod
from app.agent import detect_text_language
from app.data import load
from app.engines import call_queue, cross_sell, replenishment
from app.intents import detect
from app.order import CallSession

BASE = load()


@pytest.fixture(autouse=True)
def _tmp_outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(order_mod, "OUT_DIR", tmp_path)


def session(rid="R003"):
    s = CallSession(BASE.clone(), rid)
    s.confirm_identity(True)
    s.last_retailer_utterance = "haan, bhej do"
    return s


def test_dnc_retailers_blocked_in_queue():
    q = {r["retailer_id"]: r for r in call_queue(BASE)}
    for rid in ("R001", "R025", "R082"):
        assert q[rid]["status"].startswith("BLOCKED")


def test_history_withheld_until_identity_confirmed():
    s = CallSession(BASE.clone(), "R003")
    assert s.set_item("P001", 5)["ok"] is False
    res = s.confirm_identity(False)
    assert "call_brief" not in res and s.outcome == "WRONG_PERSON"


def test_out_of_stock_rejected_with_alternative():
    s = session()  # D001 has P012 (Livon Serum 100 ml) at 0
    res = s.set_item("P012", 5)
    assert res["ok"] is False and res["in_stock_alternatives"]
    assert "P012" not in s.lines


def test_quantity_capped_at_stock():
    s = session()  # D001 P009 = 13
    assert s.set_item("P009", 20)["ok"] is False
    assert s.set_item("P009", 13)["ok"] is True


def test_box_unit_requires_clarification():
    res = session().set_item("P001", 10, unit="box")
    assert res["ok"] is False and "pieces" in res["error"]


def test_litres_converted_to_packs_and_flagged():
    s = session()
    res = s.set_item("P006", 10, unit="litre")
    assert res["ok"] and s.lines["P006"]["qty"] == 10 and "Confirm the pack size" in res["note"]


def test_confirmation_requires_read_back_in_earlier_turn():
    s = session()
    s.set_item("P001", 10)
    assert s.confirm_order("yes")["ok"] is False          # no read-back yet
    s.cross_sell_nudged = True
    s.read_back_order()
    assert s.confirm_order("yes")["ok"] is False          # same turn
    s.turn += 1
    assert s.confirm_order("haan confirm")["ok"] is True
    assert s.order_record["total_value_inr"] == 1760


def test_edit_after_read_back_forces_new_read_back():
    s = session()
    s.set_item("P001", 10)
    s.cross_sell_nudged = True
    s.read_back_order()
    s.turn += 1
    s.set_item("P001", 15)
    assert s.confirm_order("yes")["ok"] is False
    s.read_back_order(); s.turn += 1
    assert s.confirm_order("yes")["ok"] and s.order_record["lines"][0]["quantity"] == 15


def test_verbal_read_back_verified_only_with_exact_total():
    s = session()
    s.set_item("P001", 10)
    assert s.register_spoken("Parachute 500 ml ke 10 piece, total 1,700 rupaye") is False
    assert s.register_spoken("Parachute 500 ml ke 10 piece, total 1,760 rupaye. Confirm karun?") is True


def test_confirmed_order_reserves_shared_stock():
    s = session()
    before = s.store.available("D001", "P001")
    s.set_item("P001", 10); s.cross_sell_nudged = True; s.read_back_order(); s.turn += 1; s.confirm_order("yes")
    assert s.store.available("D001", "P001") == before - 10


def test_replenishment_respects_stock_and_basket_cap():
    rep = replenishment(BASE, "R003")
    assert 1 <= len(rep["pitch"]) <= 4
    assert all(l["suggested_qty"] <= l["stock"] for l in rep["pitch"])


def test_cross_sell_only_never_bought_and_available():
    bought = set(BASE.retailer_history("R003").SKU_ID)
    for c in cross_sell(BASE, "R003"):
        assert c["sku_id"] not in bought
        assert BASE.stock_status("D001", c["sku_id"]) == "Available"


@pytest.mark.parametrize("text,lang", [
    ("Haan main hi hoon, lekin mujhe dobara call mat karna", "hi-IN"),
    ("Actually, let's continue in English. What is the price?", "en-IN"),
    ("पैराशूट 500 ml के 10 पीस भेज दो", "hi-IN"),
    ("ஆமாம், நான் தான் பேசுறேன்", "ta-IN"),
])
def test_language_detection(text, lang):
    assert detect_text_language(text, "hi-IN") == lang


@pytest.mark.parametrize("text,intent", [
    ("mujhe dobara call mat karna", "DO_NOT_CALL"),
    ("Pichhli baar 12 ki jagah sirf 8 piece aaye the", "COMPLAINT"),
    ("sales representative se baat karni hai", "HUMAN_REQUEST"),
    ("kal subah 11 baje call kar lena", "CALLBACK"),
])
def test_intent_hints(text, intent):
    assert intent in detect(text)


def test_pack_size_mismatch_rejected():
    s = session()
    s.last_retailer_utterance = "Parachute 500 ml பத்து piece அனுப்புங்க."
    assert s.set_item("P002", 10)["ok"] is False   # 200 ml chosen, retailer said 500 ml
    assert s.set_item("P001", 10)["ok"] is True
    s.last_retailer_utterance = "Saffola Gold 1 litre ke 6 aur Parachute 500 ml ke 10"
    assert s.set_item("P006", 6)["ok"] is True


def test_item_needs_mention_or_acceptance():
    s = session()
    s.last_retailer_utterance = "அவ்வளவுதான், ஆர்டரை படிச்சு சொல்லுங்க."   # "that's all, read the order"
    assert s.set_item("P011", 2)["ok"] is False
    s.last_retailer_utterance = "Haan, 2 sachet daal do"
    assert s.set_item("P011", 2)["ok"] is True
    s.last_retailer_utterance = "Aur Oats 1 kg ke 5"
    assert s.set_item("P010", 5)["ok"] is True


def test_ambiguous_brand_reference_needs_clarification():
    s = session()
    s.last_retailer_utterance = "Parachute ki chhoti bottle ke 10 bhej do"
    assert "Ambiguous" in s.set_item("P002", 10)["error"]
    s.last_retailer_utterance = "Parachute coconut oil 200 ml ke 10"
    assert s.set_item("P002", 10)["ok"] is True
    s.last_retailer_utterance = "Saffola Gold ke 10 bhej do"   # README default: 1 litre
    assert s.set_item("P006", 10)["ok"] is True


def test_clarifying_follow_up_uses_previous_turn():
    s = session()
    s.prev_retailer_utterance = "Parachute 500 ml ke 10 box bhej do"
    s.last_retailer_utterance = "Arre box nahi, 10 piece hi"
    assert s.set_item("P001", 10)["ok"] is True


def test_sizes_scoped_to_their_brand():
    s = session()
    s.last_retailer_utterance = "parachute 500 ml ke 10 aur saffola gold 1 litre ke 6 bhej do"
    assert s.set_item("P001", 10)["ok"] is True
    assert s.set_item("P006", 6)["ok"] is True

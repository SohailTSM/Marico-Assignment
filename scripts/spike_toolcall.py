"""Spike: is Sarvam function calling reliable enough to drive order state?

Runs a minimal agent loop with 3 toy tools over scripted retailer turns in Hindi and English,
then prints which tool calls were made, so we can judge reliability and latency.
Usage: uv run python scripts/spike_toolcall.py [model]
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.sarvam_client import chat  # noqa: E402

MODEL = sys.argv[1] if len(sys.argv) > 1 else None

CATALOG = {"P001": "Parachute Coconut Oil 500 ml", "P002": "Parachute Coconut Oil 200 ml",
           "P006": "Saffola Gold 1 litre", "P007": "Saffola Gold 5 litre"}
STOCK = {"P001": 134, "P002": 91, "P006": 40, "P007": 0}

TOOLS = [
    {"type": "function", "function": {
        "name": "add_or_update_item",
        "description": "Add a SKU to the order or set its quantity (replaces previous quantity). Quantity is in pieces/packs.",
        "parameters": {"type": "object", "properties": {
            "sku_id": {"type": "string", "enum": list(CATALOG)},
            "quantity": {"type": "integer", "minimum": 1}},
            "required": ["sku_id", "quantity"]}}},
    {"type": "function", "function": {
        "name": "read_back_order",
        "description": "Get the current order summary to read back to the retailer before confirmation.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "confirm_order",
        "description": "Finalize the order. Only call after reading back the order AND the retailer explicitly says yes.",
        "parameters": {"type": "object", "properties": {}}}},
]

SYSTEM = (
    "You are a Marico sales telecaller on a phone call with retailer Gupta ji. Keep replies to 1-2 short sentences, "
    "spoken style. Reply in the same language the retailer last used (Hindi in Devanagari, or English). "
    f"Catalog: {json.dumps(CATALOG)}. Distributor stock: {json.dumps(STOCK)}. Never add an item with 0 stock "
    "or above stock. Use tools to change the order; never claim an order change without calling the tool."
)

SCRIPT = [
    "हाँ बोलिए, पैराशूट 500 ml के 10 पीस भेज दो।",
    "अच्छा 10 नहीं, 15 कर दो। और Saffola Gold 5 litre के 2 भी।",
    "Ok then give 10 of the 1 litre Saffola Gold instead.",
    "Yes, that's all. Please read it out.",
    "Yes confirm.",
]


def run_tool(name, args, state):
    if name == "add_or_update_item":
        sku, q = args.get("sku_id"), int(args.get("quantity", 0))
        if sku not in CATALOG:
            return {"ok": False, "error": "unknown sku"}
        if q > STOCK[sku]:
            return {"ok": False, "error": f"only {STOCK[sku]} in stock"}
        state["items"][sku] = q
        state["read_back"] = False
        return {"ok": True, "items": state["items"]}
    if name == "read_back_order":
        state["read_back"] = True
        return {"items": {CATALOG[k]: v for k, v in state["items"].items()}}
    if name == "confirm_order":
        if not state["read_back"]:
            return {"ok": False, "error": "read back the order first"}
        state["confirmed"] = True
        return {"ok": True, "order_id": "ORD-TEST-1"}
    return {"error": "unknown tool"}


def main():
    state = {"items": {}, "read_back": False, "confirmed": False}
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "assistant", "content": "नमस्ते गुप्ता जी, मैं Marico से बोल रहा हूँ। क्या आज ऑर्डर लेना है?"}]
    for turn in SCRIPT:
        print(f"\nRETAILER: {turn}")
        messages.append({"role": "user", "content": turn})
        for _ in range(5):
            t0 = time.time()
            msg = chat(messages, tools=TOOLS, model=MODEL)
            dt = time.time() - t0
            calls = msg.get("tool_calls") or []
            messages.append({k: v for k, v in msg.items() if k in ("role", "content", "tool_calls") and v is not None})
            if not calls:
                print(f"AGENT ({dt:.1f}s): {msg.get('content')}")
                break
            for c in calls:
                args = json.loads(c["function"].get("arguments") or "{}")
                res = run_tool(c["function"]["name"], args, state)
                print(f"  TOOL ({dt:.1f}s) {c['function']['name']}({args}) -> {res}")
                messages.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(res, ensure_ascii=False)})
    print("\nFINAL STATE:", state)
    ok = state["confirmed"] and state["items"] == {"P001": 15, "P006": 10}
    print("SPIKE RESULT:", "PASS" if ok else "CHECK MANUALLY")


if __name__ == "__main__":
    main()

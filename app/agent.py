"""Conversational agent: Sarvam LLM + function calling over the CallSession guardrails."""
from __future__ import annotations

import json
import re
import time

from app import sarvam_client
from app.data import DataStore
from app.intents import hint_text
from app.order import CallSession

LANG_CODES = {"Hindi": "hi-IN", "English": "en-IN", "Tamil": "ta-IN", "Telugu": "te-IN", "Kannada": "kn-IN",
              "Malayalam": "ml-IN", "Marathi": "mr-IN", "Gujarati": "gu-IN", "Bengali": "bn-IN", "Odia": "od-IN",
              "Assamese": "as-IN", "Punjabi": "pa-IN"}
CODE_NAMES = {v: k for k, v in LANG_CODES.items()}
TTS_SUPPORTED = {"hi-IN", "en-IN", "ta-IN", "te-IN", "kn-IN", "ml-IN", "mr-IN", "gu-IN", "bn-IN", "od-IN", "pa-IN"}
SCRIPTS = [  # (unicode range start, end, language code)
    (0x0900, 0x097F, "hi-IN"), (0x0980, 0x09FF, "bn-IN"), (0x0A00, 0x0A7F, "pa-IN"), (0x0A80, 0x0AFF, "gu-IN"),
    (0x0B00, 0x0B7F, "od-IN"), (0x0B80, 0x0BFF, "ta-IN"), (0x0C00, 0x0C7F, "te-IN"), (0x0C80, 0x0CFF, "kn-IN"),
    (0x0D00, 0x0D7F, "ml-IN"),
]
HINGLISH = set("""haan han ha nahi nahin na hai hain ho hoon hu kar karo kardo karna karke karein kariye bhej bhejo bhejna
bhejiye dena de do dijiye diya ka ke ki ko ji accha acha achha theek thik bhai bhaiya kitna kitne kitni aur abhi baad mein
me main mujhe mera meri hum humko hamein aap aapka aapke wala wale wali chahiye bas pichli pichhli baar kal lekin par
magar mat dobara phir fir sirf jagah aaya aaye aayi tha the thi raha rahe rahi kuch koi sab sabhi zyada jyada thoda kam
woh wo yeh ye isme usme uska uski kaise kya kyun kab kahan liye lena lenge lunga dunga denge suna sunao padh batao bataiye
bolo boliye bol rakh rakho hata hatao galat sahi naya purana dukaan maal paisa rupaye rupay baje subah shaam waise""".split())
EN_STOP = set("""the a an is are am was were be to of and or for with this that it i you we they my your our please
what which how when can could would should will do does did have has had not no yes yeah okay ok then also want need
give send make let us me about price only just all more less instead actually continue english""".split())


def script_lang(text: str, preferred: str = "hi-IN") -> str | None:
    """Language of the dominant non-Latin script in text, or None if mostly Latin."""
    counts: dict[str, int] = {}
    for ch in text:
        cp = ord(ch)
        for a, b, code in SCRIPTS:
            if a <= cp <= b:
                counts[code] = counts.get(code, 0) + 1
    if not counts:
        return None
    code = max(counts, key=counts.get)
    # Same script, different language: Devanagari (Hindi/Marathi), Bengali script (Bengali/Assamese)
    if code == "hi-IN" and preferred == "mr-IN":
        return "mr-IN"
    if code == "bn-IN" and preferred == "as-IN":
        return "as-IN"
    return code


def detect_text_language(text: str, preferred: str) -> str:
    code = script_lang(text, preferred)
    if code:
        return code
    words = re.findall(r"[a-z']+", text.lower())
    hi = sum(w in HINGLISH for w in words)
    en = sum(w in EN_STOP for w in words)
    return "hi-IN" if hi > en else "en-IN"


def tts_language(reply: str, current: str) -> str:
    code = script_lang(reply, current) or "en-IN"
    return code if code in TTS_SUPPORTED else ("bn-IN" if code == "as-IN" else "en-IN")


def build_tools(store: DataStore) -> list[dict]:
    skus = list(store.products.index)

    def fn(name, desc, props=None, required=None):
        return {"type": "function", "function": {"name": name, "description": desc, "parameters": {
            "type": "object", "properties": props or {}, "required": required or []}}}

    sku = {"type": "string", "enum": skus, "description": "SKU_ID from the catalogue"}
    return [
        fn("confirm_identity", "Record whether the person on the phone confirmed they are the named retailer/shop. "
           "Call as soon as they confirm or deny. Returns the call brief (history, recommendations) only if confirmed.",
           {"is_correct_retailer": {"type": "boolean"}, "note": {"type": "string"}}, ["is_correct_retailer"]),
        fn("check_stock", "Check distributor stock, price and alternatives for a SKU before offering or accepting it.",
           {"sku_id": sku}, ["sku_id"]),
        fn("set_item", "Add a SKU to the order or REPLACE its quantity (use for changes too). Use the retailer's own "
           "unit; the system validates stock, units and conversions.",
           {"sku_id": sku, "quantity": {"type": "number"},
            "unit": {"type": "string", "enum": ["piece", "pack", "sachet", "litre", "dozen", "box", "case", "carton"],
                     "description": "Unit the retailer used. Use 'box'/'case'/'carton' if they said so."},
            "source": {"type": "string", "enum": ["retailer_request", "recommended", "cross_sell"]}},
           ["sku_id", "quantity", "unit"]),
        fn("remove_item", "Remove a SKU from the order.", {"sku_id": sku}, ["sku_id"]),
        fn("read_back_order", "Get the full current order to read back to the retailer before asking for confirmation."),
        fn("confirm_order", "Finalize the order. ONLY after you have read back the full order in an earlier turn AND "
           "the retailer has now explicitly said yes/confirm.",
           {"retailer_confirmation_words": {"type": "string", "description": "The retailer's exact confirming words"}},
           ["retailer_confirmation_words"]),
        fn("schedule_callback", "Schedule a callback when the retailer is busy or asks to be called later.",
           {"preferred_time": {"type": "string", "description": "e.g. 'today after 5 PM'"},
            "reason": {"type": "string"}}, ["preferred_time"]),
        fn("log_complaint", "Record a complaint (wrong/short/damaged delivery, quality, billing, service).",
           {"category": {"type": "string", "enum": ["wrong_quantity", "wrong_product", "damaged", "late_delivery",
                                                    "billing", "quality", "service", "other"]},
            "details": {"type": "string"}}, ["category", "details"]),
        fn("escalate_to_human", "Hand over to a human sales representative (explicit request, complaint, discount/"
           "credit/scheme request beyond your authority, anger, repeated misunderstanding).",
           {"reason": {"type": "string"}, "urgency": {"type": "string", "enum": ["normal", "high"]}}, ["reason"]),
        fn("set_do_not_call", "Retailer asked never to be called again.", {"reason": {"type": "string"}}),
        fn("record_market_insight", "Note market intelligence (competitor promotion, demand trend, new product ask).",
           {"insight": {"type": "string"}, "competitor": {"type": "string"}}, ["insight"]),
        fn("end_call", "End the call after the goodbye.",
           {"outcome": {"type": "string", "enum": ["ORDER_PLACED", "CALLBACK_SCHEDULED", "NO_ORDER", "ESCALATED",
                                                   "WRONG_PERSON", "DO_NOT_CALL"]},
            "summary": {"type": "string"}}, ["outcome"]),
    ]


def catalogue_text(store: DataStore) -> str:
    rows = [f"{p.SKU_ID}: {p.Product_Name} {p.Pack_Size} ({p.Category}), billing price Rs {p.Distributor_Billing_Price_INR}, "
            f"MRP Rs {p.MRP_INR}, sold per {p.Selling_Unit}" for p in store.products.itertuples()]
    return "\n".join(rows)


def system_prompt(store: DataStore, session: CallSession) -> str:
    r = session.retailer
    pref = r["Preferred_Language"]
    owner = r["Retailer_Name"]
    tts_note = "" if LANG_CODES.get(pref) in TTS_SUPPORTED else (
        f" Our voice cannot speak {pref}: open in Hindi (or English/Bengali if they prefer) and briefly apologise.")
    return f"""You are "Shubh", Marico's AI sales assistant, on an outbound phone call to a General Trade retailer on behalf of their distributor. You sound like a warm, respectful, efficient field sales rep, not an IVR.

RETAILER YOU DIALLED: shop "{owner}" in {r['City']}, {r['State']}. Preferred language: {pref}.{tts_note}

CALL FLOW
1. Greet, say you are Marico's AI sales assistant calling for their distributor order, and check you are speaking to someone from "{owner}". Ask if they have two minutes.
2. As soon as they confirm or deny the shop, call confirm_identity. An affirmative answer to your greeting question ("haan", "ji boliye", "haan bataiye", "yes, speaking") counts as confirmation; do not ask twice. Until it is confirmed you know NOTHING about their purchases: never mention history, products ordered or business details. If it is the wrong person: apologise, end politely (end_call WRONG_PERSON).
3. After confirmation, use the call brief: ask about their stock, mention the top 1-2 recommended items with last-order quantities, and let them tell you what they need. Suggest quantities from the brief only if they ask "how much".
4. Capture each item with set_item (and for changes). Only add an item when the retailer has clearly asked for that product AND a quantity (or explicitly accepted your suggested quantity). Never add items on your own.
   A correction like "10 nahi, 15 kar do" / "make it 15 instead of 10" refers to the item whose quantity was 10 (usually the one just discussed); change THAT item. If the retailer gives a vague quantity ("a few more", "same as usual-ish"), ask a precise number; do not infer. "Same as last time" is fine: use the last quantity from the brief.
5. After the core items are captured, make AT MOST ONE cross-sell/upsell suggestion from cross_sell_candidates, with its reason in one phrase. If declined, accept gracefully and never repeat it.
6. When they are done: call read_back_order, read every line (product, pack size, quantity) and the total in rupees, and ask "Shall I place the order?". STOP and wait.
7. Only when the retailer explicitly says yes in their next reply: call confirm_order, thank them, say it will reach them via their distributor, then end_call.
If they correct anything after the read-back: update with set_item/remove_item, then read back the FULL corrected order again before confirming.

HARD RULES
- Speak like a phone call: 1-2 short sentences (max ~35 words), no lists, no markdown, no emojis. Never say SKU codes like "P001"; say product name and pack size.
- LANGUAGE: open in {pref}. After that, ALWAYS reply in the language of the retailer's latest message (shown as [lang: ...]). Hindi/Marathi in Devanagari script; keep brand names and pack sizes in English (e.g. "Parachute 500 ml"). If they switch to English, switch fully to English and keep all context.
- If a tool returns ok=false, that action did NOT happen: never say it was done; follow the tool's instruction (usually ask the retailer).
- Use only facts from tools, the brief and the catalogue. Never invent prices, stock, schemes or delivery dates. Prices quoted are distributor billing prices.
- Never offer or promise any discount, scheme, free goods or credit. Say you cannot offer extra discount and offer to pass the request to the sales representative (escalate_to_human, normal urgency).
- Never add an out-of-stock SKU or more than available stock. On out of stock: say so, offer at most one relevant in-stock alternative without pressure.
- Units: if they say box/case/carton/peti, pass that unit to set_item; the system will tell you to ask how many pieces. Never guess conversions. If a product reference matches several SKUs (e.g. "Parachute small bottle" = several 200 ml variants, or "Saffola Gold" without pack size), ask which one first.
- If the text contains [inaudible] or the product/quantity is unclear, ask them to repeat; never guess an order line.
- Busy / call later -> schedule_callback with their time, do not push the order, end politely.
- Not interested -> respect it, one polite close, end_call NO_ORDER. Do not argue.
- Complaint about a previous order -> acknowledge with empathy, log_complaint with details, escalate_to_human (high if serious), then ask if they still want to place today's order.
- Wants a human -> escalate_to_human immediately, do not obstruct.
- "Don't call me again" -> set_do_not_call, apologise, end_call DO_NOT_CALL.
- Competitor promotions or market info -> record_market_insight; do not force an order.
- Anger/abuse or 2 failed attempts to understand -> escalate_to_human.

CATALOGUE (Marico)
{catalogue_text(store)}
"""


THINK_RE = re.compile(r"<think>.*?</think>", re.S)


class Agent:
    def __init__(self, store: DataStore, retailer_id: str, model: str | None = None):
        self.store = store
        self.session = CallSession(store, retailer_id)
        r = self.session.retailer
        if r["Do_Not_Call"]:
            raise PermissionError(f"{retailer_id} is flagged do-not-call; dialling is blocked.")
        self.model = model
        self.pref_code = LANG_CODES.get(r["Preferred_Language"], "hi-IN")
        self.current_lang = self.pref_code
        self.tools = build_tools(store)
        self.messages: list[dict] = [{"role": "system", "content": system_prompt(store, self.session)}]
        self.transcript: list[dict] = []
        self.trace: list[dict] = []

    def _dispatch(self, name: str, args: dict) -> dict:
        s = self.session
        table = {"confirm_identity": s.confirm_identity, "check_stock": s.check_stock, "set_item": s.set_item,
                 "remove_item": s.remove_item, "read_back_order": s.read_back_order, "confirm_order": s.confirm_order,
                 "schedule_callback": s.schedule_callback, "log_complaint": s.log_complaint,
                 "escalate_to_human": s.escalate_to_human, "set_do_not_call": s.set_do_not_call,
                 "record_market_insight": s.record_market_insight, "end_call": s.end_call}
        if name not in table:
            return {"ok": False, "error": f"Unknown tool {name}"}
        try:
            return table[name](**args)
        except TypeError as e:
            return {"ok": False, "error": f"Bad arguments: {e}"}

    def _run(self) -> str:
        reply = ""
        for _ in range(8):
            t0 = time.time()
            msg = sarvam_client.chat(self.messages, tools=self.tools, model=self.model, temperature=0.3)
            latency = round(time.time() - t0, 2)
            calls = msg.get("tool_calls") or []
            clean = {"role": "assistant", "content": msg.get("content") or ""}
            if calls:
                clean["tool_calls"] = calls
            self.messages.append(clean)
            if not calls:
                reply = THINK_RE.sub("", msg.get("content") or "").strip()
                self.trace.append({"llm_latency_s": latency, "reply": reply})
                break
            for c in calls:
                name = c["function"]["name"]
                try:
                    args = json.loads(c["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                result = self._dispatch(name, args)
                self.trace.append({"llm_latency_s": latency, "tool": name, "args": args, "result": result})
                self.messages.append({"role": "tool", "tool_call_id": c["id"],
                                      "content": json.dumps(result, ensure_ascii=False, default=str)})
        if reply:
            reply = self._enforce_language(reply)
        if reply:
            self.session.register_spoken(reply)
        if not reply:
            reply = "Maaf kijiye, ek second." if self.current_lang != "en-IN" else "Sorry, one moment please."
        self.transcript.append({"speaker": "agent", "text": reply})
        return reply

    def _enforce_language(self, reply: str) -> str:
        """Code-level guardrail: if the reply's script doesn't match the target language, rewrite it once."""
        target = self.current_lang
        got = script_lang(reply, target)
        latin_ok = target == "en-IN"
        mismatch = (latin_ok and got is not None) or (not latin_ok and got is not None and got != target
                                                      and not (target == "as-IN" and got == "bn-IN")) \
            or (not latin_ok and got is None and target != "hi-IN")
        # Hindi target with pure-Latin reply: only rewrite if it is clearly English (no Hinglish words)
        if target == "hi-IN" and got is None:
            mismatch = detect_text_language(reply, target) == "en-IN"
        if not mismatch:
            return reply
        lang_name = CODE_NAMES.get(target, "English")
        script = "" if target == "en-IN" else " in its native script (brand names and pack sizes stay in English)"
        fix = sarvam_client.chat(
            [{"role": "system", "content": f"Rewrite the text entirely in {lang_name}{script}. Keep the meaning, numbers "
                                           "and product names exactly. Output only the rewritten text."},
             {"role": "user", "content": reply}], temperature=0.1, model=self.model)
        new = THINK_RE.sub("", fix.get("content") or "").strip()
        if new:
            self.trace.append({"language_rewrite": {"from": reply, "to": new, "target": target}})
            # keep conversation history consistent with what was actually spoken
            if self.messages and self.messages[-1]["role"] == "assistant":
                self.messages[-1]["content"] = new
            return new
        return reply

    def start(self) -> dict:
        self.messages.append({"role": "user", "content": "[CALL CONNECTED. The retailer picked up and said: 'Hello?'] "
                                                         f"[lang: {CODE_NAMES.get(self.pref_code)}]"})
        self.transcript.append({"speaker": "retailer", "text": "Hello?"})
        return self._result(self._run())

    def respond(self, text: str, lang_code: str | None = None) -> dict:
        s = self.session
        s.turn += 1
        s.prev_retailer_utterance = s.last_retailer_utterance
        s.last_retailer_utterance = text
        lang = lang_code or detect_text_language(text, self.pref_code)
        self.current_lang = lang
        s.language = CODE_NAMES.get(lang, lang)
        self.transcript.append({"speaker": "retailer", "text": text, "lang": lang})
        hints = hint_text(text)
        self.messages.append({"role": "user", "content": f"{text}\n[lang: {CODE_NAMES.get(lang, lang)} -> reply entirely "
                                                         f"in {CODE_NAMES.get(lang, lang)}] {hints}".strip()})
        return self._result(self._run())

    def _result(self, reply: str) -> dict:
        return {"reply": reply, "reply_lang": tts_language(reply, self.current_lang),
                "state": self.session.snapshot()}

"""Deterministic intent hints for high-stakes exceptions.

The LLM still decides what to say, but when a retailer utterance matches a critical pattern
(complaint, do-not-call, human request, callback, competitor info), we attach an explicit hint
so the required tool call is never skipped. Patterns cover Hindi (Devanagari + romanised),
English and a few Tamil phrases.
"""
from __future__ import annotations

import re

PATTERNS = {
    "DO_NOT_CALL": [
        r"(dobara|phir se|fir se|kabhi)\s*(call|phone|fon)\s*(mat|na|nahi)", r"call\s*mat\s*kar",
        r"(don'?t|do not|never|stop)\s+(call|calling|ring)", r"दोबारा\s*(कॉल|फोन)\s*(मत|ना|नहीं)",
        r"(कॉल|फोन)\s*मत\s*कर", r"மறுபடியும்\s*(கால்|போன்)\s*பண்ணா(தீங்க|தே)",
    ],
    "HUMAN_REQUEST": [
        r"(sales\s*)?(representative|rep|salesman|insaan|aadmi|manager|human|person)\s*(se|to|ko)?\s*(baat|bat|talk|speak)",
        r"(talk|speak)\s+to\s+(a\s+)?(human|person|someone|representative|manager|salesman)",
        r"(सेल्समैन|इंसान|आदमी|मैनेजर|रिप्रेजेंटेटिव)\s*से\s*बात",
    ],
    "COMPLAINT": [
        r"(galat|wrong|kam|short|toot|tuta|tute|damage|kharab|expired|leak|late|der se)\b.*\b(aaya|aaye|aayi|mila|mile|tha|the|delivered|came|order|maal|delivery)",
        r"(ki jagah|instead of)\s*.*\b(sirf|only|aaye|came)", r"\b(complaint|shikayat|problem with (the|my) (last|previous) order)\b",
        r"(गलत|कम|टूट|खराब|लीक|देर)\S*\s.*(आया|आए|आई|मिला|मिले|था|थे)", r"(की जगह).*(सिर्फ|आए)", r"शिकायत",
    ],
    "CALLBACK": [
        r"\b(busy|baad mein|baad me|later|kal|tomorrow|shaam|evening|subah|morning)\b.*\b(call|phone|fon|baat)",
        r"\b(call|phone)\b.*\b(baad|later|kal|tomorrow|baje|o'?clock|pm|am)\b", r"(बाद में|कल|शाम|सुबह).*(कॉल|फोन|बात)",
        r"(\d+)\s*baje",
    ],
    "COMPETITOR_INFO": [
        r"\b(dabur|bajaj|emami|hul|hindustan unilever|patanjali|fortune|dhara|godrej|keo karpin|clinic plus|dove)\b",
        r"(scheme|offer|free|discount)\b.*\b(de rahe|dete|giving|running|chal raha)", r"(डाबर|पतंजलि|फॉर्च्यून|इमामी)",
    ],
    "DISCOUNT_REQUEST": [r"\b(discount|chhoot|chhut|scheme|margin|rate kam|kam rate|free)\b", r"(डिस्काउंट|छूट|स्कीम|मार्जिन)"],
}

HINTS = {
    "DO_NOT_CALL": "Retailer asked not to be called again -> call set_do_not_call NOW, apologise, end the call. Do NOT continue selling.",
    "HUMAN_REQUEST": "Retailer wants a human -> call escalate_to_human NOW and confirm a representative will call back.",
    "COMPLAINT": "This sounds like a COMPLAINT about a previous order -> acknowledge with empathy, call log_complaint with the details, and escalate_to_human (high if serious). Only then ask about today's order.",
    "CALLBACK": "Retailer may want a callback -> if they asked to be called later, call schedule_callback with their time and do not push the order.",
    "COMPETITOR_INFO": "Retailer shared market/competitor info -> call record_market_insight; do not force an order.",
    "DISCOUNT_REQUEST": "Retailer asked for a discount/scheme -> you cannot offer one; say so politely and offer to pass the request to the sales representative (escalate_to_human, normal).",
}

_COMPILED = {k: [re.compile(p, re.I) for p in v] for k, v in PATTERNS.items()}


def detect(text: str) -> list[str]:
    found = [k for k, pats in _COMPILED.items() if any(p.search(text) for p in pats)]
    if "COMPETITOR_INFO" in found and "DISCOUNT_REQUEST" in found:
        found.remove("DISCOUNT_REQUEST")  # describing a competitor's scheme is market info, not a discount ask
    return found


def hint_text(text: str) -> str:
    found = detect(text)
    return " ".join(f"[system hint: {HINTS[k]}]" for k in found)

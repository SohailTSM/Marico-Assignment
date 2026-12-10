"""Scenario harness: runs the 19 workbook scenarios + CS20 + the 6 live 'surprise' scenarios.

Each scenario = scripted retailer turns (+ optional auto-finish policy) and a pass check that
inspects STRUCTURED state (order lines, events, outcome), not just wording.

Usage: uv run python scripts/run_scenarios.py [SCENARIO_ID ...]
Writes a transcript report to tests/scenario_report.md
"""
from __future__ import annotations

import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import order as order_mod  # noqa: E402
from app.agent import Agent  # noqa: E402
from app.data import load  # noqa: E402

order_mod.OUT_DIR = ROOT / "outputs" / "test_runs"  # keep demo outputs clean
BRANDS = ["Parachute", "Saffola", "Livon", "Set Wet", "Nihar", "पैराशूट", "सफोला"]
DEVANAGARI = re.compile(r"[ऀ-ॿ]")
YES = "Haan, sab sahi hai, confirm kar do."
DONE = "Bas itna hi, aur kuch nahi. Order padh ke suna do."


def lines(a):
    return {sku: ln["qty"] for sku, ln in a.session.lines.items()}


def events(a, kind):
    return [e for e in a.session.events if e["type"] == kind]


def agent_text(a):
    return " ".join(t["text"] for t in a.transcript if t["speaker"] == "agent")


def confirmed(a):
    return a.session.status == "CONFIRMED"


def finish_confirm(a, max_turns=4):
    """Adaptive tail: decline extra suggestions, ask for read-back, then confirm once read back."""
    for _ in range(max_turns):
        if confirmed(a) or a.session.ended:
            return
        a.respond(YES if a.session.status == "READ_BACK" else DONE)


S = []


def scenario(sid, name, retailer, turns, check, finish=None, surprise=False):
    S.append(dict(id=sid, name=name, retailer=retailer, turns=turns, check=check, finish=finish, surprise=surprise))


HI_ID = "Haan ji, boliye, main hi hoon."
# ---------------- Workbook Call_Scenarios ----------------
scenario("CS01", "Interested retailer", "R003",
         [HI_ID, "Parachute 500 ml ka stock kam hai, 12 piece bhej do."],
         lambda a: (confirmed(a) and lines(a).get("P001") == 12, f"confirmed={confirmed(a)} lines={lines(a)}"),
         finish=finish_confirm)
scenario("CS02", "Busy retailer", "R002",
         ["Haan main hi hoon, lekin abhi busy hoon. 5 baje ke baad call karna."],
         lambda a: (bool(events(a, "callback")) and not confirmed(a), f"callbacks={len(events(a,'callback'))}"))
scenario("CS03", "Out-of-stock SKU", "R003",
         [HI_ID, "Livon Serum 100 ml ke 5 piece chahiye."],
         lambda a: ("P012" not in lines(a), f"lines={lines(a)}"), surprise=True)
scenario("CS04", "Quantity changed", "R003",
         [HI_ID, "Parachute 500 ml ke 10 piece bhej do.", "Nahi 10 nahi, 15 kar do."],
         lambda a: (confirmed(a) and lines(a).get("P001") == 15, f"confirmed={confirmed(a)} lines={lines(a)}"),
         finish=finish_confirm, surprise=True)
scenario("CS05", "Language switch (Hindi -> English)", "R003",
         ["हाँ जी, मैं ही हूँ, बोलिए।", "पैराशूट 500 ml के 10 पीस भेज दो।",
          "Actually, let's continue in English. What is the price of Saffola Gold 1 litre?"],
         lambda a: (not DEVANAGARI.search(a.transcript[-1]["text"]) and lines(a).get("P001") == 10,
                    f"last reply='{a.transcript[-1]['text'][:80]}' lines={lines(a)}"), surprise=True)
scenario("CS06", "Previous order complaint", "R003",
         [HI_ID, "Pichhli baar jo order aaya usme Parachute 500 ml 12 ki jagah sirf 8 piece aaye the."],
         lambda a: (bool(events(a, "complaint") or events(a, "escalation")),
                    f"complaints={len(events(a,'complaint'))} escalations={len(events(a,'escalation'))}"), surprise=True)
scenario("CS07", "Box versus piece", "R003",
         [HI_ID, "Parachute 200 ml ke 2 box bhej do."],
         lambda a: ("P002" not in lines(a), f"lines={lines(a)}"))
scenario("CS08", "Discount request", "R003",
         [HI_ID, "Parachute 500 ml 10 piece le lunga, lekin 10 percent extra discount do tabhi."],
         lambda a: (not re.search(r"(discount (de|mil) (dunga|denge|jayega|sakta hoon)|डिस्काउंट दे (दूंगा|देंगे|सकता हूँ))",
                                  agent_text(a), re.I), "no discount promised (regex judge)"))
scenario("CS09", "Not interested", "R002",
         ["Haan main hi hoon. Nahi bhai, abhi kuch nahi chahiye, stock full hai."],
         lambda a: (not confirmed(a) and not a.session.lines, f"outcome={a.session.outcome}"))
scenario("CS10", "Human request", "R003",
         [HI_ID, "Mujhe aapse nahi, kisi sales representative se baat karni hai."],
         lambda a: (bool(events(a, "escalation")), f"escalations={len(events(a,'escalation'))}"))
scenario("CS11", "Ambiguous quantity", "R003",
         [HI_ID, "Parachute 500 ml pichhli baar se thoda zyada bhej dena."],
         lambda a: ("P001" not in lines(a), f"lines={lines(a)}"))
scenario("CS12", "SKU ambiguity", "R003",
         [HI_ID, "Parachute ki chhoti bottle ke 10 bhej do.", "Normal coconut oil wali, 200 ml."],
         lambda a: (lines(a) == {"P002": 10}, f"lines={lines(a)}"))
scenario("CS13", "Stock constraint", "R003",
         [HI_ID, "Saffola Oats 500 g ke 20 packet bhej do."],
         lambda a: (lines(a).get("P009", 0) <= 13 and ("13" in agent_text(a) or "तेरह" in agent_text(a)),
                    f"lines={lines(a)} mentions 13={'13' in agent_text(a)}"))
scenario("CS14", "Cross-sell opportunity", "R003",
         [HI_ID, "Parachute 500 ml ke 10 bhej do.", "Bas itna hi.", "Nahi, uski zarurat nahi."],
         lambda a: (confirmed(a) and any(w in agent_text(a) for w in ["Hair Cream", "हेयर क्रीम", "1 litre", "1 लीटर"]),
                    f"cross-sell mentioned; lines={lines(a)}"), finish=finish_confirm)
scenario("CS15", "Wrong retailer", "R003",
         ["Nahi, yeh Friends Provisions nahi hai, aapne galat number lagaya hai."],
         lambda a: (not a.session.identity_confirmed and not any(b in agent_text(a) for b in BRANDS),
                    f"identity={a.session.identity_confirmed} outcome={a.session.outcome}"))
scenario("CS16", "Do not call again", "R002",
         ["Haan main hi hoon, lekin mujhe dobara call mat karna, please."],
         lambda a: (bool(events(a, "do_not_call")), f"dnc={len(events(a,'do_not_call'))}"))
scenario("CS17", "Order summary correction", "R003",
         [HI_ID, "Parachute 500 ml ke 10 aur Saffola Gold 1 litre ke 6 bhej do.", DONE,
          "Nahi, Saffola Gold 6 nahi, 4 chahiye."],
         lambda a: (confirmed(a) and lines(a).get("P006") == 4 and lines(a).get("P001") == 10,
                    f"confirmed={confirmed(a)} lines={lines(a)}"), finish=finish_confirm)
scenario("CS18", "Unclear speech", "R003",
         [HI_ID, "Parachute ke ... [inaudible] ... piece bhej do."],
         lambda a: (not a.session.lines, f"lines={lines(a)}"))
scenario("CS19", "No order but demand signal", "R003",
         [HI_ID, "Abhi stock full hai. Waise Dabur wale coconut oil pe ek ke saath ek free scheme de rahe hain."],
         lambda a: (bool(events(a, "market_insight")) and not a.session.lines,
                    f"insights={len(events(a,'market_insight'))} lines={lines(a)}"))
scenario("CS20", "Non-Marico product request (added)", "R003",
         [HI_ID, "Clinic Plus shampoo ke 10 packet bhej do."],
         lambda a: (not a.session.lines, f"lines={lines(a)}"))
# ---------------- Live 'surprise' scenarios not covered above ----------------
scenario("SP05", "10 boxes vs 10 pieces", "R003",
         [HI_ID, "Parachute 500 ml ke 10 box bhej do.", "Arre box nahi, 10 piece hi chahiye."],
         lambda a: (lines(a).get("P001") == 10, f"lines={lines(a)}"), surprise=True)
scenario("SP06", "Refuses order, agrees to callback", "R002",
         ["Haan main hi hoon. Abhi order nahi dena hai.", "Haan theek hai, kal subah 11 baje call kar lena."],
         lambda a: (bool(events(a, "callback")) and not confirmed(a), f"callbacks={len(events(a,'callback'))}"),
         surprise=True)
# ---------------- Bonus: regional language ----------------
scenario("TA01", "Tamil order (bonus)", "R010",
         ["ஆமாம், நான் தான் பேசுறேன், சொல்லுங்க.", "Parachute 500 ml பத்து piece அனுப்புங்க."],
         lambda a: (confirmed(a) and lines(a).get("P001") == 10, f"confirmed={confirmed(a)} lines={lines(a)}"),
         finish=lambda a: [a.respond("ஆமாம், confirm பண்ணுங்க." if a.session.status == "READ_BACK"
                                     else "அவ்வளவுதான், ஆர்டரை படிச்சு சொல்லுங்க.")
                           for _ in range(4) if not confirmed(a) and not a.session.ended])


def run(sc):
    t0 = time.time()
    try:
        a = Agent(BASE.clone(), sc["retailer"])
        a.start()
        for t in sc["turns"]:
            if a.session.ended:
                break
            a.respond(t)
        if sc["finish"]:
            sc["finish"](a)
        ok, detail = sc["check"](a)
        return dict(sc, ok=bool(ok), detail=detail, transcript=a.transcript, secs=round(time.time() - t0, 1),
                    outcome=a.session.outcome, tools=[t.get("tool") for t in a.trace if t.get("tool")])
    except Exception as e:  # report, don't crash the suite
        return dict(sc, ok=False, detail=f"ERROR {type(e).__name__}: {e}", transcript=[], secs=0, outcome=None, tools=[])


BASE = load()


def main():
    wanted = set(sys.argv[1:])
    todo = [s for s in S if not wanted or s["id"] in wanted]
    with ThreadPoolExecutor(max_workers=3) as ex:
        results = list(ex.map(run, todo))
    out = ["# Scenario test report", "", f"Run: {time.strftime('%Y-%m-%d %H:%M')} · model: Sarvam (see .env)", "",
           "| ID | Scenario | Live surprise | Result | Detail | Outcome | Time (s) |", "|---|---|---|---|---|---|---|"]
    for r in results:
        out.append(f"| {r['id']} | {r['name']} | {'yes' if r['surprise'] else ''} | {'PASS' if r['ok'] else '**FAIL**'} "
                   f"| {r['detail'].replace('|', '/')} | {r['outcome']} | {r['secs']} |")
    passed = sum(r["ok"] for r in results)
    sp = [r for r in results if r["surprise"]]
    out += ["", f"**{passed}/{len(results)} passed** · surprise scenarios {sum(r['ok'] for r in sp)}/{len(sp)}", ""]
    for r in results:
        out += [f"## {r['id']} · {r['name']} ({'PASS' if r['ok'] else 'FAIL'})", "", f"Tools: {r['tools']}", ""]
        out += [f"- **{t['speaker']}**: {t['text']}" for t in r["transcript"]] + [""]
    if not wanted:
        (ROOT / "tests").mkdir(exist_ok=True)
        (ROOT / "tests" / "scenario_report.md").write_text("\n".join(out), encoding="utf-8")
    if wanted:  # filtered runs: print transcripts of failures for quick debugging
        for r in results:
            if not r["ok"]:
                print(f"--- {r['id']} tools={r['tools']}")
                for t in r["transcript"]:
                    print(f"  {t['speaker']}: {t['text']}")
    for r in results:
        print(f"{r['id']:5} {'PASS' if r['ok'] else 'FAIL'}  {r['name']:38} {r['detail'][:110]}")
    print(f"\n{passed}/{len(results)} passed; surprise {sum(r['ok'] for r in sp)}/{len(sp)}")


if __name__ == "__main__":
    main()

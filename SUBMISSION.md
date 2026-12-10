# AI-Powered General Trade Telecalling Agent: Submission

**What we built:** A working voice agent ("Shubh, Marico's AI sales assistant") that calls a General Trade retailer in a browser-based call simulator. It identifies the retailer, speaks their language (and follows them when they switch), recommends replenishment from their purchase history, checks distributor stock, cross-sells one relevant product, captures and validates the order, reads it back, takes explicit confirmation, and writes an OMS-ready order record. It handles callbacks, complaints, discount asks, do-not-call requests and escalation to a human.

**Evidence:** 23/23 automated conversation tests pass, plus 25 deterministic guardrail unit tests. They cover all 19 workbook scenarios, the 6 live "surprise" scenarios, one scenario we added (CS20), and a Tamil order. Full transcripts are in [`tests/scenario_report.md`](tests/scenario_report.md) and the unit tests in [`tests/test_guardrails.py`](tests/test_guardrails.py).

**Stack:** Python + FastAPI · Sarvam AI for speech-to-text (`saaras:v4`), the LLM (`sarvam-105b-conversations`, function calling) and text-to-speech (`bulbul:v3`) · the Excel workbook loaded at startup · a browser UI.

---

## A. Working prototype

| Capability (brief §4) | How the prototype does it |
|---|---|
| Voice interaction | Browser mic → Sarvam STT (auto language detection, Hindi-English code-mix) → agent → Sarvam TTS → speaker. Recording stops automatically on a pause. Text input is available as a fallback. |
| Retailer identification | The dialler knows the dialled contact ID → retailer ID. The agent verbally confirms the shop **before** any history is revealed (the history is only released by the `confirm_identity` tool). |
| Language adaptation | Opens in `Preferred_Language` and mirrors the language of the retailer's last utterance. A code-level guardrail rewrites a reply that comes out in the wrong script. Tested: Hindi, Hinglish, English, Tamil. |
| Personalisation | A call brief per retailer: due SKUs with last/previous quantities, suggested quantities with reasons, preferred brands. |
| Product discovery | The 20-SKU catalogue (prices, pack sizes, units) is in the agent's context. Ambiguous references ("Parachute small bottle") trigger a clarifying question. |
| Recommendations | A deterministic engine ranks due SKUs and computes quantities (section C). |
| Inventory awareness | Every quantity is validated against the **mapped distributor's** live stock. Out-of-stock SKUs are refused and an in-stock substitute is offered. Confirmed orders reserve stock from the shared distributor pool. |
| Order capture | Understands products, pack sizes, quantities, "dozen", litres (10 L Saffola Gold = 10 × 1 L, said aloud), corrections ("10 nahi, 15"). |
| Order validation | Unknown SKUs, out-of-stock SKUs, quantities above stock, non-integer quantities and undefined units ("box") are rejected in code with an instruction to clarify. |
| Order confirmation | The full order and total are read back. Confirmation is accepted only in a **later** retailer turn, and any edit forces a fresh read-back. |
| Structured output | JSON order record (below) plus callbacks, complaints, escalations, DNC flags, market insights and a call log in `outputs/*.jsonl`. |
| Exception handling | Callback, not interested, complaint → ticket + escalation, human request, discount ask, wrong person, DNC, unclear speech, competitor intelligence. |

**Sample order record** (from a test call; `created_at` and `language` fields omitted for brevity):
```json
{
  "order_id": "ORD-0E7DC882", "channel": "AI_TELECALL", "call_id": "CALL-715CFFDB",
  "retailer_id": "R003", "retailer_name": "Friends Provisions", "city": "Delhi", "distributor_id": "D001",
  "lines": [
    {"sku_id": "P001", "product_name": "Parachute Coconut Oil", "pack_size": "500 ml", "quantity": 10,
     "unit": "piece", "unit_price_inr": 176, "line_value_inr": 1760, "source": "retailer_request"},
    {"sku_id": "P006", "product_name": "Saffola Gold", "pack_size": "1 litre", "quantity": 8,
     "unit": "1-litre pack", "unit_price_inr": 168, "line_value_inr": 1344, "source": "retailer_request"},
    {"sku_id": "P009", "product_name": "Saffola Oats", "pack_size": "500 g", "quantity": 13,
     "unit": "piece", "unit_price_inr": 152, "line_value_inr": 1976, "source": "retailer_request"}
  ],
  "total_units": 31, "total_value_inr": 5080, "currency": "INR", "pricing_basis": "Distributor_Billing_Price_INR",
  "confirmation_status": "CONFIRMED", "confirmation_utterance": "Yes, place the order."
}
```

**Live surprise scenarios:** all six pass in the automated suite.

| Surprise scenario | Expected behaviour | Result |
|---|---|---|
| Hindi → English switch | Switches fully to English and keeps the order context | PASS (CS05) |
| Out-of-stock request | Refuses, offers an in-stock alternative, no OOS line | PASS (CS03) |
| Complaint about previous order | Empathy + complaint ticket + escalation, then today's order | PASS (CS06) |
| Quantity change midway | The final order shows only the latest quantity | PASS (CS04, CS17) |
| 10 boxes vs 10 pieces | Asks how many pieces, never guesses a conversion | PASS (SP05, CS07) |
| Refuses, agrees to callback | Callback task, no order, no pressure | PASS (SP06, CS02) |

**The illustrative script contains a trap we handle deliberately:** "Sharma ji" (R001 Sharma Traders) is flagged **Do-Not-Call** in the data, and his history has no Parachute 500 ml. Our dialler blocks R001, R025 and R082.

---

## B. Product & technology architecture

### B.1 Components

| Layer | Prototype choice | Why |
|---|---|---|
| Voice interface | Browser call simulator (mic + speaker, silence detection) | The brief requires simulated calling. It is also the most reliable setup for a live demo. |
| Speech-to-text | Sarvam `saaras:v4`, `codemix` mode, auto language ID | It covers all 10 dataset languages, including Assamese and Odia, keeps Hinglish intact, and returns the detected language, which drives the reply language. |
| Text-to-speech | Sarvam `bulbul:v3`, Indian voice | 11 languages (all dataset languages except Assamese, which falls back to Bengali/Hindi/English). It sounds natural on brand names. |
| Language model | Sarvam `sarvam-105b-conversations` with function calling | Tuned for voice agents, Indic-native, about 0.3 s per call in our tests. |
| Conversation logic | LLM for dialogue; **deterministic order state machine and guardrails in code** | Business rules hold by construction, not by prompt luck (section B.2). |
| Recommendation engine | Pure-Python replenishment, cross-sell and call-priority engines | Explainable, testable, and the reasons are shown to the agent and to operators. |
| Data integration | Excel → in-memory store. Outputs as JSONL with an OMS-shaped schema. | Swappable for DMS/OMS APIs (the tools are already the integration boundary). |

```mermaid
flowchart LR
  subgraph Channel
    B[Browser call simulator<br/>mic · speaker · transcript · live cart]
  end
  subgraph Voice
    STT[Sarvam STT saaras:v4<br/>auto language ID]
    TTS[Sarvam TTS bulbul:v3]
  end
  subgraph Agent["Agent core"]
    LLM[Sarvam LLM<br/>function calling]
    G[Guardrails + order state machine<br/>DRAFT → READ_BACK → CONFIRMED]
    I[Intent hints<br/>complaint · DNC · human · callback]
    L[Language guardrail]
  end
  subgraph Engines["Business engines"]
    P[Call prioritiser]
    R[Replenishment recommender]
    X[Cross-sell / upsell]
  end
  D[(Retailers · products · history<br/>distributor stock · preferences)]
  O[(Orders · callbacks · complaints<br/>escalations · DNC · insights)]
  B -- audio --> STT --> I --> LLM
  LLM <--> G
  G --> R & X
  P --> B
  R & X & P --> D
  G --> O
  LLM --> L --> TTS -- audio --> B
```

**One voice turn as measured:** STT ≈ 0.5–0.7 s → LLM ≈ 0.3–1.8 s (including tool calls) → TTS ≈ 1–2.7 s. That's about 2–4 s per turn in this turn-based prototype. Production streaming (section B.4) brings the time to first audio under 1 s.

### B.2 Design principle: the LLM converses, code decides

| Rule | Enforced where |
|---|---|
| No purchase history before identity is confirmed | The `confirm_identity` tool releases the call brief only after a yes (privacy, CS15) |
| SKU exists, quantity ≤ distributor stock, no OOS, MOQ, whole units | `set_item` validation |
| The chosen SKU matches the pack size the retailer said for that brand | Pack-size cross-check |
| An ambiguous brand reference ("Parachute small bottle") is clarified before adding | SKU-ambiguity check |
| Nothing is added that the retailer didn't ask for or accept | Consent check (product named, or explicit yes/request with no negation) |
| No guessed unit conversions ("box", "case", "peti") | `set_item` rejects them and instructs the agent to clarify |
| Confirmation only after a full read-back, in a later turn, with no edits since | Order state machine. A spoken read-back is accepted only if every quantity and the exact total were said |
| No discounts | No such tool exists. The price comes only from the master |
| At most one cross-sell | Engine-picked candidate, nudged once before the first read-back |
| DNC, complaint, human request, callback never missed | Deterministic intent hints force the right tool |
| Reply in the retailer's current language | Script check plus one rewrite |

### B.3 Roadmap to 5 lakh outlets called per day

**Capacity math** (assumptions stated):
- 5,00,000 connected calls/day. Average connected call ≈ 2.5 min (an order call in our tests is 6–8 agent turns). Plus ~40% extra short attempts (no answer/busy, ~0.5 min).
- Talk time ≈ 5 L × 2.5 + 2 L × 0.5 ≈ **13.5 lakh minutes/day**.
- Calling windows follow retailer preference. In the data, 40% of outlets prefer 17:00–19:00 → peak ≈ 2 L calls in 120 min ≈ 1,700 new calls/min × 2.5 min ≈ **~4,500 concurrent calls at peak**. The prioritiser can shift low-urgency outlets to off-peak slots, bringing the peak down to ~2,500–3,000.
- At one turn every ~15 s per call, 4,500 concurrent calls means ~300 turns/s: ~18K STT segments/min, ~27K LLM requests/min (1.5 per turn), ~18K TTS requests/min. Sarvam's published Business-tier limits are 2,000 LLM req/min and 4,000 STT/TTS req/min, so this scale needs an **enterprise/dedicated capacity agreement** (or a self-hosted model for routine turns). That's a procurement item for phase 1, not a technical blocker.

**Target architecture**
1. **Telephony:** an Indian CPaaS/SIP provider for outbound calls, bidirectional media streaming over WebSocket, number pools per circle, DND/TRAI scrubbing, consent registry, call recording with disclosure.
2. **Real-time voice gateway:** stateless workers (Kubernetes, autoscaled on concurrent calls) running streaming STT with VAD, barge-in (the retailer can interrupt) and streaming TTS. Regional deployment for latency.
3. **Agent runtime:** the same tool/guardrail contract as the prototype. Conversation state lives in Redis (survives a worker restart). Tiered models: a small fast model for routine turns, the large model for complex ones, with prompt-prefix caching (the system prompt + catalogue ≈ 4K tokens is identical across turns).
4. **Nightly batch:** builds every outlet's call brief and priority (Spark/warehouse) from DMS secondary sales and stock, then publishes the next day's dialling plan per distributor and window.
5. **Integration:** real-time stock and order APIs to the distributor DMS/OMS (idempotent order creation, stock reservation), plus a CRM for callbacks, tickets and escalations to the human sales team.
6. **Observability & QA:** per-call traces (tool calls, latencies, outcomes), automated QA scoring of a sample of calls, a scenario regression suite on every prompt/model change (our harness is the seed), and A/B testing of scripts and recommendations.

**Rollout phases**

| Phase | Scale | Gate to move on |
|---|---|---|
| Pilot | 1 city, 2 distributors, ~2,000 outlets/day, Hindi | Order accuracy ≥ 99.5% vs read-back; conversion ≥ human baseline; retailer CSAT |
| Regional | 3–4 languages, ~50K outlets/day | Latency p95 < 1.2 s to first audio; escalation SLA met |
| National | 10 languages, 5 L outlets/day | Unit cost per order < human cost; DMS integration at all distributors |

### B.4 Unit cost per call (Sarvam list prices, ₹, excluding GST, fetched 2026-12-09)

| Component | Basis | Pay-as-you-go | Optimised at scale |
|---|---|---|---|
| STT | Streaming the full 2.5 min call @ ₹0.49 / ₹0.38 per min | ₹1.23 | ₹0.95 |
| LLM | ~14 calls × ~5.5K input tokens ≈ 77K in, ~1.1K out @ ₹10 / ₹25 per M; cached prefix @ ₹0.25 per M | ₹0.80 | ₹0.30 |
| TTS | ~8 replies × ~145 chars ≈ 1,150 chars @ ₹3.00 (v3) / ₹1.60 (v4-flash Business) per 1K | ₹3.45 | ₹1.84 |
| Telephony | **Assumption:** ~₹0.40–0.50 per min outbound (vendor quote needed) | ₹1.25 | ₹1.00 |
| **Total per connected call** | | **≈ ₹6.7** | **≈ ₹4.1** (lower with enterprise volume pricing) |

TTS is the largest cost lever: short replies, cached common phrases (greetings, confirmations) and the cheaper v4-flash voice all reduce it.

---

## C. Business logic

All logic lives in [`app/engines.py`](app/engines.py) and runs on the data as of **2026-11-20**: every `Order_Date + Days_Since_Last_Order` and every stock snapshot falls on that date.

### C.1 When to call a retailer
- **Never** if `Do_Not_Call_Flag = Yes`, or if a DNC request was captured on a call (the flag is written to `outputs/do_not_call.jsonl`).
- **Priority score** = urgency × value, where urgency = (number of due SKUs + number of SKUs that have run out or are about to) ÷ number of SKUs bought, and value = log(pitch value + typical order value).
- **Time:** inside `Preferred_Calling_Window`. A requested callback time overrides it. No-answer → retry later in the window (production: max 3 attempts/day).
- **Who does the calling:** the language routes to the matching voice/agent configuration.

### C.2 What to recommend (replenishment)
For each SKU the retailer buys:
- daily rate = `Average_Monthly_Quantity / 30`
- estimated shelf stock = `Last_Order_Qty − rate × Days_Since_Last_Order` (negative = days already out of stock)
- **due** if estimated cover < the retailer's purchase cycle (`Purchase_Frequency_Days`)
- rank due SKUs: most overdue first, then by value. **Pitch at most 4 SKUs** and stop once the basket reaches 1.3× `Typical_Order_Value` (calls stay short). The median pitch comes out at ~0.93× typical order value.
- due but **out of stock** at the mapped distributor → not pitched. Offered only if asked, with an in-stock substitute (same product other pack → same category/brand).

### C.3 How much to recommend
`suggested = rate × (cycle + buffer) − estimated stock left` (buffer = 25% of the cycle, minimum 3 days). The result is kept within [last ÷ 1.5, max(last, previous) × 1.5] so it stays credible against history, then **capped at distributor stock**. The agent adjusts it to what the retailer says about their shelf. Quantities above 3× history get a double-check.

*Worked example: R003 Friends Provisions (Delhi, 12-day cycle, typical order ₹4,813)*

| SKU | Last / prev | Avg/month | Days since | Est. cover | Suggest | Distributor stock |
|---|---|---|---|---|---|---|
| Saffola Oats 1 kg | 7 / 8 | 10 | 33 | out ~12 days | 5 | 43 |
| Saffola Oats 500 g | 15 / 21 | 16 | 38 | out ~10 days | 10 | 13 (low) |
| Saffola Gold 1 L | 9 / 13 | 12 | 31 | out ~9 days | 6 | 13 (low) |
| Nihar Naturals 500 ml | 3 / 6 | 7 | 21 | out ~8 days | 4 | 77 |

Pitch value ₹4,520 (≈0.94× typical). Cross-sell candidate: **Parachute Hair Cream 100 g**, trial quantity 6 ("prefers Parachute but has never bought this; 58% of Medium-segment peers stock it").

### C.4 When to cross-sell
- Only **after** the core replenishment is captured, **once per call**, and never to a busy or irritated retailer.
- Candidates are SKUs the retailer has **never bought** that are in good stock (never Low/OOS). Score = +3 preferred brand, +2 matches the opportunity label (when the history agrees with it), + 4 × share of same-segment peers who stock it. Trade-up: Parachute 200 ml → 500 ml when 200 ml sells ≥ 6/month.
- We found the workbook's `Cross_Sell_Opportunity` label contradicts history for 45 of 100 retailers (e.g., every "Saffola Oats cross-sell" retailer already buys Oats), so the label is used only as a hint.
- Trial quantity = half the peer median monthly demand. If declined, it is never repeated.

### C.5 When to escalate to a human
Explicit request · complaint about a previous order (ticket + escalation, high priority if serious) · discount/scheme/credit request (the agent cannot grant one) · anger or abuse · two failed attempts to understand · wrong person (end, no data disclosed) · stock changed at confirmation · anything outside the catalogue. The agent never obstructs: it confirms a representative will call back, and the escalation is logged with its reason and urgency.

---

## D. Business impact assessment

The levers below are directional. The figures are **assumptions to be validated in the pilot** through an A/B test against human telecalling.

| Metric | Today (human telecalling) | With AI agent | Mechanism |
|---|---|---|---|
| Retailer engagement | Limited calls/day; retailer often unavailable | Every outlet called **on its own cycle, in its preferred window, in its language**; callbacks honoured at the stated time | Prioritiser + windows + language matching |
| Calling productivity | ~80–120 calls/telecaller/day (assumption) | Elastic, thousands of parallel calls; humans handle only escalations and complex accounts | Automation + escalation routing |
| Order conversion | Varies by caller and market | Consistent: every call references the retailer's own history and due items; no missed follow-ups | Personalised brief + callback discipline |
| Average order value | Transactional ("same as last time") | Due-SKU completion + one relevant cross-sell per call; trade-ups (200 → 500 ml) | Replenishment + cross-sell engines |
| Assortment penetration | Retailers buy ~10 of 20 SKUs (dataset) | Each accepted cross-sell adds a new SKU. At a 15% acceptance rate per call and ~2 calls/month, roughly +1 SKU per outlet per quarter | Whitespace analysis + peer evidence |
| Cost per order | Human: assumed ₹25–30K/month loaded cost ÷ ~2,500 calls ≈ ₹10–12 per call → ≈ ₹35–40 per order at 30% conversion | ≈ ₹4–7 per call → ≈ ₹10–17 per order at 40% conversion | Section B.4 |
| Data & insight | Notes in spreadsheets | Every call yields structured outcomes: orders, complaints, competitor schemes, DNC, demand signals | Market-insight capture |

**Illustrative value at full scale** (assumptions: 5 L calls/day, 40% conversion, ₹6,336 average order from the dataset, +5% AOV from cross-sell): 2 L orders/day × ₹6,336 × 5% ≈ **₹6.3 Cr/day of incremental order value from cross-sell alone**. The calling cost is about ₹20–33 lakh/day. The pilot must measure the real conversion and acceptance rates before any of this is committed.

---

## E. Future roadmap: prototype → production

| Horizon | Work |
|---|---|
| **0–6 weeks: pilot-ready** | Telephony integration with streaming STT/TTS and barge-in; consent/DND compliance and call-recording disclosure; DMS stock/order API integration with idempotent order creation; human-escalation queue in CRM; Hindi + one regional language; dashboard of outcomes; scenario regression suite in CI |
| **6–12 weeks: pilot** | A/B test vs human telecallers (conversion, AOV, cost/order, CSAT); QA sampling of recordings; tune recommendation parameters (buffer, caps, cross-sell weights) on real outcomes; pronunciation dictionary for brand names; latency p95 < 1.2 s |
| **3–6 months: regional scale** | 4–6 languages; tiered models (small model for routine turns); prompt caching; Redis session state; autoscaling; enterprise capacity with Sarvam; fair-share stock allocation across retailers of a distributor; schemes/promotions as a governed tool (only approved schemes can be quoted) |
| **6–12 months: national** | All 10 languages; ML demand forecasting per outlet-SKU (seasonality, festivals) replacing the heuristic; propensity models for cross-sell; inbound calls and WhatsApp follow-up of the same order; credit-limit and payment-reminder flows; continuous learning from escalations |

**Governance:** AI disclosure at call start, consent and DNC registry, data residency in India, PII minimisation (no history before identity check), audit trail of every tool call, and a human override at every step.

---

## Data issues found (and how we handled them)

| Issue | Handling |
|---|---|
| R001 (sample-script "Sharma ji") is Do-Not-Call; R025 and R082 too | Blocked from dialling |
| Cross-sell label contradicts history for 45 retailers | Computed cross-sell; label is a hint |
| 20 retailer names shared by 42 outlets | Identify by contact ID + verbal shop confirmation |
| History is one row per retailer-SKU (not a basket); sum of last orders ≈ 3× typical order | Recommend the due subset; basket anchored to typical order value |
| No box/case conversion; Saffola Gold in 1 L and 5 L | Clarify boxes in pieces; litres → packs, said aloud |
| README says 100 inventory rows (actual 200); brief says 20 scenarios (19 present) | Reported by the validator (`uv run python -m app.validate`); we added CS20 |
| As-of date 2026-11-20 (today's date would make all items look overdue) | Simulation runs as of 2026-11-20 |

## Known limitations (prototype)
- Turn-based voice (record → reply); no barge-in yet. Streaming is in roadmap phase 1.
- The test retailer is scripted. LLM behaviour is stochastic, so the suite should be re-run before a demo. Tamil was tested; the other regional languages are supported by the vendor but not tuned.
- Intent hints are regex-based. A trained classifier is the production path.
- Stock reservations live in memory per server run, and outputs are JSONL rather than a database.

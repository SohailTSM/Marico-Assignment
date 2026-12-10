# Marico AI Telecalling Agent: Prototype

A voice agent that calls General Trade retailers, recommends replenishment from their purchase history, checks distributor stock, captures and confirms orders, and handles exceptions. Built for the Marico AI build challenge on the synthetic workbook.

- **Solution presentation (5 slides):** [PDF](docs/Solution_Presentation.pdf) · [PPTX](docs/Solution_Presentation.pptx)
- **Scalability approach (3 slides):** [PDF](docs/Scalability_Approach.pdf) · [PPTX](docs/Scalability_Approach.pptx)
- **Full write-up (architecture, business logic, impact, roadmap):** [SUBMISSION.md](SUBMISSION.md)
- **Scenario test transcripts:** [tests/scenario_report.md](tests/scenario_report.md)

## Run it

Requires Python ≥ 3.11, [uv](https://docs.astral.sh/uv/), and a Sarvam AI API key.

```bash
cp .env.example .env   # then put your key in .env  ->  SARVAM_API_KEY=...
uv sync
uv run uvicorn app.server:app --port 8000
# 2. open http://localhost:8000 in Chrome/Edge and allow the microphone
```

| Command | What it does |
|---|---|
| `uv run pytest -q` | 25 deterministic guardrail/engine tests (no API calls, < 1 s) |
| `uv run python -m app.validate` | Data-quality report on the workbook |
| `uv run python scripts/run_scenarios.py` | Runs all 23 conversation scenarios; writes `tests/scenario_report.md` (~1–2 min) |
| `uv run python scripts/run_scenarios.py CS05 SP05` | Runs selected scenarios and prints failing transcripts |
| `uv run python scripts/spike_toolcall.py` | The original Sarvam tool-calling feasibility spike |

## Using the simulator
1. Pick a retailer from **Today's call queue** (sorted by priority; do-not-call retailers are shown but blocked).
2. Press **Call**. The agent greets in the retailer's language and you play the retailer.
3. **Speak** (the mic stops automatically when you pause) or **type**, in any language.
4. Watch the **Live order** panel (cart, status DRAFT → READ_BACK → CONFIRMED, events) and the **Call brief** (the agent's recommendations and their reasons).
5. On confirmation the **OMS-ready JSON** appears and can be downloaded. All outcomes go to `outputs/*.jsonl` (the **Outputs** button).

## Demo script (about 5 min)
1. **Data trap:** click R001 Sharma Traders, the "Sharma ji" from the brief. It's blocked as do-not-call.
2. **Happy path + cross-sell:** call R003 Friends Provisions (Hindi): "Haan ji boliye" → "Parachute 500 ml ke 10 bhej do" → "Nahi 10 nahi, 15 kar do" → "Bas itna hi" → hear one cross-sell, decline → hear the read-back → "Haan confirm" → JSON order.
3. **Surprise scenarios** (each in a fresh call to R003):
   - "Livon Serum 100 ml ke 5 chahiye" → out of stock + alternative
   - "Parachute 500 ml ke 10 box" → asks how many pieces
   - "Pichhli baar 12 ki jagah 8 aaye the" → complaint ticket + escalation
   - Mid-call: "Let's continue in English…" → switches to English
   - Call R002: "Abhi order nahi dena" → "Kal 11 baje call kar lena" → callback, no order
4. **Tamil:** call R010 Patel Provisions (Chennai) and speak or type in Tamil.

## Layout
```
app/
  data.py          workbook → in-memory store; shared distributor stock with reservations
  validate.py      data-quality checks
  engines.py       call prioritiser, replenishment, cross-sell, call brief (business logic)
  order.py         call session: order state machine, guardrails, outcome records
  intents.py       deterministic hints for complaint / DNC / human / callback / competitor / discount
  agent.py         prompt, tool schemas, Sarvam function-calling loop, language guardrail
  sarvam_client.py HTTP client for Sarvam chat / STT / TTS with retry
  server.py        FastAPI backend for the simulator
static/index.html  call simulator UI
docs/              submission decks (PPTX + PDF)
scripts/           scenario harness, spike
outputs/           orders, callbacks, complaints, escalations, DNC, insights, call logs (JSONL)
```

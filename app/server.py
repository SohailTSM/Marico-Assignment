"""FastAPI app: browser call simulator backend.

Run: uv run uvicorn app.server:app --port 8000   then open http://localhost:8000
"""
from __future__ import annotations

import base64
import json
import time
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import sarvam_client
from app.agent import Agent
from app.data import get_store
from app.engines import call_brief, call_queue
from app.order import OUT_DIR
from app.validate import validate

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"
app = FastAPI(title="Marico AI Telecalling Agent")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
CALLS: dict[str, Agent] = {}


class StartCall(BaseModel):
    retailer_id: str
    voice: bool = True


def speak(text: str, lang: str, enabled: bool) -> tuple[str | None, float]:
    if not enabled or not text:
        return None, 0.0
    t0 = time.time()
    try:
        wav = sarvam_client.text_to_speech(text, language_code=lang)
        return base64.b64encode(wav).decode(), round(time.time() - t0, 2)
    except sarvam_client.SarvamError:
        return None, round(time.time() - t0, 2)  # degrade to text-only rather than fail the turn


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/queue")
def queue():
    return call_queue(get_store())


@app.get("/api/brief/{retailer_id}")
def brief(retailer_id: str):
    s = get_store()
    if retailer_id not in s.retailers.index:
        raise HTTPException(404, "Unknown retailer")
    return call_brief(s, retailer_id)


@app.get("/api/validate")
def data_issues():
    return validate(get_store())


@app.post("/api/calls")
def start_call(req: StartCall):
    s = get_store()
    if req.retailer_id not in s.retailers.index:
        raise HTTPException(404, "Unknown retailer")
    try:
        agent = Agent(s, req.retailer_id)
    except PermissionError as e:
        raise HTTPException(403, str(e))
    t0 = time.time()
    res = agent.start()
    llm_s = round(time.time() - t0, 2)
    CALLS[agent.session.call_id] = agent
    audio, tts_s = speak(res["reply"], res["reply_lang"], req.voice)
    return {"call_id": agent.session.call_id, **res, "audio_b64": audio,
            "timings": {"llm_s": llm_s, "tts_s": tts_s}, "trace": agent.trace[-10:]}


@app.post("/api/calls/{call_id}/turn")
async def turn(call_id: str, text: str = Form(""), voice: bool = Form(True), audio: UploadFile | None = File(None)):
    agent = CALLS.get(call_id)
    if not agent:
        raise HTTPException(404, "Unknown call")
    if agent.session.ended:
        raise HTTPException(409, "Call already ended")
    timings, stt = {}, None
    lang = None
    if audio is not None:
        data = await audio.read()
        t0 = time.time()
        stt = sarvam_client.speech_to_text(data, filename=audio.filename or "audio.webm",
                                           content_type=audio.content_type or "audio/webm")
        timings["stt_s"] = round(time.time() - t0, 2)
        text = (stt.get("transcript") or "").strip()
        lang = stt.get("language_code")
        if not text:
            text = "[inaudible]"
    if not text.strip():
        raise HTTPException(400, "Provide text or audio")
    n_trace = len(agent.trace)
    t0 = time.time()
    res = agent.respond(text, lang)
    timings["llm_s"] = round(time.time() - t0, 2)
    audio_b64, timings["tts_s"] = speak(res["reply"], res["reply_lang"], voice)
    return {"heard": text, "heard_lang": lang or res["state"].get("language"), "stt": stt, **res,
            "audio_b64": audio_b64, "timings": timings, "trace": agent.trace[n_trace:]}


@app.post("/api/calls/{call_id}/hangup")
def hangup(call_id: str):
    agent = CALLS.get(call_id)
    if not agent:
        raise HTTPException(404, "Unknown call")
    if not agent.session.ended:
        agent.session.end_call(agent.session.outcome or "NO_ORDER", "Call ended from simulator (hang-up)")
    return agent.session.snapshot()


@app.get("/api/outputs")
def outputs():
    out = {}
    for kind in ["orders", "callbacks", "complaints", "escalations", "do_not_call", "insights", "calls"]:
        f = OUT_DIR / f"{kind}.jsonl"
        rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()] if f.exists() else []
        out[kind] = rows[-50:][::-1]
    return JSONResponse(out)

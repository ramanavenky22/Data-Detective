"""Data Detective web API.

  GET    /api/models                        configured models and whether they can be used
  GET    /api/database                      tables, columns, row counts and example questions
  GET    /api/report                        evaluation report (llm_pipeline/report.py output)
  GET    /api/sessions                      session list
  POST   /api/sessions                      create a session
  GET    /api/sessions/{id}                 one session with its turns
  DELETE /api/sessions/{id}
  POST   /api/sessions/{id}/ask             run the agent; streams progress as server-sent events
  GET    /api/sessions/{id}/turns/{turn}/log  full structured log of one turn

Run from the repository root:
  .venv/bin/uvicorn webapp.api.server:app --reload --port 8000
The built front end (webapp/frontend/dist) is served at / when present.
"""

from __future__ import annotations

import json
import queue
import re
import sys
import threading
import time
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

REPO_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_DIR / "llm_pipeline"))
sys.path.insert(0, str(REPO_DIR / "benchmark"))

import agent  # noqa: E402
from config import MODELS, OUTPUTS_DIR, get_model  # noqa: E402
from db import TABLES, load_cases  # noqa: E402
from llm import LLM  # noqa: E402
from tools import read_only_connection  # noqa: E402

from . import sessions  # noqa: E402

FRONTEND_DIST = REPO_DIR / "webapp" / "frontend" / "dist"

app = FastAPI(title="Data Detective")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])

CASES = load_cases()


def _normalize(question: str) -> str:
    return re.sub(r"\s+", " ", question.strip().lower().rstrip("?"))


SPECS_BY_QUESTION = {_normalize(c["question"]): c.get("verification_spec") for c in CASES}


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    model: str
    max_repairs: int = Field(default=1, ge=0, le=3)
    verifier_in_loop: bool = False


def _model_available(name: str) -> bool:
    try:
        MODELS[name].api_key()
        return True
    except RuntimeError:
        return False


@app.get("/api/models")
def models():
    return [{"name": m.name, "model_id": m.model_id, "open_source": m.open_source,
             "local": m.api_key_env is None, "available": _model_available(m.name)} for m in MODELS.values()]


@app.get("/api/database")
def database():
    connection = read_only_connection()
    tables = []
    for table in TABLES:
        columns = connection.execute(
            "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = ? "
            "ORDER BY ordinal_position", [table]).fetchall()
        rows = connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        tables.append({"name": table, "rows": rows, "columns": [{"name": c, "type": t} for c, t in columns]})
    examples = list(dict.fromkeys(c["question"] for c in CASES))
    return {"tables": tables, "example_questions": examples}


@app.get("/api/report")
def report():
    path = OUTPUTS_DIR / "report.json"
    if not path.exists():
        raise HTTPException(404, "No report yet. Run: .venv/bin/python llm_pipeline/report.py")
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/api/sessions")
def list_sessions():
    return sessions.list_all()


@app.post("/api/sessions")
def create_session():
    return sessions.create()


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str):
    try:
        return sessions.load(session_id)
    except KeyError:
        raise HTTPException(404, "Session not found")


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str):
    try:
        sessions.delete(session_id)
    except KeyError:
        raise HTTPException(404, "Session not found")
    return {"ok": True}


@app.get("/api/sessions/{session_id}/turns/{turn_id}/log")
def turn_log(session_id: str, turn_id: str):
    try:
        return sessions.load_log(session_id, turn_id)
    except KeyError:
        raise HTTPException(404, "Log not found")


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, default=str)}\n\n"


@app.post("/api/sessions/{session_id}/ask")
def ask(session_id: str, request: AskRequest):
    try:
        session = sessions.load(session_id)
    except KeyError:
        raise HTTPException(404, "Session not found")
    if request.model not in MODELS:
        raise HTTPException(400, f"Unknown model {request.model}")
    if not _model_available(request.model):
        raise HTTPException(400, f"{request.model} has no API key configured")

    events: queue.Queue = queue.Queue()
    question = request.question.strip()
    spec = SPECS_BY_QUESTION.get(_normalize(question))

    def work():
        llm = LLM(get_model(request.model))
        start = time.perf_counter()
        try:
            result = agent.analyze(llm, question, history=sessions.history(session),
                                   max_repairs=request.max_repairs, verifier_in_loop=request.verifier_in_loop,
                                   spec=spec, emit=events.put)
            error = None
        except Exception as exc:  # noqa: BLE001 - reported to the UI and logged
            result, error = {"status": "error", "rounds": []}, f"{type(exc).__name__}: {exc}"
        totals = {"llm_calls": len(llm.calls),
                  "prompt_tokens": sum(c.prompt_tokens for c in llm.calls),
                  "completion_tokens": sum(c.completion_tokens for c in llm.calls),
                  "cost_usd": round(sum(c.cost_usd for c in llm.calls), 6),
                  "wall_time_ms": round((time.perf_counter() - start) * 1000, 1)}
        final_round = result["rounds"][-1] if result.get("rounds") else {}
        turn = {"question": question, "model": request.model, "status": result["status"],
                "error": error, "reason": result.get("reason"), "plan": result.get("plan"),
                "sql": result.get("sql"), "answer": result.get("answer"), "execution": result.get("execution"),
                "rounds": [{"index": r["index"], "sql": r["sql"], "answer": r["answer"],
                            "critic": {k: r["critic"][k] for k in ("flagged", "issues", "explanation", "confidence")},
                            "verifier": r["verifier"], "repair_issues": r["repair_issues"]}
                           for r in result.get("rounds", [])],
                "trace": result.get("trace", []),
                "verifier_spec_used": spec is not None,
                "settings": {"max_repairs": request.max_repairs, "verifier_in_loop": request.verifier_in_loop},
                "totals": totals,
                "critic_flagged": final_round.get("critic", {}).get("flagged"),
                "verifier_flagged": final_round.get("verifier", {}).get("flagged")}
        log = {"question": question, "model": request.model, "model_id": llm.model.model_id,
               "settings": turn["settings"], "result": result, "error": error, "totals": totals,
               "llm_calls": [asdict(c) for c in llm.calls]}
        saved = sessions.add_turn(session_id, turn, log)
        events.put({"type": "done", "turn": saved})
        events.put(None)

    threading.Thread(target=work, daemon=True).start()

    def stream():
        while (event := events.get()) is not None:
            yield _sse(event)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def frontend(path: str):
        return FileResponse(FRONTEND_DIST / "index.html")

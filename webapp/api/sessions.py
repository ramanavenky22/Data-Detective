"""File-backed session store: each session is one JSON file, each turn's full log another.

The session file holds what the UI needs (questions, answers, verdicts). The per-turn log
holds the structured record of every prompt, LLM response, tool call and verifier check.
"""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SESSIONS_DIR = DATA_DIR / "sessions"
LOGS_DIR = DATA_DIR / "logs"
_lock = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _path(session_id: str) -> Path:
    if not session_id.replace("-", "").isalnum():
        raise KeyError(session_id)
    return SESSIONS_DIR / f"{session_id}.json"


def create() -> dict:
    session = {"id": uuid.uuid4().hex[:12], "created_at": _now(), "title": "New session", "turns": []}
    save(session)
    return session


def save(session: dict) -> None:
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    with _lock:
        _path(session["id"]).write_text(json.dumps(session, indent=2, default=str), encoding="utf-8")


def load(session_id: str) -> dict:
    path = _path(session_id)
    if not path.exists():
        raise KeyError(session_id)
    return json.loads(path.read_text(encoding="utf-8"))


def list_all() -> list[dict]:
    if not SESSIONS_DIR.exists():
        return []
    sessions = [json.loads(p.read_text(encoding="utf-8")) for p in SESSIONS_DIR.glob("*.json")]
    sessions.sort(key=lambda s: s["created_at"], reverse=True)
    return [{"id": s["id"], "title": s["title"], "created_at": s["created_at"], "turns": len(s["turns"])}
            for s in sessions]


def delete(session_id: str) -> None:
    _path(session_id).unlink(missing_ok=True)


def history(session: dict) -> list[dict]:
    """Earlier answered turns, as context for follow-up questions."""
    return [{"question": t["question"], "sql": t.get("sql"), "answer": t.get("answer")}
            for t in session["turns"] if t.get("status") in ("passed", "warning")]


def add_turn(session_id: str, turn: dict, log: dict) -> dict:
    session = load(session_id)
    turn = {"id": uuid.uuid4().hex[:8], "created_at": _now(), **turn}
    session["turns"].append(turn)
    if session["title"] == "New session":
        session["title"] = turn["question"][:60]
    save(session)
    log_dir = LOGS_DIR / session_id
    log_dir.mkdir(parents=True, exist_ok=True)
    (log_dir / f"{turn['id']}.json").write_text(json.dumps(log, indent=2, default=str), encoding="utf-8")
    return turn


def load_log(session_id: str, turn_id: str) -> dict:
    _path(session_id)
    path = LOGS_DIR / session_id / f"{turn_id}.json"
    if not turn_id.isalnum() or not path.exists():
        raise KeyError(turn_id)
    return json.loads(path.read_text(encoding="utf-8"))

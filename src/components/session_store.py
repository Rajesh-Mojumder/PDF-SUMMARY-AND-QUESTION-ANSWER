"""
In-memory session store for short-term conversation context.
Each session stores the document text and chat history.
"""
import uuid
from datetime import datetime
from src.logger import logger


class SessionStore:
    _sessions = {}

    @classmethod
    def create_session(cls, document_info: dict) -> str:
        session_id = str(uuid.uuid4())
        cls._sessions[session_id] = {
            "session_id": session_id,
            "document": document_info,
            "history": [],
            "created_at": datetime.utcnow().isoformat(),
            "summary": None,
        }
        logger.info(f"Session created: {session_id}")
        return session_id

    @classmethod
    def get_session(cls, session_id: str) -> dict | None:
        return cls._sessions.get(session_id)

    @classmethod
    def add_turn(cls, session_id: str, question: str, answer: str, score: float):
        session = cls._sessions.get(session_id)
        if session:
            session["history"].append({
                "question": question,
                "answer": answer,
                "score": score,
                "timestamp": datetime.utcnow().isoformat(),
            })

    @classmethod
    def set_summary(cls, session_id: str, summary: str):
        session = cls._sessions.get(session_id)
        if session:
            session["summary"] = summary

    @classmethod
    def delete_session(cls, session_id: str):
        if session_id in cls._sessions:
            del cls._sessions[session_id]
            logger.info(f"Session deleted: {session_id}")

    @classmethod
    def list_sessions(cls) -> list:
        return [
            {
                "session_id": sid,
                "filename": s["document"].get("filename"),
                "created_at": s["created_at"],
                "turns": len(s["history"]),
            }
            for sid, s in cls._sessions.items()
        ]

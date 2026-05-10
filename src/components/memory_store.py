"""
MemoryStore — per-session structured atomic memory for user-provided facts.

Fixes applied vs original:
  - add_fact now REPLACES (calls update_fact) — contradictory facts never accumulate
  - DELETE commands detected FIRST before FACT_RE — never stored as facts
  - answer_from_memory returns per-entity answers, not a merged blob
  - Multi-subject query answers each subject separately
  - Memory normalization: subject stored in Title case, fact in lowercase
  - detect_intent: delete patterns checked before fact patterns
"""

import re
from datetime import datetime
from src.logger import logger


class MemoryStore:
    """
    Per-session in-memory store for user-provided facts.
    Structure: { session_id: { subject_key: { subject, fact, ts } } }
    Using a dict keyed by normalized subject for O(1) lookup and automatic dedup.
    """

    _store: dict = {}

    # ── Regex patterns ─────────────────────────────────────────────────────────

    DELETE_ALL_RE = re.compile(
        r"\b(forget|delete|remove|clear)\s+(all|everything)\b", re.IGNORECASE
    )
    # Matches: "delete Rajesh", "forget about Rajesh", "remove Pollock is professor"
    DELETE_SUBJECT_RE = re.compile(
        r"^\s*(forget|delete|remove)\s+(?:about\s+)?([A-Za-z][A-Za-z0-9 ]{1,40}?)(?:\s+is\s+.+)?(?:\s*[.!?])?$",
        re.IGNORECASE,
    )
    UPDATE_RE = re.compile(
        r"\b(update|change)\s+([A-Za-z][A-Za-z0-9 ]*?)\s+(?:to|is)\s+(.+?)(?:\s*$|[.!?])",
        re.IGNORECASE,
    )
    # Declarative fact: "X is/are/was Y" — must start with a proper name/noun
    FACT_RE = re.compile(
        r"^([A-Za-z][A-Za-z0-9 ]{1,40}?)\s+"
        r"(?:is|are|was|were|works as|works at|studied at|teaches at|"
        r"teaches|studies|belongs to|joined)\s+"
        r"(.+?)(?:\s*[.!?])?$",
        re.IGNORECASE,
    )

    # Question starters — these should never be treated as subjects
    QUESTION_STARTS = {
        "who", "what", "where", "when", "why", "how", "is", "are", "was",
        "were", "can", "could", "would", "should", "does", "did", "has",
        "have", "tell", "now", "please", "give", "show", "explain",
        "forget", "delete", "remove", "clear", "update", "change",
    }

    WHO_IS_RE = re.compile(
        r"\bwho\s+(?:is|are|was|were)\s+([A-Za-z][A-Za-z0-9 ]*?)(?:\s*[?.])?$",
        re.IGNORECASE,
    )
    TELL_ABOUT_RE = re.compile(
        r"\b(?:tell\s+me\s+about|about|describe)\s+([A-Za-z][A-Za-z0-9 ]*?)(?:\s*[?.])?$",
        re.IGNORECASE,
    )
    MULTI_SUBJECT_RE = re.compile(
        r"\b(?:who\s+(?:is|are|was|were)|tell\s+me\s+(?:who\s+(?:is|are)\s+)?about)\s+"
        r"([A-Za-z][A-Za-z0-9 ]*?)"
        r"\s+and\s+"
        r"([A-Za-z][A-Za-z0-9 ]*?)(?:\s*[?.])?$",
        re.IGNORECASE,
    )

    # ── Session helpers ────────────────────────────────────────────────────────

    @classmethod
    def _ensure(cls, session_id: str):
        if session_id not in cls._store:
            cls._store[session_id] = {}

    @classmethod
    def _key(cls, subject: str) -> str:
        return subject.strip().lower()

    # ── Public API ─────────────────────────────────────────────────────────────

    @classmethod
    def add_fact(cls, session_id: str, subject: str, fact: str, raw: str):
        """
        Store a fact for a subject, REPLACING any previous value.
        Atomic: one fact per subject, never accumulate contradictory values.
        """
        cls.update_fact(session_id, subject, fact, raw)

    @classmethod
    def get_all(cls, session_id: str) -> list:
        cls._ensure(session_id)
        return list(cls._store.get(session_id, {}).values())

    @classmethod
    def get_by_subject(cls, session_id: str, subject: str) -> list:
        """Return entries whose subject key matches (case-insensitive)."""
        cls._ensure(session_id)
        key = cls._key(subject)
        results = []
        for k, entry in cls._store.get(session_id, {}).items():
            if key in k or k in key:
                results.append(entry)
        return results

    @classmethod
    def delete_by_subject(cls, session_id: str, subject: str) -> int:
        cls._ensure(session_id)
        key = cls._key(subject)
        to_delete = [k for k in cls._store[session_id] if key in k or k in key]
        for k in to_delete:
            del cls._store[session_id][k]
        logger.info(f"[Memory] Deleted {len(to_delete)} entries for '{subject}'")
        return len(to_delete)

    @classmethod
    def clear_all(cls, session_id: str):
        cls._store[session_id] = {}
        logger.info(f"[Memory] Cleared all entries (session {session_id[:8]})")

    @classmethod
    def update_fact(cls, session_id: str, subject: str, new_fact: str, raw: str) -> bool:
        """Replace the fact for a subject (or create if missing)."""
        cls._ensure(session_id)
        key = cls._key(subject)
        # Normalize: Title case subject, lowercase fact
        normalized_subject = subject.strip().title()
        normalized_fact = new_fact.strip().lower()
        cls._store[session_id][key] = {
            "subject": normalized_subject,
            "facts": [normalized_fact],
            "raw": [raw.strip()],
            "ts": datetime.utcnow().isoformat(),
        }
        logger.info(f"[Memory] Set '{normalized_subject}' → '{normalized_fact}'")
        return True

    # ── Intent detection ───────────────────────────────────────────────────────

    @classmethod
    def detect_intent(cls, text: str) -> dict:
        """
        Detect memory-related intent. Delete patterns checked FIRST to avoid
        delete commands being stored as facts.
        """
        t = text.strip()

        # ── Delete all ─────────────────────────────────────────────────────────
        if cls.DELETE_ALL_RE.search(t):
            return {"type": "delete_all", "subject": None, "subjects": None, "fact": None, "raw": t}

        # ── Delete subject — checked BEFORE fact pattern ───────────────────────
        m = cls.DELETE_SUBJECT_RE.match(t)
        if m:
            return {"type": "delete_subject", "subject": m.group(2).strip(),
                    "subjects": None, "fact": None, "raw": t}

        # ── Update ─────────────────────────────────────────────────────────────
        m = cls.UPDATE_RE.search(t)
        if m:
            return {"type": "update", "subject": m.group(2).strip(),
                    "subjects": None, "fact": m.group(3).strip(), "raw": t}

        # ── Multi-subject query: "who is X and Y" ──────────────────────────────
        m = cls.MULTI_SUBJECT_RE.search(t)
        if m:
            return {"type": "memory_query_multi",
                    "subjects": [m.group(1).strip(), m.group(2).strip()],
                    "subject": None, "fact": None, "raw": t}

        # ── Single-subject question ────────────────────────────────────────────
        m = cls.WHO_IS_RE.search(t)
        if not m:
            m = cls.TELL_ABOUT_RE.search(t)
        if m:
            subj = m.group(1).strip()
            if subj.lower() not in cls.QUESTION_STARTS:
                return {"type": "memory_query_single", "subject": subj,
                        "subjects": None, "fact": None, "raw": t}

        # ── Declarative fact: "X is Y" ─────────────────────────────────────────
        m = cls.FACT_RE.match(t)
        if m:
            subj = m.group(1).strip()
            if subj.lower() not in cls.QUESTION_STARTS and len(subj) > 1:
                return {"type": "add_fact", "subject": subj,
                        "subjects": None, "fact": m.group(2).strip(), "raw": t}

        return {"type": "query", "subject": None, "subjects": None, "fact": None, "raw": t}

    # ── Direct memory answer ───────────────────────────────────────────────────

    @classmethod
    def answer_from_memory(cls, session_id: str, subjects: list) -> str | None:
        """
        Answer a question from stored facts, one sentence per subject.
        Returns None if nothing is known about ANY of the subjects.
        """
        parts = []
        for subj in subjects:
            entries = cls.get_by_subject(session_id, subj)
            if entries:
                for e in entries:
                    fact_str = e["facts"][0] if e["facts"] else ""
                    if fact_str:
                        parts.append(f"{e['subject']} is {fact_str}.")
        if not parts:
            return None
        # Join naturally: "Rajesh is faculty. Pollock is doctor."
        return " ".join(parts)

    # ── Build context block for ML model ──────────────────────────────────────

    @classmethod
    def build_memory_context(cls, session_id: str) -> str:
        """Build a text block of known facts to prepend to QA context."""
        facts = cls.get_all(session_id)
        if not facts:
            return ""
        lines = ["[Known facts from this conversation:]"]
        for e in facts:
            lines.append(f"- {e['subject']} is {e['facts'][0]}")
        return "\n".join(lines)

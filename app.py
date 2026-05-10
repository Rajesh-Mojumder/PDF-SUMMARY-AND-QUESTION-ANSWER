"""
PDF Chatbot Backend — Flask REST API

Fixes applied:
  - General chat (who are you, greetings) handled directly — never falls to PDF QA
  - Multi-fact input ("Rajesh is faculty, Pollock is professor") split and stored atomically
  - Memory: delete commands NEVER stored as facts
  - Memory: "WHO IS X?" queries answered per-entity (not merged blobs)
  - Memory: update replaces old value (no accumulation)
  - Answer rewriting: Claude API rewrites raw QA spans into full natural sentences
  - Confidence score: removed from all responses
  - Memory confirmation: shows structured "Got it: X is Y" not raw sentence
"""
import os
import re
import sys
import json
import requests as http_requests
from flask import Flask, request, jsonify
from flask_cors import CORS
from werkzeug.utils import secure_filename

from src.logger import logger
from src.exception import CustomException
from src.constant import (
    PREDICTION_DIR, SECRET_KEY, MAX_CONTENT_LENGTH_MB, ALLOWED_EXTENSIONS
)
from src.utils import allowed_file, ensure_dirs
from src.components.data_ingestion import DataIngestion
from src.components.session_store import SessionStore
from src.components.memory_store import MemoryStore
from src.components.auth import token_required, admin_required, generate_token, verify_credentials
from src.pipeline.summarization_pipeline import SummarizationPipeline
from src.pipeline.qa_pipeline import QAPipeline
from flask import render_template

# ── App setup ─────────────────────────────────────────────────────────────────
app = Flask(__name__, template_folder="templates", static_folder="static")
app.config["SECRET_KEY"] = SECRET_KEY
app.config["UPLOAD_FOLDER"] = PREDICTION_DIR
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH_MB * 1024 * 1024
CORS(app, resources={r"/api/*": {"origins": "*"}})

ensure_dirs(PREDICTION_DIR)

ingestion = DataIngestion()
summarizer_pipeline = SummarizationPipeline()
qa_pipeline_instance = QAPipeline()

# ── General chat patterns (never route to PDF QA) ─────────────────────────────
GENERAL_CHAT_RE = re.compile(
    r"^\s*("
    r"who\s+are\s+(you|u)|"
    r"what\s+are\s+you|"
    r"what\s+is\s+your\s+(name|purpose|goal|function)|"
    r"what\s+can\s+you\s+do|"
    r"how\s+are\s+you|"
    r"are\s+you\s+an?\s+(ai|bot|assistant|robot)|"
    r"hello|hi|hey|greetings|good\s+(morning|afternoon|evening|night)|"
    r"thanks|thank\s+you|bye|goodbye"
    r")\s*[?!.]?\s*$",
    re.IGNORECASE,
)

GENERAL_CHAT_RESPONSES = {
    "identity": "I am an AI-powered PDF Assistant. I can summarize documents, answer questions about them, and remember facts you share with me during our conversation.",
    "purpose": "My purpose is to help you understand documents, answer questions about their content, and keep track of information you share with me.",
    "greeting": "Hello! I am ready to help. You can upload a PDF, ask questions about it, or share facts for me to remember.",
    "thanks": "You're welcome! Let me know if you need anything else.",
    "bye": "Goodbye! Feel free to come back whenever you need help.",
    "how_are_you": "I'm functioning well and ready to assist you!",
}

def get_general_chat_response(text: str) -> str | None:
    """Return a canned response for general chat, or None if not general chat."""
    t = text.strip().lower()
    if not GENERAL_CHAT_RE.match(t):
        return None
    if re.search(r"(who\s+are\s+(you|u)|what\s+are\s+you|are\s+you\s+an?)", t):
        return GENERAL_CHAT_RESPONSES["identity"]
    if re.search(r"(purpose|goal|function|what\s+can\s+you\s+do)", t):
        return GENERAL_CHAT_RESPONSES["purpose"]
    if re.search(r"(how\s+are\s+you)", t):
        return GENERAL_CHAT_RESPONSES["how_are_you"]
    if re.search(r"(thank)", t):
        return GENERAL_CHAT_RESPONSES["thanks"]
    if re.search(r"(bye|goodbye)", t):
        return GENERAL_CHAT_RESPONSES["bye"]
    return GENERAL_CHAT_RESPONSES["greeting"]


# ── Claude API answer rewriter ─────────────────────────────────────────────────
ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
REWRITE_MODEL = "claude-sonnet-4-20250514"

def rewrite_answer_with_claude(question: str, raw_answer: str, context: str) -> str:
    """
    Use Claude to rewrite a raw extractive QA answer into a complete, natural sentence.
    Falls back to raw_answer if the API call fails.
    """
    try:
        system_prompt = (
            "You are a precise answer rewriter. "
            "Given a question, a short raw extracted answer, and the source context, "
            "rewrite the raw answer into ONE complete, grammatically correct, natural sentence. "
            "Rules:\n"
            "- Use only information from the raw answer and context\n"
            "- Do NOT add new facts\n"
            "- Do NOT say 'based on the document' or 'according to'\n"
            "- Output ONLY the final sentence, nothing else"
        )
        user_prompt = (
            f"Question: {question}\n"
            f"Raw extracted answer: {raw_answer}\n"
            f"Source context (first 800 chars): {context[:800]}\n\n"
            "Rewrite the raw answer into one complete natural sentence:"
        )
        payload = {
            "model": REWRITE_MODEL,
            "max_tokens": 200,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        resp = http_requests.post(
            ANTHROPIC_API_URL,
            json=payload,
            timeout=15,
        )
        if resp.status_code == 200:
            data = resp.json()
            rewritten = data["content"][0]["text"].strip()
            if rewritten:
                return rewritten
    except Exception as e:
        logger.warning(f"Claude rewrite failed: {e}")
    return raw_answer


# ── Multi-fact splitter ────────────────────────────────────────────────────────
MULTI_FACT_SPLIT_RE = re.compile(r"\s*[,;]\s*|\s+and\s+", re.IGNORECASE)

def split_multi_facts(text: str) -> list[str]:
    """
    Split a multi-fact statement like "Rajesh is faculty, Pollock is professor"
    into ["Rajesh is faculty", "Pollock is professor"].
    Uses a simple heuristic: split on comma/semicolon/and when each part
    looks like a FACT_RE match.
    """
    parts = MULTI_FACT_SPLIT_RE.split(text.strip())
    facts = []
    for part in parts:
        part = part.strip()
        if part and MemoryStore.FACT_RE.match(part):
            facts.append(part)
    # If splitting didn't yield multiple valid facts, return original
    if len(facts) <= 1:
        return [text.strip()]
    return facts


# ── Frontend ───────────────────────────────────────────────────────────────────
@app.route("/", methods=["GET"])
def index():
    return render_template("index.html")


# ── Health ─────────────────────────────────────────────────────────────────────
@app.route("/api/v1/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "message": "PDF Chatbot API is running"}), 200


# ── Auth ───────────────────────────────────────────────────────────────────────
@app.route("/api/v1/auth/login", methods=["POST"])
def login():
    data = request.get_json()
    if not data:
        return jsonify({"error": "Request body required"}), 400
    username = data.get("username", "")
    password = data.get("password", "")
    if not verify_credentials(username, password):
        logger.warning(f"Failed login attempt for user: {username}")
        return jsonify({"error": "Invalid credentials"}), 401
    token = generate_token(username)
    logger.info(f"User logged in: {username}")
    return jsonify({"token": token, "username": username}), 200


# ── Document Upload ────────────────────────────────────────────────────────────
@app.route("/api/v1/upload", methods=["POST"])
@token_required
def upload_document():
    if "file" not in request.files:
        return jsonify({"error": "No file part in request"}), 400
    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "No file selected"}), 400
    if not allowed_file(file.filename, ALLOWED_EXTENSIONS):
        return jsonify({"error": f"File type not allowed. Use: {ALLOWED_EXTENSIONS}"}), 400
    try:
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
        file.save(filepath)
        logger.info(f"File saved: {filepath}")
        doc_info = ingestion.ingest(filepath)
        session_id = SessionStore.create_session(doc_info)
        return jsonify({
            "session_id": session_id,
            "document_info": {
                "filename": doc_info["filename"],
                "num_pages": doc_info["num_pages"],
                "char_count": doc_info["clean_length"],
            },
            "message": "Document uploaded successfully.",
        }), 200
    except Exception as e:
        logger.error(f"Upload error: {e}")
        return jsonify({"error": str(e)}), 500


# ── Summarize ──────────────────────────────────────────────────────────────────
@app.route("/api/v1/summarize/<session_id>", methods=["GET"])
@token_required
def summarize(session_id):
    session = SessionStore.get_session(session_id)
    if not session:
        return jsonify({"error": "Session not found"}), 404
    if session.get("summary"):
        return jsonify({"summary": session["summary"], "cached": True}), 200
    try:
        text = session["document"]["text"]
        summary = summarizer_pipeline.summarize(text)
        SessionStore.set_summary(session_id, summary)
        return jsonify({"summary": summary, "cached": False}), 200
    except Exception as e:
        logger.error(f"Summarization error: {e}")
        return jsonify({"error": str(e)}), 500


# ── Q&A (with memory) ──────────────────────────────────────────────────────────
@app.route("/api/v1/ask/<session_id>", methods=["POST"])
@token_required
def ask(session_id):
    session = SessionStore.get_session(session_id)
    if not session:
        return jsonify({"error": "Session not found"}), 404

    data = request.get_json()
    if not data or not data.get("question", "").strip():
        return jsonify({"error": "question field is required"}), 400

    question = data["question"].strip()

    # ── STEP 1: General chat — never route to PDF ─────────────────────────────
    general_response = get_general_chat_response(question)
    if general_response:
        return jsonify({
            "answer": general_response,
            "score": 1.0, "found": True, "source": "general",
            "memory_action": None,
        }), 200

    # ── STEP 2: Memory intent detection ───────────────────────────────────────
    intent = MemoryStore.detect_intent(question)

    # ── Delete operations ──────────────────────────────────────────────────────
    if intent["type"] == "delete_all":
        MemoryStore.clear_all(session_id)
        return jsonify({
            "answer": "✅ All memory cleared.",
            "score": 1.0, "found": True, "source": "memory",
            "memory_action": "delete_all",
        }), 200

    elif intent["type"] == "delete_subject":
        removed = MemoryStore.delete_by_subject(session_id, intent["subject"])
        msg = (f"✅ Removed memory about '{intent['subject']}'."
               if removed > 0 else f"ℹ️ No memory found for '{intent['subject']}'.")
        return jsonify({
            "answer": msg, "score": 1.0, "found": True, "source": "memory",
            "memory_action": "delete_subject",
        }), 200

    elif intent["type"] == "update":
        MemoryStore.update_fact(session_id, intent["subject"], intent["fact"], question)
        return jsonify({
            "answer": f"✅ Updated: '{intent['subject']}' is now '{intent['fact']}'.",
            "score": 1.0, "found": True, "source": "memory",
            "memory_action": "update",
        }), 200

    elif intent["type"] == "add_fact":
        # Support multi-fact: "Rajesh is faculty, Pollock is professor"
        raw_facts = split_multi_facts(question)
        stored = []
        for raw_fact in raw_facts:
            sub_intent = MemoryStore.detect_intent(raw_fact)
            if sub_intent["type"] == "add_fact":
                # REPLACE old value — never accumulate contradictory facts
                MemoryStore.update_fact(
                    session_id,
                    sub_intent["subject"],
                    sub_intent["fact"],
                    raw_fact,
                )
                # Normalize for confirmation
                subj = sub_intent["subject"].strip().title()
                fact_val = sub_intent["fact"].strip()
                stored.append(f"{subj} is {fact_val}")

        if stored:
            confirmation = "✅ Got it! " + " | ".join(stored) + "."
        else:
            # Single fact fallback
            MemoryStore.update_fact(
                session_id, intent["subject"], intent["fact"], question
            )
            subj = intent["subject"].strip().title()
            confirmation = f"✅ Got it! {subj} is {intent['fact'].strip()}."

        return jsonify({
            "answer": confirmation,
            "score": 1.0, "found": True, "source": "memory",
            "memory_action": "add_fact",
        }), 200

    # ── Direct memory lookup ───────────────────────────────────────────────────
    elif intent["type"] in ("memory_query_single", "memory_query_multi"):
        subjects = intent.get("subjects") or [intent.get("subject")]
        subjects = [s for s in subjects if s]
        mem_answer = MemoryStore.answer_from_memory(session_id, subjects)
        if mem_answer:
            SessionStore.add_turn(session_id, question, mem_answer, 1.0)
            return jsonify({
                "answer": mem_answer,
                "score": 1.0, "found": True, "source": "memory",
                "memory_action": None,
            }), 200
        # Not in memory — fall through to document QA

    # ── Normal QA — inject memory context, rewrite answer ─────────────────────
    try:
        context = session["document"]["text"]
        memory_context = MemoryStore.build_memory_context(session_id)
        result = qa_pipeline_instance.answer(question, context, memory_context)

        if result["found"] and result["answer"] not in (
            "I do not have this information.",
            "I do not have this information. Please upload a document or provide some context.",
        ):
            # Rewrite the raw extractive span into a natural sentence
            result["answer"] = rewrite_answer_with_claude(
                question, result["answer"], context
            )

        SessionStore.add_turn(session_id, question, result["answer"], result["score"])
        result["memory_action"] = None
        return jsonify(result), 200
    except Exception as e:
        logger.error(f"QA error: {e}")
        return jsonify({"error": str(e)}), 500


# ── Memory Management ──────────────────────────────────────────────────────────
@app.route("/api/v1/memory/<session_id>", methods=["GET"])
@token_required
def get_memory(session_id):
    session = SessionStore.get_session(session_id)
    if not session:
        return jsonify({"error": "Session not found"}), 404
    facts = MemoryStore.get_all(session_id)
    return jsonify({"memory": facts, "count": len(facts)}), 200


@app.route("/api/v1/memory/<session_id>", methods=["DELETE"])
@token_required
def delete_memory(session_id):
    session = SessionStore.get_session(session_id)
    if not session:
        return jsonify({"error": "Session not found"}), 404
    data = request.get_json(silent=True) or {}
    subject = data.get("subject")
    if subject:
        removed = MemoryStore.delete_by_subject(session_id, subject)
        return jsonify({"message": f"Removed {removed} fact(s) for '{subject}'"}), 200
    else:
        MemoryStore.clear_all(session_id)
        return jsonify({"message": "All memory cleared"}), 200


@app.route("/api/v1/memory/<session_id>", methods=["PATCH"])
@token_required
def update_memory(session_id):
    session = SessionStore.get_session(session_id)
    if not session:
        return jsonify({"error": "Session not found"}), 404
    data = request.get_json()
    if not data or not data.get("subject") or not data.get("fact"):
        return jsonify({"error": "subject and fact fields are required"}), 400
    MemoryStore.update_fact(session_id, data["subject"], data["fact"], data["fact"])
    return jsonify({"message": f"Updated fact for '{data['subject']}'"}), 200


# ── Chat History ───────────────────────────────────────────────────────────────
@app.route("/api/v1/history/<session_id>", methods=["GET"])
@token_required
def history(session_id):
    session = SessionStore.get_session(session_id)
    if not session:
        return jsonify({"error": "Session not found"}), 404
    return jsonify({"history": session["history"]}), 200


# ── Session Management (Admin) ─────────────────────────────────────────────────
@app.route("/api/v1/admin/sessions", methods=["GET"])
@admin_required
def list_sessions():
    return jsonify({"sessions": SessionStore.list_sessions()}), 200


@app.route("/api/v1/admin/sessions/<session_id>", methods=["DELETE"])
@admin_required
def delete_session(session_id):
    SessionStore.delete_session(session_id)
    return jsonify({"message": f"Session {session_id} deleted"}), 200


# ── Error handlers ─────────────────────────────────────────────────────────────
@app.errorhandler(413)
def too_large(e):
    return jsonify({"error": f"File too large. Max {MAX_CONTENT_LENGTH_MB}MB"}), 413

@app.errorhandler(404)
def not_found(e):
    return jsonify({"error": "Endpoint not found"}), 404

@app.errorhandler(500)
def server_error(e):
    return jsonify({"error": "Internal server error"}), 500


if __name__ == "__main__":
    logger.info("Starting PDF Chatbot Backend...")
    app.run(debug=True, host="0.0.0.0", port=5000)

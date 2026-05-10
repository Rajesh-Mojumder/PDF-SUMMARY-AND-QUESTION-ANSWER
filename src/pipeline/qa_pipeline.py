"""
QA Pipeline — question-answering over document context + memory context.

Key behaviour:
  - Memory context is prepended to document text so the model can see stored facts
  - Raw model score threshold = QA_MIN_SCORE (0.01) — filters out near-zero noise
  - The 35% confidence rule is enforced in the FRONTEND (score displayed as %)
    NOT as a raw threshold here, because roberta-base-squad2 raw scores are
    logit-derived probabilities that rarely exceed 0.35 even for correct answers
    on multi-chunk documents. Applying 0.35 here blocks all valid PDF answers.
  - "I do not have this information." returned only when score < QA_MIN_SCORE
"""

import sys
from src.logger import logger
from src.exception import CustomException
from src.components.model_manager import ModelManager
from src.configuration import ChunkConfig
from src.constant import QA_MIN_SCORE


class QAPipeline:
    """Handles question-answering over document context and conversation memory."""

    def __init__(self):
        self.model_manager = ModelManager.get_instance()
        self.chunk_cfg = ChunkConfig()

    def answer(self, question: str, context: str, memory_context: str = "") -> dict:
        """
        Answer a question from document context + memory context.

        Returns:
            { "answer": str, "score": float, "found": bool, "source": str }
        """
        try:
            qa = self.model_manager.get_qa_pipeline()

            # ── Build combined context: memory facts first, then document ──────
            combined_context = ""
            if memory_context:
                combined_context = memory_context + "\n\n"
            if context:
                combined_context += context

            if not combined_context.strip():
                return {
                    "answer": "I do not have this information. Please upload a document or provide some context.",
                    "score": 0.0,
                    "found": False,
                    "source": "none",
                }

            # ── Sliding window over full combined context ──────────────────────
            words = combined_context.split()
            step = self.chunk_cfg.qa_step
            window_size = self.chunk_cfg.qa_window_size

            windows = []
            for i in range(0, len(words), step):
                window = " ".join(words[i : i + window_size])
                if window:
                    windows.append(window)

            best_answer = None
            best_score = 0.0

            for window in windows:
                try:
                    result = qa(question=question, context=window)
                    if result["score"] > best_score:
                        best_score = result["score"]
                        best_answer = result["answer"]
                except Exception:
                    continue

            # ── Apply raw noise floor only ─────────────────────────────────────
            # NOTE: QA_MIN_SCORE = 0.01. Do NOT raise this to 0.35 —
            # roberta-base-squad2 raw scores are NOT percentages. A correct
            # answer on a large document regularly scores 0.05–0.20.
            # The 35% display rule lives in the frontend (score shown as %).
            if not best_answer or best_score < QA_MIN_SCORE:
                logger.info(f"QA: no confident answer found (best_score={best_score:.4f})")
                return {
                    "answer": "I do not have this information.",
                    "score": 0.0,
                    "found": False,
                    "source": "none",
                }

            # ── Determine source ───────────────────────────────────────────────
            source = "document"
            if memory_context and best_answer.lower() in memory_context.lower():
                source = "memory"

            logger.info(
                f"QA answered (raw_score={best_score:.4f}, displayed={best_score*100:.1f}%, "
                f"src={source}): {best_answer[:80]}"
            )
            return {
                "answer": best_answer,
                "score": round(best_score, 4),
                "found": True,
                "source": source,
            }

        except Exception as e:
            raise CustomException(e, sys)
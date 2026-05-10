"""
Summarization Pipeline — summarize documents with noise pre-cleaning.

Changes vs original:
  - deep_clean_text() removes OCR noise, header/footer garbage, non-ASCII junk
    before chunking, making summaries cleaner on scanned / low-quality PDFs
  - All original chunking + multi-pass summarization logic preserved
"""

import re
import sys
from src.logger import logger
from src.exception import CustomException
from src.utils import chunk_text
from src.components.model_manager import ModelManager
from src.configuration import SummaryConfig, ChunkConfig


def deep_clean_text(text: str) -> str:
    """
    Aggressively clean noisy PDF/OCR text before summarisation.

    Steps:
      1. Strip non-printable / non-ASCII control characters
      2. Remove lines that are mostly non-alpha (headers, footers, page numbers,
         table rules, watermarks)
      3. Collapse runs of whitespace / newlines
      4. Remove lone single characters on their own lines (OCR fragments)
    """
    # 1. Drop non-printable chars (keep common punctuation + whitespace)
    text = re.sub(r'[^\x20-\x7E\n\r\t]', ' ', text)

    # 2. Remove repeated special-char sequences (table borders, separators)
    text = re.sub(r'[-=_|*#~]{4,}', ' ', text)

    # 3. Remove lines with very low alpha ratio (page numbers, headers, footers)
    cleaned_lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        alpha_count = sum(c.isalpha() for c in stripped)
        # Keep line if >30% of characters are letters OR line is short punctuation
        if len(stripped) == 0 or (alpha_count / len(stripped)) >= 0.30 or len(stripped) < 4:
            cleaned_lines.append(stripped)

    text = " ".join(cleaned_lines)

    # 4. Collapse whitespace
    text = re.sub(r'\s+', ' ', text).strip()

    return text


class SummarizationPipeline:
    """Handles document summarization with noise-resilient pre-processing."""

    def __init__(self):
        self.model_manager = ModelManager.get_instance()
        self.summary_cfg = SummaryConfig()
        self.chunk_cfg = ChunkConfig()

    def summarize(self, text: str) -> str:
        """Summarize a full document (handles noisy/scanned PDF text)."""
        try:
            # Deep-clean before chunking — handles OCR noise, headers, footers
            text = deep_clean_text(text)
            if not text:
                return "The document appears to be empty or could not be read clearly."

            summarizer = self.model_manager.get_summarizer()
            chunks = chunk_text(
                text,
                self.chunk_cfg.chunk_size,
                self.chunk_cfg.chunk_overlap,
            )
            logger.info(f"Summarizing {len(chunks)} chunks (after noise cleaning)")

            chunk_summaries = []
            for i, chunk in enumerate(chunks[: self.chunk_cfg.max_summary_chunks]):
                logger.info(f"Summarizing chunk {i + 1}")
                # Guard: skip chunks that are too short for the model
                if len(chunk.split()) < 20:
                    logger.info(f"Skipping chunk {i + 1} — too short")
                    continue
                result = summarizer(
                    chunk,
                    max_length=self.summary_cfg.max_length,
                    min_length=self.summary_cfg.min_length,
                    do_sample=False,
                )
                chunk_summaries.append(result[0]["summary_text"])

            if not chunk_summaries:
                return "Could not generate a meaningful summary from this document."

            if len(chunk_summaries) == 1:
                return chunk_summaries[0]

            combined = " ".join(chunk_summaries)
            logger.info("Creating final combined summary")
            final = summarizer(
                combined,
                max_length=self.summary_cfg.final_max_length,
                min_length=self.summary_cfg.final_min_length,
                do_sample=False,
            )
            return final[0]["summary_text"]

        except Exception as e:
            raise CustomException(e, sys)

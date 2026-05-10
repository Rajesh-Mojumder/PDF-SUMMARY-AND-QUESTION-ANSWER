import sys
import os
from PyPDF2 import PdfReader
from src.logger import logger
from src.exception import CustomException
from src.utils import clean_text


class DataIngestion:
    """Handles PDF and text file ingestion."""

    def extract_from_pdf(self, file_path: str) -> dict:
        """Extract and clean text from a PDF file."""
        try:
            logger.info(f"Extracting text from PDF: {file_path}")
            reader = PdfReader(file_path)
            raw_text = ""

            for page in reader.pages:
                page_text = page.extract_text()
                if page_text:
                    raw_text += page_text + " "

            cleaned = clean_text(raw_text)
            num_pages = len(reader.pages)

            logger.info(f"Extracted {num_pages} pages, {len(cleaned)} chars")
            return {
                "text": cleaned,
                "num_pages": num_pages,
                "raw_length": len(raw_text),
                "clean_length": len(cleaned),
                "filename": os.path.basename(file_path),
            }
        except Exception as e:
            raise CustomException(e, sys)

    def extract_from_txt(self, file_path: str) -> dict:
        """Extract text from a plain text file."""
        try:
            logger.info(f"Extracting text from TXT: {file_path}")
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                raw_text = f.read()
            cleaned = clean_text(raw_text)
            return {
                "text": cleaned,
                "num_pages": 1,
                "raw_length": len(raw_text),
                "clean_length": len(cleaned),
                "filename": os.path.basename(file_path),
            }
        except Exception as e:
            raise CustomException(e, sys)

    def ingest(self, file_path: str) -> dict:
        """Auto-detect file type and extract text."""
        ext = file_path.rsplit(".", 1)[-1].lower()
        if ext == "pdf":
            return self.extract_from_pdf(file_path)
        elif ext == "txt":
            return self.extract_from_txt(file_path)
        else:
            raise ValueError(f"Unsupported file type: {ext}")

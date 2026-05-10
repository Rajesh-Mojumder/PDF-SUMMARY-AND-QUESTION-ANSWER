import re
import os
import sys
from src.logger import logger
from src.exception import CustomException


def clean_text(raw_text: str) -> str:
    """Clean extracted raw text."""
    try:
        text = re.sub(r'[\$\%\&\(\)_]{3,}', ' ', raw_text)
        text = re.sub(r'\s+', ' ', text).strip()
        return text
    except Exception as e:
        raise CustomException(e, sys)


def chunk_text(text: str, chunk_size: int = 400, overlap: int = 50) -> list:
    """Split text into overlapping word chunks."""
    try:
        words = text.split()
        chunks = []
        for i in range(0, len(words), chunk_size - overlap):
            chunk = words[i:i + chunk_size]
            if len(chunk) > 30:
                chunks.append(' '.join(chunk))
        logger.info(f"Text chunked into {len(chunks)} chunks")
        return chunks
    except Exception as e:
        raise CustomException(e, sys)


def allowed_file(filename: str, allowed_extensions: set) -> bool:
    """Check if file extension is allowed."""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in allowed_extensions


def ensure_dirs(*dirs):
    """Create directories if they don't exist."""
    for d in dirs:
        os.makedirs(d, exist_ok=True)

from dataclasses import dataclass
from src.constant import *


@dataclass
class ModelConfig:
    qa_model_name: str = QA_MODEL_NAME
    summarizer_model_name: str = SUMMARIZER_MODEL_NAME


@dataclass
class ChunkConfig:
    chunk_size: int = CHUNK_SIZE
    chunk_overlap: int = CHUNK_OVERLAP
    qa_window_size: int = QA_WINDOW_SIZE
    qa_step: int = QA_STEP
    max_summary_chunks: int = MAX_SUMMARY_CHUNKS


@dataclass
class SummaryConfig:
    max_length: int = SUMMARY_MAX_LENGTH
    min_length: int = SUMMARY_MIN_LENGTH
    final_max_length: int = FINAL_SUMMARY_MAX_LENGTH
    final_min_length: int = FINAL_SUMMARY_MIN_LENGTH


@dataclass
class AppConfig:
    upload_folder: str = PREDICTION_DIR
    allowed_extensions: set = None
    max_content_length_mb: int = MAX_CONTENT_LENGTH_MB
    secret_key: str = SECRET_KEY

    def __post_init__(self):
        if self.allowed_extensions is None:
            self.allowed_extensions = ALLOWED_EXTENSIONS

import sys
from transformers import pipeline
from src.logger import logger
from src.exception import CustomException
from src.configuration import ModelConfig


class ModelManager:
    """Lazy-loads and caches HuggingFace models."""

    _instance = None
    _summarizer = None
    _qa_pipeline = None
    _config = ModelConfig()

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def get_summarizer(self):
        if self._summarizer is None:
            try:
                logger.info(f"Loading summarizer: {self._config.summarizer_model_name}")
                self._summarizer = pipeline(
                    "summarization",
                    model=self._config.summarizer_model_name,
                    device=-1,
                )
                logger.info("Summarizer loaded successfully")
            except Exception as e:
                raise CustomException(e, sys)
        return self._summarizer

    def get_qa_pipeline(self):
        if self._qa_pipeline is None:
            try:
                logger.info(f"Loading QA model: {self._config.qa_model_name}")
                self._qa_pipeline = pipeline(
                    "question-answering",
                    model=self._config.qa_model_name,
                    device=-1,
                )
                logger.info("QA model loaded successfully")
            except Exception as e:
                raise CustomException(e, sys)
        return self._qa_pipeline

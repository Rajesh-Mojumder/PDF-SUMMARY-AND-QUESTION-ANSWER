import os

# Directories
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT_DIR, "data")
RAW_DATA_DIR = os.path.join(DATA_DIR, "raw")
PROCESSED_DATA_DIR = os.path.join(DATA_DIR, "processed")
ARTIFACTS_DIR = os.path.join(ROOT_DIR, "artifacts")
PREDICTION_DIR = os.path.join(ROOT_DIR, "prediction_test_file")
LOG_DIR = os.path.join(ROOT_DIR, "logs")

# Model names
QA_MODEL_NAME = "deepset/roberta-base-squad2"
SUMMARIZER_MODEL_NAME = "facebook/bart-large-cnn"

# Chunking
CHUNK_SIZE = 400          # words per chunk
CHUNK_OVERLAP = 50        # overlap words
QA_WINDOW_SIZE = 400      # words per QA window
QA_STEP = 200             # sliding window step
MAX_SUMMARY_CHUNKS = 6

# Summarization params
SUMMARY_MAX_LENGTH = 120
SUMMARY_MIN_LENGTH = 30
FINAL_SUMMARY_MAX_LENGTH = 200
FINAL_SUMMARY_MIN_LENGTH = 60

# QA threshold — raw model score floor (extractive QA scores are NOT percentages;
# a roberta score of 0.05 can still be a correct answer).
# The 35% rule is applied to the *displayed* confidence in the frontend.
QA_MIN_SCORE = 0.01

# Upload settings
ALLOWED_EXTENSIONS = {"pdf", "txt"}
MAX_CONTENT_LENGTH_MB = 50

# Auth (simple token-based for demo)
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "admin123"   # Change in production!
SECRET_KEY = "your-secret-key-change-in-production"

# API
API_VERSION = "v1"

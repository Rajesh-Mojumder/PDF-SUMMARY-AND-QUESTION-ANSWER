# 📄 PDF Chatbot — AI-Powered Q&A System

> Upload PDFs, ask questions, get intelligent answers — powered by HuggingFace models (FREE, no API keys needed).

---

## 🏗️ Project Structure

```
ml-project/
├── notebooks/                  # Google Colab notebook
├── data/
│   ├── raw/                    # Original uploaded documents
│   └── processed/              # Cleaned text cache
├── artifacts/                  # Saved model artifacts
├── src/
│   ├── components/
│   │   ├── data_ingestion.py   # PDF/TXT text extraction
│   │   ├── model_manager.py    # HuggingFace model loader (lazy/cached)
│   │   ├── session_store.py    # In-memory conversation memory
│   │   └── auth.py             # JWT authentication
│   ├── configuration/          # Config dataclasses
│   ├── constant/               # App-wide constants
│   ├── pipeline/
│   │   ├── summarization_pipeline.py
│   │   └── qa_pipeline.py
│   ├── utils/                  # Helper functions
│   ├── logger.py               # Custom file+console logger
│   └── exception.py            # Custom exception class
├── templates/
│   └── index.html              # Chat frontend
├── static/
│   ├── css/style.css
│   └── js/app.js
├── prediction_test_file/       # Upload folder
├── app.py                      # Flask REST API
├── Dockerfile
├── setup.py
├── requirements.txt
└── README.md
```

---

## 🚀 Quick Start

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Run the server
```bash
python app.py
```

### 3. Open in browser
```
http://localhost:5000
```

### 4. Login
- **Username:** `admin`
- **Password:** `admin123`

---

## 🔌 API Reference

All endpoints are prefixed with `/api/v1`.

### Auth
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/auth/login` | Get JWT token |

**Request body:**
```json
{ "username": "admin", "password": "admin123" }
```
**Response:**
```json
{ "token": "<jwt>", "username": "admin" }
```

---

### Document Upload
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/upload` | Bearer token | Upload PDF or TXT |

**Form data:** `file` (multipart)  
**Response:**
```json
{
  "session_id": "uuid",
  "document_info": { "filename": "...", "num_pages": 5, "char_count": 12000 },
  "message": "Document uploaded successfully."
}
```

---

### Summarize
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/summarize/{session_id}` | Bearer token | Summarize document |

**Response:**
```json
{ "summary": "...", "cached": false }
```

---

### Ask a Question
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/ask/{session_id}` | Bearer token | Q&A over document |

**Request body:**
```json
{ "question": "What is this document about?" }
```
**Response:**
```json
{ "answer": "...", "score": 0.93, "found": true }
```

---

### Conversation History
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/history/{session_id}` | Bearer token | Get chat history |

---

### Admin Endpoints
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/admin/sessions` | Admin token | List all sessions |
| DELETE | `/admin/sessions/{id}` | Admin token | Delete a session |

---

## 🐳 Docker

```bash
docker build -t pdf-chatbot .
docker run -p 5000:5000 pdf-chatbot
```

---

## 🧠 Models Used (Free, No API Keys)

| Task | Model |
|------|-------|
| Summarization | `facebook/bart-large-cnn` |
| Q&A | `deepset/roberta-base-squad2` |
| PDF Extraction | `PyPDF2` |

Models are downloaded automatically from HuggingFace on first use and cached locally.

---

## ⚙️ Configuration

Edit `src/constant/__init__.py` to change:
- Model names
- Chunk sizes
- Admin credentials (change `ADMIN_PASSWORD`!)
- Max upload size
- JWT secret key

---

## 📓 Google Colab Notebook

The original experiment notebook is in `notebooks/PDF_Summarizer_QA.ipynb`.  
Open it in Google Colab to run the models without any local setup.

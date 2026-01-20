# Annual Report Copilot - Backend

A RAG (Retrieval-Augmented Generation) system for analyzing company annual reports.

## How It Works

```
┌─────────────┐     ┌─────────────────┐     ┌──────────────┐
│  Upload PDF │ ──► │ Extract & Chunk │ ──► │ Store in     │
│             │     │ Text            │     │ Pinecone     │
└─────────────┘     └─────────────────┘     └──────────────┘

┌─────────────┐     ┌─────────────────┐     ┌──────────────┐     ┌────────────┐
│ Ask Question│ ──► │ Find Similar    │ ──► │ Send to      │ ──► │ Get Answer │
│             │     │ Chunks          │     │ Claude       │     │            │
└─────────────┘     └─────────────────┘     └──────────────┘     └────────────┘
```

## Files Overview

| File | What It Does |
|------|--------------|
| `config.py` | Loads API keys from .env file |
| `pdf_processor.py` | Extracts text from PDFs and splits into chunks |
| `embeddings.py` | Converts text to vectors and stores in Pinecone |
| `rag_chain.py` | Connects retrieval + Claude to answer questions |
| `main.py` | FastAPI server with upload/ask endpoints |

## Quick Start

### 1. Install Dependencies
```bash
cd backend
pip install -r requirements.txt
```

### 2. Set Up Environment
```bash
copy .env.example .env
# Then edit .env with your real API keys
```

### 3. Run the Server
```bash
uvicorn main:app --reload
```

Server starts at: http://localhost:8000

### 4. Test It Out

**Check server is running:**
Open http://localhost:8000/health in your browser

**Upload a PDF (using curl or the docs UI):**
Open http://localhost:8000/docs for interactive API testing

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Check if server is running |
| `/upload` | POST | Upload a PDF annual report |
| `/ask` | POST | Ask a question about your reports |
| `/reports` | GET | List all uploaded reports |

## Example Usage

### Upload a Report
```bash
curl -X POST "http://localhost:8000/upload" \
  -F "file=@Apple_Annual_Report_2023.pdf"
```

### Ask a Question
```bash
curl -X POST "http://localhost:8000/ask" \
  -H "Content-Type: application/json" \
  -d '{"question": "What was the total revenue?"}'
```

## Folder Structure

```
Annual Report Copilot/
├── backend/
│   ├── config.py           # Environment configuration
│   ├── pdf_processor.py    # PDF text extraction
│   ├── embeddings.py       # Vector storage (Pinecone)
│   ├── rag_chain.py        # Question answering (Claude)
│   ├── main.py             # FastAPI server
│   ├── requirements.txt    # Python dependencies
│   ├── .env.example        # Template for API keys
│   └── .env                # Your actual API keys (don't commit!)
└── data/
    └── reports/            # Uploaded PDFs stored here
```

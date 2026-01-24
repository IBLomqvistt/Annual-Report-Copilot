# Building Your First RAG System: Annual Report Analyzer
## A Complete Guide for Non-Technical Founders

---

## Part 1: Understanding RAG (The Concepts)

### What is RAG?

**RAG = Retrieval-Augmented Generation**

Think of it like this:
- **Without RAG**: You ask Claude a question, and it answers from memory (training data)
- **With RAG**: You ask a question, the system first *retrieves* relevant documents, then Claude answers *using those specific documents*

It's like the difference between:
- Asking someone a question from memory
- Asking them the same question while they have the relevant files open in front of them

### Why RAG Matters for Annual Reports

Annual reports contain:
- Financial data that changes yearly
- Company-specific terminology
- Proprietary information Claude wasn't trained on
- Recent information past Claude's training cutoff

RAG lets you "teach" Claude about these documents on the fly.

### The RAG Pipeline (Visual)

```
┌─────────────────────────────────────────────────────────────────┐
│                     YOUR RAG SYSTEM                             │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  1. INGESTION (One-time per document)                          │
│  ┌──────────┐    ┌──────────┐    ┌──────────┐    ┌──────────┐  │
│  │  PDF     │ -> │  Text    │ -> │  Chunks  │ -> │ Vectors  │  │
│  │ Reports  │    │ Extract  │    │ (Split)  │    │ (Embed)  │  │
│  └──────────┘    └──────────┘    └──────────┘    └──────────┘  │
│                                                        │        │
│                                                        v        │
│                                               ┌──────────────┐  │
│                                               │   Vector     │  │
│                                               │   Database   │  │
│                                               └──────────────┘  │
│                                                        ^        │
│  2. RETRIEVAL (Every query)                           │        │
│  ┌──────────┐    ┌──────────┐    ┌──────────┐        │        │
│  │  User    │ -> │  Query   │ -> │  Search  │ -------┘        │
│  │ Question │    │  Vector  │    │ Similar  │                  │
│  └──────────┘    └──────────┘    └──────────┘                  │
│                                       │                         │
│                                       v                         │
│  3. GENERATION                  ┌──────────┐                    │
│                                 │ Relevant │                    │
│  ┌──────────┐    ┌──────────┐  │  Chunks  │                    │
│  │  Claude  │ <- │  Prompt  │ <┴──────────┘                    │
│  │ Response │    │ + Context│                                   │
│  └──────────┘    └──────────┘                                   │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### Key Concepts Explained Simply

| Concept | Simple Explanation | Real Example |
|---------|-------------------|--------------|
| **Embedding** | Converting text to numbers (vectors) that capture meaning | "revenue grew" → [0.2, 0.8, 0.1, ...] |
| **Vector** | A list of numbers representing text meaning | [0.2, 0.8, 0.1, -0.3, ...] (1536 numbers) |
| **Chunking** | Splitting documents into digestible pieces | A 100-page PDF → 500 chunks of ~500 words |
| **Vector DB** | Database optimized for finding similar vectors | "Find chunks similar to 'cloud revenue'" |
| **Similarity Search** | Finding chunks whose vectors are close to query | Query about margins → retrieves margin discussion sections |

---

## Part 2: The Architecture

### System Components

```
┌─────────────────────────────────────────────────────────────────────┐
│                        FRONTEND (React)                              │
│  ┌─────────────────────────────────────────────────────────────┐    │
│  │  • Company selector (Databricks, Snowflake, etc.)           │    │
│  │  • Chat interface                                            │    │
│  │  • Upload new reports button                                 │    │
│  │  • Source citations display                                  │    │
│  └─────────────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                        BACKEND (Python/FastAPI)                      │
│  ┌─────────────────────────────────────────────────────────────┐    │
│  │  Endpoints:                                                  │    │
│  │  • POST /ingest - Process new PDF                           │    │
│  │  • POST /chat - Handle questions                            │    │
│  │  • GET /companies - List tracked companies                  │    │
│  └─────────────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                    ┌───────────────┼───────────────┐
                    ▼               ▼               ▼
            ┌─────────────┐ ┌─────────────┐ ┌─────────────┐
            │   Claude    │ │  Pinecone   │ │  Supabase   │
            │    API      │ │ (Vectors)   │ │  (Files)    │
            │             │ │             │ │             │
            │ Generation  │ │  Retrieval  │ │   Storage   │
            └─────────────┘ └─────────────┘ └─────────────┘
```

### Tech Stack Choices (Recommended for Beginners)

| Component | Tool | Why |
|-----------|------|-----|
| **Frontend** | React (via Lovable) | You already know it! |
| **Backend** | Python + FastAPI | Simple, great AI libraries |
| **Vector DB** | Pinecone (free tier) | Easiest setup, no infrastructure |
| **LLM** | Claude API | Best reasoning for analysis |
| **Embeddings** | OpenAI ada-002 | Industry standard, cheap |
| **PDF Processing** | PyMuPDF | Reliable text extraction |
| **Framework** | LangChain | Connects everything together |
| **Deployment** | Railway or Render | Simple, cheap hosting |

### Alternative: The "No Backend" Stack

For an even simpler MVP, you could use:
- **Supabase** with pgvector (vectors + storage in one)
- **Edge Functions** instead of a separate backend
- Everything talks directly to Supabase

---

## Part 3: The MVP Roadmap

### Phase 0: Learning Sprint (1-2 days)
**Goal**: Understand RAG by doing it manually first

### Phase 1: Basic RAG Pipeline (3-5 days)
**Goal**: Upload a PDF, ask questions about it

### Phase 2: Multi-Document System (5-7 days)
**Goal**: Track multiple companies, compare reports

### Phase 3: Automation (3-5 days)
**Goal**: Auto-fetch new annual reports

### Phase 4: Polish & Deploy (3-5 days)
**Goal**: Production-ready system

---

## Part 4: Phase 0 - Learning Sprint

### 4.1 Do RAG Manually First (No Code!)

Before building anything, understand the flow by doing it manually:

**Step 1: Get a sample annual report**
- Download Databricks' latest investor presentation or an annual report PDF

**Step 2: Manual chunking**
- Open the PDF, copy 3-4 interesting sections (500-800 words each)
- Paste them into a text file

**Step 3: Manual RAG with Claude**
- Go to Claude and use this prompt:

```
I'm going to give you excerpts from Databricks' annual report. 
When I ask questions, ONLY use information from these excerpts.
If the answer isn't in the excerpts, say "Not found in provided documents."

---DOCUMENT EXCERPTS---
[Paste your 3-4 sections here]
---END EXCERPTS---

Now I'll ask questions. Ready?
```

**Step 4: Test it**
- Ask: "What was Databricks' revenue growth?"
- Ask: "Who are their main competitors?" 
- Ask something NOT in your excerpts

**What you learned**: This is exactly what RAG does, just automated!

### 4.2 Try a No-Code RAG Tool

Use **Verba by Weaviate** or **AnythingLLM** to see RAG in action:

1. Download AnythingLLM (free, runs locally)
2. Add your API keys (OpenAI/Anthropic)
3. Upload your PDF
4. Chat with it

This shows you the end result before you build it.

---

## Part 5: Phase 1 - Building Basic RAG

### 5.1 Project Setup

Create this folder structure:
```
annual-report-rag/
├── backend/
│   ├── main.py           # FastAPI server
│   ├── rag.py            # RAG logic
│   ├── requirements.txt  
│   └── .env              # API keys
├── frontend/             # We'll use Lovable for this
└── data/
    └── reports/          # Store PDFs here
```

### 5.2 Backend Requirements

Create `requirements.txt`:
```
fastapi==0.109.0
uvicorn==0.27.0
python-multipart==0.0.6
langchain==0.1.0
langchain-anthropic==0.1.1
langchain-openai==0.0.5
langchain-pinecone==0.0.3
pinecone-client==3.0.0
pymupdf==1.23.8
python-dotenv==1.0.0
```

### 5.3 Environment Variables

Create `.env`:
```
ANTHROPIC_API_KEY=your_anthropic_key
OPENAI_API_KEY=your_openai_key  
PINECONE_API_KEY=your_pinecone_key
PINECONE_INDEX=annual-reports
```

### 5.4 The Core RAG Code

Here's `rag.py` - the heart of your system:

```python
"""
RAG Pipeline for Annual Reports
This file handles: PDF processing, chunking, embedding, retrieval, and generation
"""

import os
from dotenv import load_dotenv
import fitz  # PyMuPDF
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings
from langchain_pinecone import PineconeVectorStore
from langchain_anthropic import ChatAnthropic
from pinecone import Pinecone

load_dotenv()

# Initialize clients
pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))
embeddings = OpenAIEmbeddings(model="text-embedding-ada-002")
llm = ChatAnthropic(model="claude-sonnet-4-20250514", max_tokens=4096)

# Text splitter configuration
text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=1000,      # ~250 words per chunk
    chunk_overlap=200,    # Overlap to maintain context
    separators=["\n\n", "\n", ". ", " ", ""]
)


def extract_text_from_pdf(pdf_path: str) -> str:
    """Extract all text from a PDF file."""
    doc = fitz.open(pdf_path)
    text = ""
    for page in doc:
        text += page.get_text()
    doc.close()
    return text


def process_and_store_document(
    pdf_path: str, 
    company_name: str, 
    report_year: str
) -> dict:
    """
    Full ingestion pipeline:
    1. Extract text from PDF
    2. Split into chunks
    3. Create embeddings
    4. Store in Pinecone
    """
    # Step 1: Extract text
    print(f"Extracting text from {pdf_path}...")
    raw_text = extract_text_from_pdf(pdf_path)
    
    # Step 2: Split into chunks
    print("Splitting into chunks...")
    chunks = text_splitter.split_text(raw_text)
    
    # Step 3: Prepare metadata for each chunk
    # This metadata helps filter and cite sources later
    documents = []
    for i, chunk in enumerate(chunks):
        documents.append({
            "text": chunk,
            "metadata": {
                "company": company_name,
                "year": report_year,
                "chunk_index": i,
                "source": pdf_path
            }
        })
    
    # Step 4: Store in Pinecone with embeddings
    print(f"Storing {len(chunks)} chunks in vector database...")
    index_name = os.getenv("PINECONE_INDEX")
    
    vectorstore = PineconeVectorStore.from_texts(
        texts=[d["text"] for d in documents],
        embedding=embeddings,
        index_name=index_name,
        metadatas=[d["metadata"] for d in documents]
    )
    
    return {
        "status": "success",
        "chunks_created": len(chunks),
        "company": company_name,
        "year": report_year
    }


def query_reports(
    question: str, 
    company_filter: str = None,
    top_k: int = 5
) -> dict:
    """
    RAG query pipeline:
    1. Convert question to vector
    2. Search for similar chunks
    3. Generate answer with Claude using retrieved context
    """
    # Connect to existing index
    index_name = os.getenv("PINECONE_INDEX")
    vectorstore = PineconeVectorStore(
        index_name=index_name,
        embedding=embeddings
    )
    
    # Step 1 & 2: Search for relevant chunks
    # Optionally filter by company
    search_kwargs = {"k": top_k}
    if company_filter:
        search_kwargs["filter"] = {"company": company_filter}
    
    retriever = vectorstore.as_retriever(search_kwargs=search_kwargs)
    relevant_docs = retriever.invoke(question)
    
    # Step 3: Build prompt with retrieved context
    context = "\n\n---\n\n".join([
        f"[Source: {doc.metadata.get('company', 'Unknown')} - {doc.metadata.get('year', 'Unknown')}]\n{doc.page_content}"
        for doc in relevant_docs
    ])
    
    prompt = f"""You are an expert financial analyst assistant. Answer the question 
based ONLY on the following excerpts from annual reports. If the information isn't 
in the excerpts, say "I couldn't find this information in the available reports."

Always cite which company and year your information comes from.

---ANNUAL REPORT EXCERPTS---
{context}
---END EXCERPTS---

Question: {question}

Provide a detailed, analytical answer:"""

    # Step 4: Generate response with Claude
    response = llm.invoke(prompt)
    
    return {
        "answer": response.content,
        "sources": [
            {
                "company": doc.metadata.get("company"),
                "year": doc.metadata.get("year"),
                "excerpt": doc.page_content[:200] + "..."
            }
            for doc in relevant_docs
        ]
    }
```

### 5.5 The API Server

Here's `main.py` - your FastAPI server:

```python
"""
FastAPI server for Annual Report RAG
Endpoints for uploading reports and asking questions
"""

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import os
import shutil
from rag import process_and_store_document, query_reports

app = FastAPI(title="Annual Report RAG API")

# Allow frontend to connect
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify your frontend URL
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Request/Response models
class ChatRequest(BaseModel):
    question: str
    company_filter: str = None

class ChatResponse(BaseModel):
    answer: str
    sources: list

class IngestResponse(BaseModel):
    status: str
    chunks_created: int
    company: str
    year: str


@app.get("/")
def root():
    return {"status": "Annual Report RAG API is running"}


@app.post("/ingest", response_model=IngestResponse)
async def ingest_report(
    file: UploadFile = File(...),
    company: str = None,
    year: str = None
):
    """
    Upload and process a new annual report PDF.
    
    - file: The PDF file to process
    - company: Company name (e.g., "Databricks")
    - year: Report year (e.g., "2023")
    """
    if not file.filename.endswith('.pdf'):
        raise HTTPException(400, "Only PDF files are supported")
    
    if not company or not year:
        raise HTTPException(400, "Company and year are required")
    
    # Save uploaded file
    upload_dir = "data/reports"
    os.makedirs(upload_dir, exist_ok=True)
    file_path = os.path.join(upload_dir, f"{company}_{year}.pdf")
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    # Process and store in vector database
    result = process_and_store_document(file_path, company, year)
    
    return IngestResponse(**result)


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Ask a question about the annual reports.
    
    - question: Your question
    - company_filter: Optional - only search this company's reports
    """
    result = query_reports(
        question=request.question,
        company_filter=request.company_filter
    )
    
    return ChatResponse(**result)


@app.get("/companies")
async def list_companies():
    """List all companies with ingested reports."""
    # In production, query your database for this
    # For MVP, scan the data directory
    upload_dir = "data/reports"
    if not os.path.exists(upload_dir):
        return {"companies": []}
    
    files = os.listdir(upload_dir)
    companies = set()
    for f in files:
        if f.endswith('.pdf'):
            company = f.rsplit('_', 1)[0]  # Extract company name
            companies.add(company)
    
    return {"companies": list(companies)}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
```

### 5.6 Claude Code Commands to Build This

Open Claude Code in your project directory and use these prompts:

**Prompt 1: Setup**
```
Create a new Python project for a RAG system that analyzes annual reports.
Set up the folder structure with backend/, frontend/, and data/reports/ directories.
Create requirements.txt with FastAPI, LangChain, Pinecone, PyMuPDF, and Anthropic SDK.
```

**Prompt 2: Implement RAG**
```
Create rag.py that:
1. Extracts text from PDFs using PyMuPDF
2. Chunks text using LangChain's RecursiveCharacterTextSplitter (1000 chars, 200 overlap)
3. Stores chunks in Pinecone with company/year metadata
4. Implements a query function that retrieves relevant chunks and generates answers with Claude

Use environment variables for API keys.
```

**Prompt 3: Create API**
```
Create main.py FastAPI server with:
- POST /ingest endpoint that accepts PDF upload, company name, and year
- POST /chat endpoint that takes a question and optional company filter
- GET /companies endpoint to list ingested companies
- CORS middleware enabled
```

**Prompt 4: Test it**
```
Help me test the system:
1. Create a Pinecone index called "annual-reports" (dimension 1536 for ada-002)
2. Download a sample annual report PDF
3. Test the /ingest endpoint
4. Test the /chat endpoint with a question
```

---

## Part 6: Phase 2 - Frontend & Multi-Company

### 6.1 Lovable Prompt for Frontend

Use this in Lovable to create your chat interface:

```
Create a modern React app for an "Annual Report Analyzer" with:

1. Header with app title and subtitle "AI-powered annual report analysis"

2. Left sidebar showing:
   - List of companies with checkboxes (Databricks, Snowflake, Palantir, etc.)
   - "Upload Report" button that opens a modal
   - Upload modal has: file input, company name field, year field, submit button

3. Main chat area with:
   - Message history display (user messages on right, AI on left)
   - AI messages should show source citations at the bottom
   - Text input at bottom with send button
   - Loading spinner when waiting for response

4. Use a clean, professional design with a blue/gray color scheme

The app should call these API endpoints:
- POST http://localhost:8000/chat with {question, company_filter}
- POST http://localhost:8000/ingest with FormData (file, company, year)
- GET http://localhost:8000/companies

Store chat history in local state. Show company sources under each AI response.
```

### 6.2 Key Frontend Components

Your app should have:

```
src/
├── components/
│   ├── ChatMessage.jsx      # Individual message bubble
│   ├── ChatInput.jsx        # Input field + send button
│   ├── CompanyList.jsx      # Sidebar with companies
│   ├── UploadModal.jsx      # PDF upload form
│   └── SourceCitation.jsx   # Shows sources under AI response
├── pages/
│   └── Home.jsx             # Main layout
├── services/
│   └── api.js               # API call functions
└── App.jsx
```

### 6.3 Sample API Service

```javascript
// src/services/api.js
const API_BASE = 'http://localhost:8000';

export async function sendMessage(question, companyFilter = null) {
  const response = await fetch(`${API_BASE}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, company_filter: companyFilter })
  });
  return response.json();
}

export async function uploadReport(file, company, year) {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('company', company);
  formData.append('year', year);
  
  const response = await fetch(`${API_BASE}/ingest`, {
    method: 'POST',
    body: formData
  });
  return response.json();
}

export async function getCompanies() {
  const response = await fetch(`${API_BASE}/companies`);
  return response.json();
}
```

---

## Part 7: Phase 3 - Automation (Auto-Fetch Reports)

### 7.1 Report Sources

Where to find annual reports:

| Company Type | Source | URL Pattern |
|-------------|--------|-------------|
| Public US | SEC EDGAR | sec.gov/cgi-bin/browse-edgar |
| Public US | Company IR page | Usually /investors on company site |
| Private | Company blog/newsroom | Varies |

### 7.2 Simple Scraper for SEC

```python
# backend/scraper.py
"""
Auto-fetch annual reports from SEC EDGAR
"""

import requests
from bs4 import BeautifulSoup
import os
from datetime import datetime

SEC_BASE = "https://www.sec.gov"
EDGAR_SEARCH = "https://www.sec.gov/cgi-bin/browse-edgar"


def get_latest_10k(company_ticker: str) -> dict:
    """
    Find the latest 10-K filing for a company.
    Returns download URL and filing date.
    """
    params = {
        "action": "getcompany",
        "CIK": company_ticker,
        "type": "10-K",
        "dateb": "",
        "owner": "include",
        "count": "1",
        "output": "atom"
    }
    
    response = requests.get(EDGAR_SEARCH, params=params)
    soup = BeautifulSoup(response.content, 'xml')
    
    entry = soup.find('entry')
    if not entry:
        return None
    
    # Get the filing page URL
    filing_href = entry.find('link')['href']
    filing_date = entry.find('updated').text[:10]
    
    # Navigate to actual document
    filing_response = requests.get(filing_href)
    filing_soup = BeautifulSoup(filing_response.content, 'html.parser')
    
    # Find the 10-K document (usually the largest .htm file)
    for row in filing_soup.find_all('tr'):
        cells = row.find_all('td')
        if len(cells) >= 3:
            link = cells[2].find('a')
            if link and '10-k' in link.text.lower():
                doc_url = SEC_BASE + link['href']
                return {
                    "url": doc_url,
                    "date": filing_date,
                    "ticker": company_ticker
                }
    
    return None


def download_report(url: str, save_path: str) -> bool:
    """Download a report to local storage."""
    try:
        response = requests.get(url, headers={
            "User-Agent": "Annual Report Analyzer research@example.com"
        })
        with open(save_path, 'wb') as f:
            f.write(response.content)
        return True
    except Exception as e:
        print(f"Download failed: {e}")
        return False


def check_for_new_reports(companies: list) -> list:
    """
    Check if any tracked companies have new reports.
    Returns list of new reports to process.
    """
    new_reports = []
    
    for company in companies:
        ticker = company.get("ticker")
        last_checked = company.get("last_report_date")
        
        latest = get_latest_10k(ticker)
        if latest and latest["date"] > last_checked:
            new_reports.append(latest)
    
    return new_reports
```

### 7.3 Scheduled Job (Using APScheduler)

Add to `requirements.txt`:
```
apscheduler==3.10.4
```

Add to `main.py`:
```python
from apscheduler.schedulers.background import BackgroundScheduler
from scraper import check_for_new_reports, download_report
from rag import process_and_store_document

# Companies to track
TRACKED_COMPANIES = [
    {"ticker": "SNOW", "name": "Snowflake", "last_report_date": "2023-01-01"},
    {"ticker": "PLTR", "name": "Palantir", "last_report_date": "2023-01-01"},
    # Add more...
]

def auto_fetch_job():
    """Background job to check for new annual reports."""
    print("Checking for new annual reports...")
    new_reports = check_for_new_reports(TRACKED_COMPANIES)
    
    for report in new_reports:
        save_path = f"data/reports/{report['ticker']}_{report['date'][:4]}.pdf"
        if download_report(report["url"], save_path):
            process_and_store_document(
                save_path,
                company_name=report["ticker"],
                report_year=report["date"][:4]
            )
            print(f"Processed new report: {report['ticker']}")

# Start scheduler
scheduler = BackgroundScheduler()
scheduler.add_job(auto_fetch_job, 'cron', day=1, hour=9)  # Check monthly
scheduler.start()
```

---

## Part 8: Advanced Improvements (Future)

### 8.1 Better Chunking Strategies

| Strategy | When to Use |
|----------|-------------|
| **Fixed size** (current) | General purpose, simple |
| **Semantic chunking** | When you need meaning-based splits |
| **Document-aware** | PDFs with clear sections (tables, headers) |
| **Agentic chunking** | Use LLM to decide chunk boundaries |

### 8.2 Hybrid Search

Combine vector search with keyword search:
```python
# Vector search finds semantically similar content
# BM25 finds exact keyword matches
# Combine scores for better results
```

### 8.3 Re-ranking

After retrieving chunks, use a second model to re-rank by relevance:
```python
# Retrieve top 20 with embeddings
# Re-rank to top 5 with cross-encoder
```

### 8.4 Multi-modal RAG

Parse tables and charts from PDFs:
- Use `unstructured` library for table extraction
- Use vision models to describe charts
- Store as separate chunk types

---

## Part 9: Costs & Resources

### API Costs (Rough Estimates)

| Service | Free Tier | Paid |
|---------|-----------|------|
| **Pinecone** | 100K vectors | $70/mo for 1M |
| **OpenAI Embeddings** | - | $0.0001/1K tokens (~$0.05/report) |
| **Claude API** | - | ~$0.01-0.05 per query |

**Estimate for MVP**: ~$20-50/month with moderate usage

### Learning Resources

1. **LangChain Docs**: python.langchain.com
2. **Pinecone Docs**: docs.pinecone.io  
3. **RAG Course**: deeplearning.ai/short-courses (free)
4. **YouTube**: "RAG tutorial LangChain" - many good walkthroughs

---

## Part 10: Your Action Plan

### Week 1: Foundation
- [ ] Day 1-2: Do Phase 0 (manual RAG, try AnythingLLM)
- [ ] Day 3: Set up accounts (Pinecone, get API keys)
- [ ] Day 4-5: Build backend with Claude Code
- [ ] Day 6-7: Test with 2-3 sample reports

### Week 2: Interface
- [ ] Day 1-3: Build frontend in Lovable
- [ ] Day 4: Connect frontend to backend
- [ ] Day 5-6: Polish and fix bugs
- [ ] Day 7: Add 5+ company reports

### Week 3: Automation
- [ ] Day 1-2: Build SEC scraper
- [ ] Day 3: Set up scheduled jobs
- [ ] Day 4-5: Deploy to Railway/Render
- [ ] Day 6-7: Share with Sara, get feedback

---

## Quick Reference: Claude Code Prompts

**Setup project:**
```
Create a Python FastAPI project for a RAG system. Include LangChain, Pinecone, PyMuPDF.
Set up environment variables for ANTHROPIC_API_KEY, OPENAI_API_KEY, PINECONE_API_KEY.
```

**Debug embedding issues:**
```
I'm getting an error when creating embeddings. Here's the error: [paste error]
Help me debug and fix it.
```

**Add new feature:**
```
Add a feature to compare two companies' reports. 
The user should be able to ask "Compare X and Y's revenue growth" 
and get data from both companies' reports.
```

**Deploy:**
```
Help me deploy this FastAPI app to Railway. 
Create the necessary Dockerfile and railway.toml config.
```

---

## Glossary

| Term | Definition |
|------|------------|
| **Chunk** | A piece of text split from a larger document |
| **Embedding** | Vector representation of text meaning |
| **Index** | Collection of vectors in a vector database |
| **Ingestion** | Process of adding documents to the RAG system |
| **LangChain** | Framework for building LLM applications |
| **Pinecone** | Managed vector database service |
| **RAG** | Retrieval-Augmented Generation |
| **Retrieval** | Finding relevant chunks for a query |
| **Token** | Basic unit of text (~4 chars or ~¾ of a word) |
| **Vector** | List of numbers representing meaning |
| **Vector DB** | Database optimized for similarity search |

---

*Built with 💙 for learning RAG from scratch*

"""
Main API Server - The entry point for your RAG application

This creates a web server with three endpoints:
1. POST /upload - Upload a PDF annual report
2. POST /ask - Ask a question about your reports
3. GET /health - Check if the server is running

Run this with: uvicorn main:app --reload
"""

import os
import shutil
import traceback
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from config import validate_config
from pdf_processor import process_pdf, get_all_pdfs
from embeddings import add_documents_to_store
from rag_chain import ask_question

# Validate API keys on startup
validate_config()

# Create the FastAPI app
app = FastAPI(
    title="Annual Report Copilot",
    description="A RAG system for analyzing company annual reports",
    version="1.0.0"
)

# Allow requests from web browsers (CORS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, replace with your frontend URL
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Path to store uploaded PDFs
REPORTS_FOLDER = os.path.join(os.path.dirname(__file__), "..", "data", "reports")


class QuestionRequest(BaseModel):
    """Schema for asking a question."""
    question: str


class QuestionResponse(BaseModel):
    """Schema for the answer response."""
    answer: str
    sources: list[str]


class UploadResponse(BaseModel):
    """Schema for upload confirmation."""
    filename: str
    chunks_created: int
    message: str


@app.get("/health")
def health_check():
    """
    Simple health check to verify the server is running.

    Visit http://localhost:8000/health to test.
    """
    return {"status": "healthy", "message": "Annual Report Copilot is running!"}


@app.post("/upload", response_model=UploadResponse)
async def upload_pdf(file: UploadFile = File(...)):
    """
    Upload a PDF annual report.

    What happens:
    1. PDF is saved to data/reports/
    2. Text is extracted from the PDF
    3. Text is split into chunks
    4. Chunks are embedded and stored in Pinecone

    After this, you can ask questions about the report!
    """
    try:
        # Check if it's a PDF
        if not file.filename.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="Only PDF files are allowed")

        # Create reports folder if it doesn't exist
        os.makedirs(REPORTS_FOLDER, exist_ok=True)

        # Save the uploaded file
        file_path = os.path.join(REPORTS_FOLDER, file.filename)

        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        # Process the PDF: extract text and create chunks
        documents = process_pdf(file_path)

        # Store in Pinecone
        chunks_added = add_documents_to_store(documents)

        return UploadResponse(
            filename=file.filename,
            chunks_created=chunks_added,
            message=f"Successfully processed {file.filename}. Created {chunks_added} searchable chunks."
        )
    except HTTPException:
        raise
    except Exception as e:
        error_detail = f"{type(e).__name__}: {str(e)}\n{traceback.format_exc()}"
        raise HTTPException(status_code=500, detail=error_detail)


@app.post("/ask", response_model=QuestionResponse)
async def ask(request: QuestionRequest):
    """
    Ask a question about your uploaded annual reports.

    Example questions:
    - "What was Apple's total revenue in 2023?"
    - "How did Microsoft's cloud business perform?"
    - "Compare the profit margins across the reports"
    """
    try:
        if not request.question.strip():
            raise HTTPException(status_code=400, detail="Question cannot be empty")

        result = ask_question(request.question)

        return QuestionResponse(
            answer=result["answer"],
            sources=result["sources"]
        )
    except HTTPException:
        raise
    except Exception as e:
        error_detail = f"{type(e).__name__}: {str(e)}\n{traceback.format_exc()}"
        raise HTTPException(status_code=500, detail=error_detail)


@app.get("/reports")
def list_reports():
    """
    List all uploaded PDF reports.
    """
    pdf_files = get_all_pdfs(REPORTS_FOLDER)
    filenames = [os.path.basename(f) for f in pdf_files]

    return {
        "count": len(filenames),
        "reports": filenames
    }


# This runs when you execute: python main.py
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

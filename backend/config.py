"""
Configuration - Loads API keys and settings from .env file

V3 Update: Added configuration for:
- LangChain agent settings
- Future tool API keys (Tavily for web search)

V2 Update: Added configuration for:
- Document parsing (Unstructured.io)
- Hybrid search
- Cohere reranking
- Deployment settings

This is the first file that runs. It reads your secret API keys
from the .env file so other files can use them safely.
"""

import os
from dotenv import load_dotenv

# Load variables from .env file into the environment
load_dotenv()

# ============== API Keys ==============
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")
PINECONE_INDEX = os.getenv("PINECONE_INDEX", "annual-reports")

# V2: Optional API keys
COHERE_API_KEY = os.getenv("COHERE_API_KEY")
UNSTRUCTURED_API_KEY = os.getenv("UNSTRUCTURED_API_KEY")

# ============== Embedding Settings ==============
EMBEDDING_DIMENSIONS = 1024  # Matches your Pinecone free tier index

# ============== Document Parsing (V2) ==============
# Options: "auto", "unstructured", "unstructured-api", "pdfplumber"
# - "auto": Try Unstructured local -> Unstructured API -> pdfplumber
# - "unstructured": Use Unstructured local (requires system deps)
# - "unstructured-api": Use Unstructured API (requires UNSTRUCTURED_API_KEY)
# - "pdfplumber": Use pdfplumber only (V1 behavior)
PARSER_MODE = os.getenv("PARSER_MODE", "auto")

# ============== Image Analysis (V2.1) ==============
# Enable Claude Vision to analyze charts/graphs/images in PDFs
# This significantly improves data extraction from visual content
ANALYZE_IMAGES = os.getenv("ANALYZE_IMAGES", "true").lower() == "true"

# ============== Hybrid Search (V2) ==============
# Options: "vector", "hybrid"
# - "vector": Pure vector similarity search (V1 behavior)
# - "hybrid": BM25 + vector search combined
SEARCH_MODE = os.getenv("SEARCH_MODE", "vector")
HYBRID_ALPHA = float(os.getenv("HYBRID_ALPHA", "0.5"))  # 0 = pure sparse, 1 = pure dense

# ============== Reranking (V2) ==============
RERANK_ENABLED = os.getenv("RERANK_ENABLED", "false").lower() == "true"
RERANK_TOP_N = int(os.getenv("RERANK_TOP_N", "7"))  # Final number of chunks after reranking
RETRIEVAL_TOP_K = int(os.getenv("RETRIEVAL_TOP_K", "20"))  # Initial retrieval before reranking

# ============== Deployment Settings ==============
FRONTEND_URL = os.getenv("FRONTEND_URL", "*")

# ============== Agent Settings (V3) ==============
# The agent uses tools to answer questions with reasoning
#
# AGENT_MAX_ITERATIONS: Maximum tool calls before stopping (prevents infinite loops)
# AGENT_VERBOSE: Set to "true" to log agent reasoning steps (helpful for debugging)
AGENT_MAX_ITERATIONS = int(os.getenv("AGENT_MAX_ITERATIONS", "5"))
AGENT_VERBOSE = os.getenv("AGENT_VERBOSE", "false").lower() == "true"

# V3: Future tool API keys
# TAVILY_API_KEY: For web search tool (current prices, news) - coming soon
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")

# SEC EDGAR Settings (V3.2)
# User agent required by SEC API - include your contact info
SEC_USER_AGENT = os.getenv("SEC_USER_AGENT", "AnnualReportCopilot/1.0 (github.com/annual-report-copilot)")


# Check that all required keys are present
def validate_config():
    """Make sure all required API keys are set before running."""
    missing = []
    if not ANTHROPIC_API_KEY:
        missing.append("ANTHROPIC_API_KEY")
    if not OPENAI_API_KEY:
        missing.append("OPENAI_API_KEY")
    if not PINECONE_API_KEY:
        missing.append("PINECONE_API_KEY")

    if missing:
        raise ValueError(f"Missing API keys in .env file: {', '.join(missing)}")

    # Warn about optional features
    if RERANK_ENABLED and not COHERE_API_KEY:
        print("Warning: RERANK_ENABLED is true but COHERE_API_KEY is not set. Reranking will be disabled.")

    if PARSER_MODE == "unstructured-api" and not UNSTRUCTURED_API_KEY:
        print("Warning: PARSER_MODE is 'unstructured-api' but UNSTRUCTURED_API_KEY is not set. Will fall back to pdfplumber.")

    return True

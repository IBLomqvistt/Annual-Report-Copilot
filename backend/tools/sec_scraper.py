"""
SEC Scraper Tool - Downloads and processes SEC filings automatically

=== HOW THIS TOOL WORKS ===

When the agent can't find data for a company (rag_search returns nothing),
it can use this tool to:

1. Look up the company in SEC EDGAR by ticker
2. Download their latest 10-K filing
3. Process it through our existing PDF/HTML pipeline
4. Store it in Pinecone for future queries

The agent then uses rag_search to query the newly added data.

=== TWO-STEP WORKFLOW ===

    User: "What was Apple's revenue?"
           ↓
    Agent: rag_search("Apple revenue") → No results
           ↓
    Agent: sec_scraper(company="AAPL") → Downloads & stores 10-K
           ↓
    Agent: rag_search("Apple revenue") → Found data!
           ↓
    Agent: Returns answer with citations

This two-step approach is more flexible than combining download + search
because the agent can formulate better queries after knowing data is available.
"""

import os
import logging
import tempfile
from typing import Optional, Type
from pathlib import Path

from pydantic import BaseModel, Field
from langchain_core.tools import BaseTool
from langchain_core.callbacks import CallbackManagerForToolRun

# Import our existing pipeline components
from utils.sec_edgar import (
    resolve_ticker_to_cik,
    get_latest_filing,
    download_filing,
    search_company
)
from pdf_processor import process_pdf_text_only
from embeddings import add_documents_to_store

logger = logging.getLogger(__name__)


# =============================================================================
# INPUT SCHEMA
# =============================================================================

class SECScraperInput(BaseModel):
    """
    Input schema for SEC filing downloads.

    The agent reads these descriptions to understand how to use the tool.
    """

    company: str = Field(
        description=(
            "Company ticker symbol (e.g., 'AAPL', 'NVDA', 'MSFT') or company name. "
            "Ticker symbols are more reliable. For US public companies only."
        )
    )

    form_type: str = Field(
        default="10-K",
        description=(
            "Type of SEC filing to download. Options: "
            "'10-K' (annual report - most comprehensive), "
            "'10-Q' (quarterly report), "
            "'8-K' (current report - material events). "
            "Default is 10-K for annual reports."
        )
    )


# =============================================================================
# THE TOOL CLASS
# =============================================================================

class SECScraperTool(BaseTool):
    """
    Tool for downloading SEC filings and adding them to the knowledge base.

    This tool connects to SEC EDGAR, downloads company filings,
    processes them through our existing pipeline, and stores them
    in Pinecone for future RAG queries.

    === KEY INSIGHT ===

    This tool DOWNLOADS and STORES data. It does NOT search.
    After using this tool, the agent should use rag_search to
    query the newly added data.
    """

    name: str = "sec_scraper"
    """Name the agent uses to call this tool."""

    description: str = """Download SEC filings (10-K, 10-Q) for a US public company and add to the knowledge base.

USE THIS TOOL WHEN:
- rag_search found NO results for a company
- rag_search found only WEAK results (tangential mentions, no specific financial data)
- User explicitly asks to download/fetch SEC filings
- You need specific financials but only found general statements
- User mentions "10-K", "annual report", or "SEC filing"

DO NOT USE:
- If rag_search already found relevant data for this company
- For non-US companies (they don't file with SEC)
- For private companies (not publicly traded)
- If user only wants current stock price (use web_search instead)

WORKFLOW:
1. Call this tool to download the filing
2. Wait for confirmation that data was added
3. Use rag_search to find the specific information you need

EXAMPLE:
User: "What was NVIDIA's revenue?"
→ First try rag_search. If no results:
→ sec_scraper(company="NVDA", form_type="10-K")
→ Then: rag_search("NVIDIA revenue fiscal year")"""

    args_schema: Type[BaseModel] = SECScraperInput
    """Input validation schema."""

    return_direct: bool = False
    """Agent should process the output, not return directly."""

    # Instance attributes
    namespace: str = ""
    """User namespace for Pinecone isolation."""

    def __init__(self, namespace: str = "", **kwargs):
        """
        Initialize with user namespace for data isolation.

        Args:
            namespace: User ID for Pinecone namespace (keeps each user's data separate)
        """
        super().__init__(**kwargs)
        self.namespace = namespace

    def _run(
        self,
        company: str,
        form_type: str = "10-K",
        run_manager: Optional[CallbackManagerForToolRun] = None
    ) -> str:
        """
        Download an SEC filing and process it into the knowledge base.

        Steps:
        1. Resolve company to CIK (SEC's identifier)
        2. Find the latest filing of the requested type
        3. Download the filing document
        4. Process through our PDF/HTML pipeline
        5. Store chunks in Pinecone
        6. Return summary for the agent

        Args:
            company: Ticker symbol or company name
            form_type: Type of filing (10-K, 10-Q, 8-K)
            run_manager: LangChain callback manager

        Returns:
            Status message telling the agent what was downloaded
        """
        logger.info(f"SEC Scraper: Downloading {form_type} for '{company}'")

        # === STEP 1: RESOLVE COMPANY TO CIK ===
        cik = resolve_ticker_to_cik(company)

        if not cik:
            # Try searching by name
            logger.info(f"Ticker not found, searching by name: {company}")
            matches = search_company(company)
            if matches:
                cik = matches[0]["cik"]
                logger.info(f"Found match: {matches[0]['name']} ({matches[0]['ticker']})")
            else:
                return (
                    f"Could not find company '{company}' in SEC database. "
                    f"Please verify the ticker symbol is correct. "
                    f"Note: Only US public companies file with SEC."
                )

        # === STEP 2: GET LATEST FILING ===
        filing = get_latest_filing(cik, form_type)

        if not filing:
            return (
                f"No {form_type} filing found for this company. "
                f"Try form_type='10-Q' for quarterly reports, or "
                f"the company may not have filed recently."
            )

        company_name = filing["company_name"]
        filing_date = filing["filing_date"]
        document_url = filing["document_url"]

        logger.info(f"Found {form_type}: {company_name}, filed {filing_date}")

        # === STEP 3: DOWNLOAD FILING ===
        # Create a temp file for the download
        # SEC filings are usually HTML (.htm), but we'll handle both
        file_ext = Path(filing["document_name"]).suffix or ".htm"

        # Use a descriptive filename
        ticker = company.upper() if len(company) <= 5 else filing.get("ticker", "UNKNOWN")
        save_filename = f"{ticker}-{form_type}-{filing_date}{file_ext}"
        save_path = os.path.join("data", "reports", save_filename)

        # Ensure directory exists
        os.makedirs(os.path.dirname(save_path), exist_ok=True)

        success = download_filing(document_url, save_path)

        if not success:
            return (
                f"Failed to download {form_type} from SEC. "
                f"The SEC servers may be busy. Please try again in a moment."
            )

        # === STEP 4: PROCESS THE FILING ===
        try:
            # Check if it's HTML or PDF
            if file_ext.lower() in [".htm", ".html"]:
                # For HTML, we'll extract text directly
                chunks = self._process_html_filing(save_path, save_filename)
            else:
                # For PDF, use existing processor
                chunks = process_pdf_text_only(save_path)

            if not chunks:
                return (
                    f"Downloaded {form_type} but could not extract text. "
                    f"The filing format may not be supported."
                )

            logger.info(f"Extracted {len(chunks)} chunks from {form_type}")

        except Exception as e:
            logger.error(f"Failed to process filing: {e}")
            return (
                f"Downloaded {form_type} but processing failed: {str(e)}. "
                f"You may need to manually upload this filing."
            )

        # === STEP 5: STORE IN PINECONE ===
        try:
            count = add_documents_to_store(chunks, namespace=self.namespace)
            logger.info(f"Added {count} chunks to Pinecone namespace '{self.namespace}'")

        except Exception as e:
            logger.error(f"Failed to store in Pinecone: {e}")
            return (
                f"Downloaded and processed {form_type} but storage failed: {str(e)}. "
                f"Please try again."
            )

        # === STEP 6: RETURN SUCCESS MESSAGE ===
        return (
            f"Successfully downloaded {company_name} {form_type} (filed {filing_date}). "
            f"Added {count} text chunks to the knowledge base. "
            f"You can now use rag_search to find specific information from this filing."
        )

    def _process_html_filing(self, file_path: str, filename: str) -> list[dict]:
        """
        Process an HTML SEC filing into chunks.

        SEC filings are often HTML with embedded tables and exhibits.
        This extracts the text content and creates chunks similar to PDF processing.

        Args:
            file_path: Path to the HTML file
            filename: Original filename for metadata

        Returns:
            List of chunks with text and metadata
        """
        from langchain_text_splitters import RecursiveCharacterTextSplitter
        from bs4 import BeautifulSoup

        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                html_content = f.read()

            # Parse HTML and extract text
            soup = BeautifulSoup(html_content, "html.parser")

            # Remove script and style elements
            for element in soup(["script", "style", "meta", "link"]):
                element.decompose()

            # Get text
            text = soup.get_text(separator="\n", strip=True)

            # Clean up excessive whitespace
            lines = [line.strip() for line in text.split("\n") if line.strip()]
            text = "\n".join(lines)

            # Split into chunks
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=1500,
                chunk_overlap=300,
                separators=["\n\n", "\n", ". ", " ", ""]
            )

            text_chunks = splitter.split_text(text)

            # Create chunks with metadata
            chunks = []
            for i, chunk_text in enumerate(text_chunks):
                chunks.append({
                    "text": chunk_text,
                    "metadata": {
                        "source": filename,
                        "page": i // 5 + 1,  # Approximate page numbers
                        "chunk_index": i,
                        "total_chunks": len(text_chunks),
                        "filing_type": "SEC"
                    }
                })

            return chunks

        except Exception as e:
            logger.error(f"HTML processing failed: {e}")
            raise

    async def _arun(
        self,
        company: str,
        form_type: str = "10-K",
        run_manager: Optional[CallbackManagerForToolRun] = None
    ) -> str:
        """Async version - just calls sync for now."""
        return self._run(company, form_type, run_manager)


# =============================================================================
# TESTING HELPER
# =============================================================================

def test_sec_scraper_tool():
    """
    Quick test of the SEC scraper tool.

    Run: python -c "from tools.sec_scraper import test_sec_scraper_tool; test_sec_scraper_tool()"
    """
    print("Testing SEC Scraper Tool...")
    print("=" * 50)

    tool = SECScraperTool(namespace="test")

    # Test 1: Check tool properties
    print(f"\nTool Name: {tool.name}")
    print(f"Description: {tool.description[:100]}...")

    # Test 2: Try downloading a small filing (use a small company for speed)
    print("\nNote: Full test would download an actual 10-K filing.")
    print("Skipping live download to avoid long wait times.")
    print("Use the agent to test: 'Download NVDA 10-K'")

    print("\n" + "=" * 50)
    print("SEC Scraper Tool test complete!")


if __name__ == "__main__":
    test_sec_scraper_tool()

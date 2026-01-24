"""
Batch SEC Filing Scraper for ChainIQ

Downloads and processes SEC filings for multiple companies:
- 10-K annual reports
- 10-Q quarterly reports

Metadata stored with each chunk:
- company_ticker, company_name, cik
- filing_type (10-K/10-Q)
- fiscal_year, fiscal_quarter
- filing_date, accession_number

Usage:
    cd backend
    python scripts/batch_sec_scraper.py

Or with custom namespace:
    python scripts/batch_sec_scraper.py --namespace chainiq
"""

import os
import sys
import time
import argparse
from datetime import datetime

# Add parent directory to path so we can import our modules
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.sec_edgar import resolve_ticker_to_cik, get_filings_in_period, download_filing, get_company_info
from embeddings import add_documents_to_store

# SEC requires delays between requests to avoid rate limiting
SEC_REQUEST_DELAY = 0.5  # seconds between API calls
from bs4 import BeautifulSoup
from langchain_text_splitters import RecursiveCharacterTextSplitter

# =============================================================================
# CONFIGURATION
# =============================================================================

# Companies to scrape (AI Application Layer)
COMPANIES = [
    {"ticker": "PLTR", "name": "Palantir Technologies Inc"},
    {"ticker": "SNOW", "name": "Snowflake Inc"},
    {"ticker": "DDOG", "name": "Datadog Inc"},
    {"ticker": "MDB", "name": "MongoDB Inc"},
    {"ticker": "CRWD", "name": "CrowdStrike Holdings Inc"},
]

# Filings to download per company (11 total)
FILINGS = [
    # 2023
    {"form_type": "10-Q", "fiscal_year": 2023, "fiscal_quarter": "Q1"},
    {"form_type": "10-Q", "fiscal_year": 2023, "fiscal_quarter": "Q2"},
    {"form_type": "10-Q", "fiscal_year": 2023, "fiscal_quarter": "Q3"},
    {"form_type": "10-K", "fiscal_year": 2023, "fiscal_quarter": "FY"},
    # 2024
    {"form_type": "10-Q", "fiscal_year": 2024, "fiscal_quarter": "Q1"},
    {"form_type": "10-Q", "fiscal_year": 2024, "fiscal_quarter": "Q2"},
    {"form_type": "10-Q", "fiscal_year": 2024, "fiscal_quarter": "Q3"},
    {"form_type": "10-K", "fiscal_year": 2024, "fiscal_quarter": "FY"},
    # 2025
    {"form_type": "10-Q", "fiscal_year": 2025, "fiscal_quarter": "Q1"},
    {"form_type": "10-Q", "fiscal_year": 2025, "fiscal_quarter": "Q2"},
    {"form_type": "10-Q", "fiscal_year": 2025, "fiscal_quarter": "Q3"},
]


# =============================================================================
# PROCESSING FUNCTIONS
# =============================================================================

def process_html_to_chunks(file_path: str, metadata: dict) -> list[dict]:
    """
    Process HTML SEC filing into chunks with metadata.

    Args:
        file_path: Path to the HTML file
        metadata: Dict of metadata to attach to each chunk

    Returns:
        List of chunks with text and metadata
    """
    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        html = f.read()

    # Parse HTML and extract text
    soup = BeautifulSoup(html, "html.parser")

    # Remove non-content elements
    for el in soup(["script", "style", "meta", "link", "head"]):
        el.decompose()

    # Extract text
    text = soup.get_text(separator="\n", strip=True)

    # Clean up whitespace
    lines = [l.strip() for l in text.split("\n") if l.strip()]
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
                **metadata,
                "chunk_index": i,
                "total_chunks": len(text_chunks),
                "page": i // 5 + 1,  # Approximate page number
            }
        })

    return chunks


# =============================================================================
# MAIN SCRAPER
# =============================================================================

def batch_scrape(namespace: str = "chainiq", dry_run: bool = False) -> dict:
    """
    Download and process all SEC filings for configured companies.

    Args:
        namespace: Pinecone namespace for storage
        dry_run: If True, only show what would be downloaded

    Returns:
        Summary dict with statistics
    """
    total = len(COMPANIES) * len(FILINGS)
    completed = 0
    successful = 0
    failed = 0
    skipped = 0
    total_chunks = 0
    errors = []

    print(f"\nChainIQ Batch SEC Filing Scraper")
    print(f"=" * 60)
    print(f"Companies: {len(COMPANIES)}")
    print(f"Filings per company: {len(FILINGS)}")
    print(f"Total filings: {total}")
    print(f"Namespace: {namespace}")
    print(f"Dry run: {dry_run}")
    print(f"=" * 60)

    # Create save directory
    save_dir = os.path.join("data", "reports", "chainiq")
    os.makedirs(save_dir, exist_ok=True)

    for company in COMPANIES:
        ticker = company["ticker"]
        company_name = company["name"]

        print(f"\n{'-' * 60}")
        print(f"Company: {ticker} ({company_name})")
        print(f"{'-' * 60}")

        # Resolve ticker to CIK
        cik = resolve_ticker_to_cik(ticker)
        if not cik:
            print(f"  ERROR: Could not resolve {ticker} to CIK")
            failed += len(FILINGS)
            completed += len(FILINGS)
            for filing in FILINGS:
                errors.append(f"{ticker} {filing['form_type']} {filing['fiscal_year']} {filing['fiscal_quarter']}: CIK not found")
            continue

        print(f"  CIK: {cik}")

        # Add delay between companies to avoid rate limiting
        time.sleep(SEC_REQUEST_DELAY)

        for filing_spec in FILINGS:
            completed += 1
            form_type = filing_spec["form_type"]
            fiscal_year = filing_spec["fiscal_year"]
            fiscal_quarter = filing_spec["fiscal_quarter"]

            label = f"{ticker} {form_type} {fiscal_year} {fiscal_quarter}"
            progress = f"[{completed}/{total}]"

            try:
                # Get filing info from SEC
                filing = get_filings_in_period(cik, form_type, fiscal_year, fiscal_quarter)

                if not filing:
                    print(f"  {progress} {label}: Not found (may not exist yet)")
                    skipped += 1
                    continue

                if dry_run:
                    print(f"  {progress} {label}: Would download from {filing['filing_date']}")
                    successful += 1
                    continue

                # Download the filing
                save_path = os.path.join(save_dir, f"{ticker}-{form_type}-{fiscal_year}-{fiscal_quarter}.htm")

                # Skip if already downloaded
                if os.path.exists(save_path):
                    print(f"  {progress} {label}: Already downloaded, processing...")
                else:
                    print(f"  {progress} {label}: Downloading ({filing['filing_date']})...")
                    if not download_filing(filing["document_url"], save_path):
                        raise Exception("Download failed")

                # Process with rich metadata
                metadata = {
                    "source": os.path.basename(save_path),
                    "source_type": "sec_filing",
                    "company_ticker": ticker,
                    "company_name": company_name,
                    "cik": cik,
                    "filing_type": form_type,
                    "fiscal_year": fiscal_year,
                    "fiscal_quarter": fiscal_quarter,
                    "filing_date": filing["filing_date"],
                    "accession_number": filing["accession_number"],
                }

                chunks = process_html_to_chunks(save_path, metadata)

                # Store in Pinecone
                count = add_documents_to_store(chunks, namespace=namespace)

                total_chunks += count
                successful += 1
                print(f"           -> {count} chunks added")

                # Rate limit to be nice to SEC servers
                time.sleep(0.3)

            except Exception as e:
                failed += 1
                errors.append(f"{label}: {str(e)}")
                print(f"  {progress} {label}: ERROR - {e}")

    # Summary
    print(f"\n{'=' * 60}")
    print(f"BATCH SCRAPE COMPLETE")
    print(f"{'=' * 60}")
    print(f"Successful: {successful}/{total}")
    print(f"Skipped (not found): {skipped}/{total}")
    print(f"Failed: {failed}/{total}")
    print(f"Total chunks added: {total_chunks:,}")

    if errors:
        print(f"\nErrors ({len(errors)}):")
        for err in errors[:10]:
            print(f"  - {err}")
        if len(errors) > 10:
            print(f"  ... and {len(errors) - 10} more")

    return {
        "total": total,
        "successful": successful,
        "skipped": skipped,
        "failed": failed,
        "total_chunks": total_chunks,
        "errors": errors
    }


# =============================================================================
# ENTRY POINT
# =============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="Batch download SEC filings for ChainIQ"
    )
    parser.add_argument(
        "--namespace",
        default="chainiq",
        help="Pinecone namespace for storage (default: chainiq)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only show what would be downloaded, don't actually download"
    )

    args = parser.parse_args()

    start_time = datetime.now()
    result = batch_scrape(namespace=args.namespace, dry_run=args.dry_run)
    elapsed = datetime.now() - start_time

    print(f"\nCompleted in {elapsed.total_seconds():.1f} seconds")


if __name__ == "__main__":
    main()

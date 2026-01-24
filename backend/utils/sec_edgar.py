"""
SEC EDGAR API Utilities - Functions to interact with SEC's EDGAR database

=== SEC EDGAR OVERVIEW ===

SEC EDGAR (Electronic Data Gathering, Analysis, and Retrieval) is the SEC's
database of company filings. It's free to access and contains:
- 10-K: Annual reports
- 10-Q: Quarterly reports
- 8-K: Current reports (material events)

=== API ENDPOINTS ===

1. Company Search: https://data.sec.gov/submissions/CIK{cik_padded}.json
2. Filing Documents: https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{document}

=== IMPORTANT ===

SEC requires a User-Agent header identifying your application.
They block requests without proper identification.
"""

import os
import logging
import requests
import time
from typing import Optional
from pathlib import Path

logger = logging.getLogger(__name__)

# SEC requires identification with EMAIL - they block requests without proper User-Agent
# Format: "AppName/Version (your-email@domain.com)"
SEC_USER_AGENT = os.getenv("SEC_USER_AGENT", "ChainIQ/1.0 (contact@chainiq.ai)")

# Common ticker to CIK mappings (cache to reduce API calls)
TICKER_CIK_CACHE = {
    "AAPL": "0000320193",
    "MSFT": "0000789019",
    "GOOGL": "0001652044",
    "AMZN": "0001018724",
    "NVDA": "0001045810",
    "META": "0001326801",
    "TSLA": "0001318605",
    "AMD": "0000002488",
    "INTC": "0000050863",
    "PLTR": "0001321655",
    # ChainIQ AI Application Companies
    "SNOW": "0001640147",
    "DDOG": "0001561550",
    "MDB": "0001441816",
    "CRWD": "0001535527",
}


def _get_headers() -> dict:
    """Get headers required for SEC API requests."""
    return {
        "User-Agent": SEC_USER_AGENT,
        "Accept-Encoding": "gzip, deflate",
        "Accept": "application/json"
    }


def resolve_ticker_to_cik(ticker: str) -> Optional[str]:
    """
    Convert a stock ticker to SEC CIK (Central Index Key).

    The CIK is a unique identifier for each company in SEC's system.
    Format: 10-digit number with leading zeros (e.g., "0000320193" for Apple)

    Args:
        ticker: Stock ticker symbol (e.g., "AAPL", "NVDA")

    Returns:
        CIK string padded to 10 digits, or None if not found

    Example:
        >>> resolve_ticker_to_cik("AAPL")
        "0000320193"
    """
    ticker = ticker.upper().strip()

    # Check cache first
    if ticker in TICKER_CIK_CACHE:
        logger.info(f"Found {ticker} in cache: {TICKER_CIK_CACHE[ticker]}")
        return TICKER_CIK_CACHE[ticker]

    try:
        # SEC provides a ticker-to-CIK mapping file
        url = "https://www.sec.gov/files/company_tickers.json"
        response = requests.get(url, headers=_get_headers(), timeout=30)
        response.raise_for_status()

        data = response.json()

        # Search for ticker in the response
        for entry in data.values():
            if entry.get("ticker", "").upper() == ticker:
                cik = str(entry.get("cik_str", "")).zfill(10)
                # Add to cache
                TICKER_CIK_CACHE[ticker] = cik
                logger.info(f"Resolved {ticker} to CIK: {cik}")
                return cik

        logger.warning(f"Ticker {ticker} not found in SEC database")
        return None

    except Exception as e:
        logger.error(f"Failed to resolve ticker {ticker}: {e}")
        return None


def get_company_info(cik: str) -> Optional[dict]:
    """
    Get company information and filing history from SEC.

    Args:
        cik: Company's CIK (10-digit padded)

    Returns:
        Dict with company info and filings, or None if error

    Response includes:
        - name: Company name
        - tickers: List of ticker symbols
        - filings.recent: Recent filings with form types and dates
    """
    try:
        # Ensure CIK is padded to 10 digits
        cik_padded = cik.zfill(10)

        url = f"https://data.sec.gov/submissions/CIK{cik_padded}.json"
        logger.info(f"Fetching company info from: {url}")

        response = requests.get(url, headers=_get_headers(), timeout=30)
        response.raise_for_status()

        return response.json()

    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 404:
            logger.warning(f"Company with CIK {cik} not found")
        else:
            logger.error(f"HTTP error getting company info: {e}")
        return None
    except Exception as e:
        logger.error(f"Failed to get company info for CIK {cik}: {e}")
        return None


def get_latest_filing(cik: str, form_type: str = "10-K") -> Optional[dict]:
    """
    Get the most recent filing of a specific type.

    Args:
        cik: Company's CIK
        form_type: Type of filing ("10-K", "10-Q", "8-K")

    Returns:
        Dict with filing info:
        - accession_number: Unique filing ID
        - filing_date: Date filed
        - document_url: URL to primary document
        - company_name: Company name

    Example:
        >>> filing = get_latest_filing("0000320193", "10-K")
        >>> filing["document_url"]
        "https://www.sec.gov/Archives/edgar/data/320193/..."
    """
    company_info = get_company_info(cik)
    if not company_info:
        return None

    try:
        filings = company_info.get("filings", {}).get("recent", {})
        forms = filings.get("form", [])
        accession_numbers = filings.get("accessionNumber", [])
        filing_dates = filings.get("filingDate", [])
        primary_documents = filings.get("primaryDocument", [])

        # Find the most recent filing of the requested type
        for i, form in enumerate(forms):
            if form == form_type:
                cik_num = cik.lstrip("0")  # Remove leading zeros for URL
                accession = accession_numbers[i].replace("-", "")

                return {
                    "accession_number": accession_numbers[i],
                    "filing_date": filing_dates[i],
                    "document_name": primary_documents[i],
                    "document_url": f"https://www.sec.gov/Archives/edgar/data/{cik_num}/{accession}/{primary_documents[i]}",
                    "company_name": company_info.get("name", "Unknown"),
                    "cik": cik,
                    "form_type": form_type
                }

        logger.warning(f"No {form_type} filing found for CIK {cik}")
        return None

    except Exception as e:
        logger.error(f"Failed to get latest {form_type} for CIK {cik}: {e}")
        return None


def get_filings_in_period(
    cik: str,
    form_type: str,
    fiscal_year: int,
    fiscal_quarter: str = "FY"
) -> Optional[dict]:
    """
    Get a specific filing by fiscal period.

    SEC filings are dated by when they were FILED, not the fiscal period.
    - 10-K (annual): Filed 60-90 days after fiscal year end
    - 10-Q (quarterly): Filed 40-45 days after quarter end

    For calendar year companies (most):
    - Q1 (Jan-Mar) → filed Apr-May
    - Q2 (Apr-Jun) → filed Jul-Aug
    - Q3 (Jul-Sep) → filed Oct-Nov
    - FY (full year) → filed Jan-Mar of NEXT year

    Args:
        cik: Company CIK
        form_type: "10-K" or "10-Q"
        fiscal_year: Year (2023, 2024, 2025)
        fiscal_quarter: "Q1", "Q2", "Q3" for 10-Q, "FY" for 10-K

    Returns:
        Filing dict or None if not found
    """
    company_info = get_company_info(cik)
    if not company_info:
        return None

    try:
        filings = company_info.get("filings", {}).get("recent", {})
        forms = filings.get("form", [])
        accession_numbers = filings.get("accessionNumber", [])
        filing_dates = filings.get("filingDate", [])
        primary_documents = filings.get("primaryDocument", [])

        # Define filing date windows based on fiscal period
        # Companies file within ~45-90 days after period end
        if fiscal_quarter == "FY":
            # Annual reports (10-K) for FY2024 filed Jan-Mar 2025
            start_month = 1
            end_month = 4
            file_year = fiscal_year + 1
        elif fiscal_quarter == "Q1":
            # Q1 ends Mar 31, filed Apr-May
            start_month = 4
            end_month = 6
            file_year = fiscal_year
        elif fiscal_quarter == "Q2":
            # Q2 ends Jun 30, filed Jul-Aug
            start_month = 7
            end_month = 9
            file_year = fiscal_year
        elif fiscal_quarter == "Q3":
            # Q3 ends Sep 30, filed Oct-Nov
            start_month = 10
            end_month = 12
            file_year = fiscal_year
        else:
            logger.error(f"Invalid fiscal_quarter: {fiscal_quarter}")
            return None

        # Search for matching filing
        cik_num = cik.lstrip("0")

        for i, form in enumerate(forms):
            if form != form_type:
                continue

            filing_date = filing_dates[i]
            year = int(filing_date[:4])
            month = int(filing_date[5:7])

            # Check if filing falls within expected window
            if year == file_year and start_month <= month <= end_month:
                accession = accession_numbers[i].replace("-", "")

                return {
                    "accession_number": accession_numbers[i],
                    "filing_date": filing_date,
                    "document_name": primary_documents[i],
                    "document_url": f"https://www.sec.gov/Archives/edgar/data/{cik_num}/{accession}/{primary_documents[i]}",
                    "company_name": company_info.get("name", "Unknown"),
                    "cik": cik,
                    "form_type": form_type,
                    "fiscal_year": fiscal_year,
                    "fiscal_quarter": fiscal_quarter
                }

        logger.warning(f"No {form_type} {fiscal_year} {fiscal_quarter} filing found for CIK {cik}")
        return None

    except Exception as e:
        logger.error(f"Failed to get {form_type} {fiscal_year} {fiscal_quarter} for CIK {cik}: {e}")
        return None


def download_filing(filing_url: str, save_path: str, retry_count: int = 3) -> bool:
    """
    Download a filing document from SEC EDGAR.

    SEC filings are usually HTML (.htm) files, not PDFs.
    This function downloads whatever format the filing is in.

    Args:
        filing_url: URL to the filing document
        save_path: Local path to save the file
        retry_count: Number of retries on failure

    Returns:
        True if download successful, False otherwise

    Note:
        SEC rate limits to 10 requests/second. This function
        includes delays to respect that limit.
    """
    for attempt in range(retry_count):
        try:
            logger.info(f"Downloading filing from: {filing_url} (attempt {attempt + 1})")

            # SEC rate limit: wait between requests
            if attempt > 0:
                time.sleep(1)

            response = requests.get(filing_url, headers=_get_headers(), timeout=60)
            response.raise_for_status()

            # Create directory if needed
            Path(save_path).parent.mkdir(parents=True, exist_ok=True)

            # Save the file
            with open(save_path, "wb") as f:
                f.write(response.content)

            file_size = len(response.content) / 1024  # KB
            logger.info(f"Successfully downloaded {file_size:.1f} KB to {save_path}")
            return True

        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 429:
                logger.warning("Rate limited by SEC, waiting 5 seconds...")
                time.sleep(5)
            else:
                logger.error(f"HTTP error downloading filing: {e}")
        except Exception as e:
            logger.error(f"Failed to download filing (attempt {attempt + 1}): {e}")

    return False


def search_company(query: str) -> list[dict]:
    """
    Search for companies by name or ticker.

    Args:
        query: Company name or ticker to search

    Returns:
        List of matching companies with name, ticker, and CIK
    """
    try:
        url = "https://www.sec.gov/files/company_tickers.json"
        response = requests.get(url, headers=_get_headers(), timeout=30)
        response.raise_for_status()

        data = response.json()
        query_lower = query.lower()

        matches = []
        for entry in data.values():
            name = entry.get("title", "").lower()
            ticker = entry.get("ticker", "").lower()

            if query_lower in name or query_lower == ticker:
                matches.append({
                    "name": entry.get("title"),
                    "ticker": entry.get("ticker"),
                    "cik": str(entry.get("cik_str", "")).zfill(10)
                })

        return matches[:10]  # Return top 10 matches

    except Exception as e:
        logger.error(f"Failed to search companies: {e}")
        return []


# =============================================================================
# TESTING HELPER
# =============================================================================

def test_sec_edgar():
    """
    Quick test of SEC EDGAR API functions.

    Run: python -c "from utils.sec_edgar import test_sec_edgar; test_sec_edgar()"
    """
    print("Testing SEC EDGAR API...")
    print("=" * 50)

    # Test 1: Resolve ticker
    print("\n1. Resolving ticker NVDA...")
    cik = resolve_ticker_to_cik("NVDA")
    print(f"   CIK: {cik}")
    assert cik == "0001045810", f"Expected 0001045810, got {cik}"

    # Test 2: Get company info
    print("\n2. Getting company info...")
    info = get_company_info(cik)
    print(f"   Company: {info.get('name')}")
    print(f"   Tickers: {info.get('tickers')}")

    # Test 3: Get latest 10-K
    print("\n3. Getting latest 10-K filing...")
    filing = get_latest_filing(cik, "10-K")
    if filing:
        print(f"   Filed: {filing['filing_date']}")
        print(f"   Document: {filing['document_name']}")
        print(f"   URL: {filing['document_url'][:80]}...")

    # Test 4: Search companies
    print("\n4. Searching for 'Apple'...")
    results = search_company("Apple")
    for r in results[:3]:
        print(f"   {r['ticker']}: {r['name']}")

    print("\n" + "=" * 50)
    print("SEC EDGAR API tests complete!")


if __name__ == "__main__":
    test_sec_edgar()

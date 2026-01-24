"""
Document Parser - Handles PDF extraction with multiple backends

V2 introduces Unstructured.io for better table and structured data extraction.
Falls back to pdfplumber if Unstructured is unavailable.

Supported modes:
- "unstructured": Use Unstructured.io local processing (best quality)
- "unstructured-api": Use Unstructured.io API (requires API key)
- "pdfplumber": Use pdfplumber (V1 fallback)
"""

import os
import logging
from abc import ABC, abstractmethod
from typing import List, Dict, Any

logger = logging.getLogger(__name__)


class DocumentParser(ABC):
    """Abstract base class for document parsers."""

    @abstractmethod
    def parse(self, file_path: str) -> List[Dict[str, Any]]:
        """
        Parse a document and return structured content.

        Args:
            file_path: Path to the document

        Returns:
            List of dicts with 'text', 'page_num', 'element_type', 'has_tables'
        """
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Check if this parser is available (dependencies installed)."""
        pass


class UnstructuredParser(DocumentParser):
    """
    Parser using Unstructured.io for high-quality extraction.

    Features:
    - OCR support for scanned documents
    - Better table structure preservation
    - Element type detection (title, narrative, table, list)
    """

    def __init__(self, strategy: str = "hi_res"):
        """
        Initialize the Unstructured parser.

        Args:
            strategy: Extraction strategy
                - "hi_res": Best quality, uses OCR (slower)
                - "fast": Quick extraction, no OCR
                - "auto": Let Unstructured decide
        """
        self.strategy = strategy
        self._available = None

    def is_available(self) -> bool:
        """Check if Unstructured is installed."""
        if self._available is None:
            try:
                from unstructured.partition.pdf import partition_pdf
                self._available = True
            except ImportError:
                self._available = False
                logger.warning("Unstructured not installed. Install with: pip install unstructured[pdf]")
        return self._available

    def parse(self, file_path: str) -> List[Dict[str, Any]]:
        """
        Parse a PDF using Unstructured.io.

        Returns elements grouped by page with element type metadata.
        """
        if not self.is_available():
            raise ImportError("Unstructured is not installed")

        from unstructured.partition.pdf import partition_pdf

        # Extract elements with table structure inference
        elements = partition_pdf(
            filename=file_path,
            strategy=self.strategy,
            infer_table_structure=True,
            include_page_breaks=True,
        )

        # Group elements by page
        pages: Dict[int, Dict[str, Any]] = {}

        for element in elements:
            # Get page number (default to 1 if not available)
            page_num = getattr(element.metadata, 'page_number', 1) or 1

            if page_num not in pages:
                pages[page_num] = {
                    "text_parts": [],
                    "has_tables": False,
                    "element_types": set()
                }

            # Get element type
            element_type = type(element).__name__

            # Track element types
            pages[page_num]["element_types"].add(element_type)

            # Format based on element type
            text = str(element)

            if element_type == "Table":
                pages[page_num]["has_tables"] = True
                # Try to get HTML table representation for better structure
                html = getattr(element.metadata, 'text_as_html', None)
                if html:
                    # Convert HTML table to readable text
                    text = self._format_html_table(html, page_num)
                else:
                    text = f"[TABLE from Page {page_num}]\n{text}"

            elif element_type == "Title":
                text = f"\n## {text}\n"

            elif element_type == "ListItem":
                text = f"- {text}"

            if text.strip():
                pages[page_num]["text_parts"].append(text)

        # Convert to list format
        result = []
        for page_num in sorted(pages.keys()):
            page_data = pages[page_num]
            full_text = "\n\n".join(page_data["text_parts"])

            if full_text.strip():
                result.append({
                    "text": full_text,
                    "page_num": page_num,
                    "has_tables": page_data["has_tables"],
                    "element_types": list(page_data["element_types"])
                })

        return result

    def _format_html_table(self, html: str, page_num: int) -> str:
        """Convert HTML table to readable text format."""
        try:
            from html.parser import HTMLParser

            class TableParser(HTMLParser):
                def __init__(self):
                    super().__init__()
                    self.rows = []
                    self.current_row = []
                    self.current_cell = ""
                    self.in_cell = False

                def handle_starttag(self, tag, attrs):
                    if tag in ('td', 'th'):
                        self.in_cell = True
                        self.current_cell = ""

                def handle_endtag(self, tag):
                    if tag in ('td', 'th'):
                        self.in_cell = False
                        self.current_row.append(self.current_cell.strip())
                    elif tag == 'tr':
                        if self.current_row:
                            self.rows.append(self.current_row)
                        self.current_row = []

                def handle_data(self, data):
                    if self.in_cell:
                        self.current_cell += data

            parser = TableParser()
            parser.feed(html)

            if not parser.rows:
                return f"[TABLE from Page {page_num}]\n{html}"

            # Format as readable text
            text_parts = [f"[TABLE DATA from Page {page_num}]"]

            # If we have headers
            if len(parser.rows) > 1:
                headers = parser.rows[0]
                for row in parser.rows[1:]:
                    if not any(cell for cell in row):
                        continue
                    row_label = row[0] if row else ""
                    for col_idx, cell in enumerate(row[1:], 1):
                        if cell and col_idx < len(headers) and headers[col_idx]:
                            text_parts.append(f"{row_label} {headers[col_idx]}: {cell}")

            # Also include raw format
            text_parts.append("\n[RAW TABLE FORMAT]")
            for row in parser.rows:
                text_parts.append(" | ".join(row))

            return "\n".join(text_parts)

        except Exception as e:
            logger.warning(f"Failed to parse HTML table: {e}")
            return f"[TABLE from Page {page_num}]\n{html}"


class UnstructuredAPIParser(DocumentParser):
    """
    Parser using Unstructured.io API for cloud-based extraction.

    Benefits:
    - No local dependencies
    - Always up-to-date models
    - Handles large documents

    Requires UNSTRUCTURED_API_KEY environment variable.
    """

    def __init__(self, api_key: str = None):
        """
        Initialize the Unstructured API parser.

        Args:
            api_key: Unstructured API key (or set UNSTRUCTURED_API_KEY env var)
        """
        self.api_key = api_key or os.getenv("UNSTRUCTURED_API_KEY")
        self._available = None

    def is_available(self) -> bool:
        """Check if API client is installed and API key is set."""
        if self._available is None:
            if not self.api_key:
                self._available = False
                logger.warning("UNSTRUCTURED_API_KEY not set")
            else:
                try:
                    from unstructured_client import UnstructuredClient
                    self._available = True
                except ImportError:
                    self._available = False
                    logger.warning("unstructured-client not installed")
        return self._available

    def parse(self, file_path: str) -> List[Dict[str, Any]]:
        """Parse a PDF using Unstructured.io API."""
        if not self.is_available():
            raise ImportError("Unstructured API client not available")

        from unstructured_client import UnstructuredClient
        from unstructured_client.models import shared, operations

        client = UnstructuredClient(api_key_auth=self.api_key)

        with open(file_path, "rb") as f:
            files = shared.Files(
                content=f.read(),
                file_name=os.path.basename(file_path)
            )

        req = operations.PartitionRequest(
            partition_parameters=shared.PartitionParameters(
                files=files,
                strategy=shared.Strategy.FAST,  # Changed from HI_RES for 10x faster uploads
                pdf_infer_table_structure=True,
            )
        )

        response = client.general.partition(request=req)

        # Process elements similar to local parser
        pages: Dict[int, Dict[str, Any]] = {}

        for element in response.elements:
            page_num = element.get("metadata", {}).get("page_number", 1) or 1

            if page_num not in pages:
                pages[page_num] = {
                    "text_parts": [],
                    "has_tables": False,
                    "element_types": set()
                }

            element_type = element.get("type", "NarrativeText")
            text = element.get("text", "")

            pages[page_num]["element_types"].add(element_type)

            if element_type == "Table":
                pages[page_num]["has_tables"] = True
                text = f"[TABLE from Page {page_num}]\n{text}"
            elif element_type == "Title":
                text = f"\n## {text}\n"

            if text.strip():
                pages[page_num]["text_parts"].append(text)

        result = []
        for page_num in sorted(pages.keys()):
            page_data = pages[page_num]
            full_text = "\n\n".join(page_data["text_parts"])

            if full_text.strip():
                result.append({
                    "text": full_text,
                    "page_num": page_num,
                    "has_tables": page_data["has_tables"],
                    "element_types": list(page_data["element_types"])
                })

        return result


class PdfPlumberParser(DocumentParser):
    """
    Parser using pdfplumber (V1 fallback).

    Simple and reliable, but less accurate for complex tables.
    """

    def is_available(self) -> bool:
        """pdfplumber should always be available as it's a core dependency."""
        try:
            import pdfplumber
            return True
        except ImportError:
            return False

    def parse(self, file_path: str) -> List[Dict[str, Any]]:
        """Parse a PDF using pdfplumber."""
        import pdfplumber

        pages = []

        with pdfplumber.open(file_path) as pdf:
            for page_num, page in enumerate(pdf.pages, 1):
                page_content_parts = []

                # Extract tables first
                tables = page.extract_tables()
                table_texts = []

                if tables:
                    for table in tables:
                        table_text = self._format_table_as_text(table, page_num)
                        if table_text:
                            table_texts.append(table_text)

                # Extract regular text
                text = page.extract_text() or ""

                # Combine: tables first, then regular text
                if table_texts:
                    page_content_parts.append("\n\n".join(table_texts))

                if text.strip():
                    page_content_parts.append(text)

                full_page_text = "\n\n".join(page_content_parts)

                if full_page_text.strip():
                    pages.append({
                        "text": full_page_text,
                        "page_num": page_num,
                        "has_tables": len(tables) > 0,
                        "element_types": ["NarrativeText"] + (["Table"] if tables else [])
                    })

        return pages

    def _format_table_as_text(self, table: list, page_num: int) -> str:
        """Convert a table to structured text."""
        if not table or len(table) < 2:
            return ""

        # Clean up cells
        cleaned_table = []
        for row in table:
            cleaned_row = [str(cell).strip() if cell else "" for cell in row]
            cleaned_table.append(cleaned_row)

        headers = cleaned_table[0]

        text_parts = []
        text_parts.append(f"[TABLE DATA from Page {page_num}]")

        for row in cleaned_table[1:]:
            if not any(cell for cell in row):
                continue

            row_label = row[0] if row else ""

            for col_idx, cell in enumerate(row[1:], 1):
                if cell and col_idx < len(headers):
                    header = headers[col_idx]
                    if header and cell:
                        text_parts.append(f"{row_label} {header}: {cell}")

        text_parts.append("\n[RAW TABLE FORMAT]")
        text_parts.append(" | ".join(headers))
        text_parts.append("-" * 50)
        for row in cleaned_table[1:]:
            if any(cell for cell in row):
                text_parts.append(" | ".join(row))

        return "\n".join(text_parts)


def get_parser(mode: str = "auto") -> DocumentParser:
    """
    Get the appropriate parser based on mode and availability.

    Args:
        mode: Parser mode
            - "auto": Try Unstructured local, then API, then pdfplumber
            - "unstructured": Use Unstructured local only
            - "unstructured-api": Use Unstructured API only
            - "pdfplumber": Use pdfplumber only

    Returns:
        An instance of DocumentParser
    """
    if mode == "unstructured":
        parser = UnstructuredParser()
        if parser.is_available():
            return parser
        raise ImportError("Unstructured local is not available. Install with: pip install unstructured[pdf]")

    elif mode == "unstructured-api":
        parser = UnstructuredAPIParser()
        if parser.is_available():
            return parser
        raise ImportError("Unstructured API is not available. Set UNSTRUCTURED_API_KEY and install unstructured-client")

    elif mode == "pdfplumber":
        return PdfPlumberParser()

    elif mode == "auto":
        # Try in order of preference
        unstructured = UnstructuredParser()
        if unstructured.is_available():
            logger.info("Using Unstructured local parser")
            return unstructured

        unstructured_api = UnstructuredAPIParser()
        if unstructured_api.is_available():
            logger.info("Using Unstructured API parser")
            return unstructured_api

        logger.info("Falling back to pdfplumber parser")
        return PdfPlumberParser()

    else:
        raise ValueError(f"Unknown parser mode: {mode}")

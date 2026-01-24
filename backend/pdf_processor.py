"""
PDF Processor - Extracts text from PDF annual reports WITH TABLE SUPPORT

V2 Update: Now supports multiple parsing backends via document_parser module.
- Unstructured.io (local): Best quality with OCR support
- Unstructured.io (API): Cloud-based processing
- pdfplumber: Fallback for simple documents

V2.1 Update: Image/Graph Analysis
- Extracts images from PDFs
- Uses Claude Vision to analyze charts and graphs
- Includes visual data in searchable chunks

This file handles:
1. Reading PDF files from the data/reports folder
2. Extracting text AND tables from each page
3. Analyzing images/charts/graphs with Claude Vision
4. Converting all content into structured, readable text
5. Splitting text into smaller "chunks" for RAG
"""

import os
import logging
from langchain_text_splitters import RecursiveCharacterTextSplitter

from config import PARSER_MODE, ANALYZE_IMAGES
from document_parser import get_parser

logger = logging.getLogger(__name__)


def analyze_images(pdf_path: str) -> list[dict]:
    """
    Extract and analyze images/charts/graphs from a PDF using Claude Vision.

    Args:
        pdf_path: Location of the PDF file

    Returns:
        List of dicts with 'text' (description), 'page_num' for each analyzed image
    """
    if not ANALYZE_IMAGES:
        logger.info("Image analysis disabled (ANALYZE_IMAGES=false)")
        return []

    try:
        from image_analyzer import get_image_analyzer

        analyzer = get_image_analyzer()
        if not analyzer:
            logger.info("Image analyzer not available (missing dependencies)")
            return []

        logger.info(f"Analyzing images in {pdf_path}")
        results = analyzer.analyze_pdf_images(pdf_path, max_images=15, min_size=150)

        # Convert to page format
        image_pages = []
        for result in results:
            image_pages.append({
                "text": result["description"],
                "page_num": result["page_num"],
                "has_tables": False,
                "element_types": ["Image", "Chart"],
                "is_image_analysis": True
            })

        logger.info(f"Analyzed {len(image_pages)} images with meaningful content")
        return image_pages

    except Exception as e:
        logger.error(f"Image analysis failed: {e}")
        return []


def extract_text_and_tables(pdf_path: str) -> list[dict]:
    """
    Opens a PDF and extracts both text AND tables from each page.
    Uses the configured parser backend (Unstructured or pdfplumber).

    Args:
        pdf_path: Location of the PDF file

    Returns:
        List of dicts with 'text', 'page_num', and 'has_tables' for each page
    """
    try:
        parser = get_parser(PARSER_MODE)
        logger.info(f"Using parser: {type(parser).__name__} for {pdf_path}")
        return parser.parse(pdf_path)
    except Exception as e:
        logger.error(f"Error parsing PDF with {PARSER_MODE}: {e}")
        # Fallback to pdfplumber if configured parser fails
        if PARSER_MODE != "pdfplumber":
            logger.info("Falling back to pdfplumber")
            from document_parser import PdfPlumberParser
            return PdfPlumberParser().parse(pdf_path)
        raise


def _pages_to_chunks(pages: list[dict], filename: str) -> list[dict]:
    """
    Convert pages to chunks with metadata.

    Internal helper function used by both process_pdf and process_pdf_text_only.
    """
    # Set up the text splitter - larger chunks for tables to keep context together
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1500,  # Larger to keep table data together
        chunk_overlap=300,  # More overlap to preserve context
        length_function=len,
        separators=["\n\n[TABLE", "\n\n", "\n", ". ", " ", ""]  # Prefer splitting before tables
    )

    documents = []
    chunk_index = 0

    # Process each page separately to preserve page numbers
    for page_data in pages:
        page_text = page_data["text"]
        page_num = page_data["page_num"]
        has_tables = page_data.get("has_tables", False)
        element_types = page_data.get("element_types", [])

        # Split this page's text into chunks
        page_chunks = splitter.split_text(page_text)

        for chunk in page_chunks:
            documents.append({
                "text": chunk,
                "metadata": {
                    "source": filename,
                    "page": page_num,
                    "chunk_index": chunk_index,
                    "has_tables": has_tables,
                    "element_types": element_types,
                    "total_pages": len(pages)
                }
            })
            chunk_index += 1

    # Add total_chunks to all documents
    for doc in documents:
        doc["metadata"]["total_chunks"] = len(documents)

    return documents


def process_pdf_text_only(pdf_path: str) -> list[dict]:
    """
    Fast pipeline: PDF -> Text + Tables ONLY -> Chunks (no image analysis)

    This is the primary function used during upload for fast response.
    Image analysis is done in the background.

    Args:
        pdf_path: Location of the PDF file

    Returns:
        List of dictionaries, each containing:
        - 'text': The chunk content
        - 'metadata': Info about where this chunk came from (source, page, chunk index)
    """
    filename = os.path.basename(pdf_path)

    # Extract text and tables page by page (fast)
    pages = extract_text_and_tables(pdf_path)

    return _pages_to_chunks(pages, filename)


def process_pdf(pdf_path: str, include_images: bool = False) -> list[dict]:
    """
    Full pipeline: PDF -> Text + Tables + (optionally) Images -> Chunks

    Args:
        pdf_path: Location of the PDF file
        include_images: If True, analyze images synchronously (slow). Default False.

    Returns:
        List of dictionaries, each containing:
        - 'text': The chunk content
        - 'metadata': Info about where this chunk came from (source, page, chunk index)
    """
    filename = os.path.basename(pdf_path)

    # Extract text and tables page by page
    pages = extract_text_and_tables(pdf_path)

    # Analyze images/charts/graphs only if requested (V2.1)
    if include_images:
        image_pages = analyze_images(pdf_path)

        # Merge image analysis results with text pages
        if image_pages:
            # Group image analyses by page and append to existing pages or create new ones
            image_by_page = {}
            for img_page in image_pages:
                page_num = img_page["page_num"]
                if page_num not in image_by_page:
                    image_by_page[page_num] = []
                image_by_page[page_num].append(img_page["text"])

            # Append image descriptions to existing pages
            for page_data in pages:
                page_num = page_data["page_num"]
                if page_num in image_by_page:
                    image_text = "\n\n".join(image_by_page[page_num])
                    page_data["text"] += f"\n\n{image_text}"
                    page_data["element_types"] = page_data.get("element_types", []) + ["Image", "Chart"]
                    del image_by_page[page_num]

            # Add any remaining image-only pages (shouldn't happen often)
            for page_num, descriptions in image_by_page.items():
                pages.append({
                    "text": "\n\n".join(descriptions),
                    "page_num": page_num,
                    "has_tables": False,
                    "element_types": ["Image", "Chart"]
                })

            # Re-sort pages by page number
            pages.sort(key=lambda x: x["page_num"])

    return _pages_to_chunks(pages, filename)


def get_all_pdfs(reports_folder: str) -> list[str]:
    """
    Finds all PDF files in a folder.

    Args:
        reports_folder: Path to the folder containing PDFs

    Returns:
        List of full paths to each PDF file
    """
    pdf_files = []

    if not os.path.exists(reports_folder):
        return pdf_files

    for filename in os.listdir(reports_folder):
        if filename.lower().endswith(".pdf"):
            pdf_files.append(os.path.join(reports_folder, filename))

    return pdf_files

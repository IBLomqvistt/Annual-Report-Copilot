"""
PDF Processor - Extracts text from PDF annual reports

This file handles:
1. Reading PDF files from the data/reports folder
2. Extracting all the text from each page
3. Splitting text into smaller "chunks" (because AI has limits on how much it can read at once)
"""

import os
import fitz  # PyMuPDF - the library that reads PDFs
from langchain_text_splitters import RecursiveCharacterTextSplitter


def extract_text_from_pdf(pdf_path: str) -> str:
    """
    Opens a PDF and extracts all text from every page.

    Args:
        pdf_path: Location of the PDF file

    Returns:
        All text from the PDF as one big string
    """
    doc = fitz.open(pdf_path)
    text = ""

    for page_num in range(len(doc)):
        page = doc.load_page(page_num)
        text += page.get_text()

    doc.close()
    return text


def chunk_text(text: str, chunk_size: int = 1000, chunk_overlap: int = 200) -> list[str]:
    """
    Splits a large text into smaller overlapping pieces.

    Why chunks?
    - AI models can only process limited text at once
    - Smaller chunks = more precise search results
    - Overlap ensures we don't cut off mid-sentence

    Args:
        text: The full text to split
        chunk_size: Maximum characters per chunk (default 1000)
        chunk_overlap: Characters shared between chunks (default 200)

    Returns:
        List of text chunks
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=len,
        separators=["\n\n", "\n", ". ", " ", ""]  # Try to split at natural breaks
    )

    chunks = splitter.split_text(text)
    return chunks


def process_pdf(pdf_path: str) -> list[dict]:
    """
    Full pipeline: PDF → Text → Chunks with metadata

    Args:
        pdf_path: Location of the PDF file

    Returns:
        List of dictionaries, each containing:
        - 'text': The chunk content
        - 'metadata': Info about where this chunk came from
    """
    # Get the filename without the full path (e.g., "Apple_2023.pdf")
    filename = os.path.basename(pdf_path)

    # Extract and chunk the text
    full_text = extract_text_from_pdf(pdf_path)
    chunks = chunk_text(full_text)

    # Package each chunk with metadata
    documents = []
    for i, chunk in enumerate(chunks):
        documents.append({
            "text": chunk,
            "metadata": {
                "source": filename,
                "chunk_index": i,
                "total_chunks": len(chunks)
            }
        })

    return documents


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

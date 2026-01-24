"""
Batch Upload Script - Upload multiple PDFs with custom metadata

This script uploads all PDFs from a folder to Pinecone with a custom source_type.
Use this to batch upload analyst reports, 10-K filings, or other document types.

Usage:
    cd backend
    python scripts/batch_upload.py

Or with custom arguments:
    python scripts/batch_upload.py --folder "path/to/pdfs" --source-type "analyst_report"
"""

import os
import sys
import argparse

# Add parent directory to path so we can import our modules
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pdf_processor import process_pdf_text_only
from embeddings import add_documents_to_store


def batch_upload(folder_path: str, source_type: str, namespace: str = "") -> dict:
    """
    Upload all PDFs in a folder with custom source_type metadata.

    Args:
        folder_path: Path to folder containing PDF files
        source_type: Type of documents ("analyst_report", "10k_filing", etc.)
        namespace: Pinecone namespace for user isolation

    Returns:
        Dict with upload statistics
    """
    # Find all PDF files
    pdf_files = [f for f in os.listdir(folder_path) if f.lower().endswith('.pdf')]

    if not pdf_files:
        print(f"No PDF files found in {folder_path}")
        return {"uploaded": 0, "failed": 0, "total_chunks": 0}

    print(f"Found {len(pdf_files)} PDF files to upload")
    print(f"Source type: {source_type}")
    print(f"Namespace: {namespace or '(default)'}")
    print("-" * 50)

    uploaded = 0
    failed = 0
    total_chunks = 0

    for i, pdf_file in enumerate(pdf_files, 1):
        file_path = os.path.join(folder_path, pdf_file)
        print(f"\n[{i}/{len(pdf_files)}] Processing: {pdf_file}")

        try:
            # Process PDF to extract text chunks
            documents = process_pdf_text_only(file_path)

            if not documents:
                print(f"  Warning: No text extracted from {pdf_file}")
                failed += 1
                continue

            # Upload to Pinecone with source_type metadata
            chunks = add_documents_to_store(
                documents,
                namespace=namespace,
                source_type=source_type
            )

            print(f"  Success: {chunks} chunks uploaded")
            uploaded += 1
            total_chunks += chunks

        except Exception as e:
            print(f"  Error: {str(e)}")
            failed += 1

    print("\n" + "=" * 50)
    print("UPLOAD COMPLETE")
    print(f"  Uploaded: {uploaded} files")
    print(f"  Failed: {failed} files")
    print(f"  Total chunks: {total_chunks}")
    print("=" * 50)

    return {
        "uploaded": uploaded,
        "failed": failed,
        "total_chunks": total_chunks
    }


def main():
    parser = argparse.ArgumentParser(
        description="Batch upload PDFs to Pinecone with custom metadata"
    )
    parser.add_argument(
        "--folder",
        default=r"C:\Users\berat\OneDrive\Masaüstü\Analyst Reports",
        help="Path to folder containing PDFs"
    )
    parser.add_argument(
        "--source-type",
        default="analyst_report",
        help="Document type (analyst_report, 10k_filing, etc.)"
    )
    parser.add_argument(
        "--namespace",
        default="",
        help="Pinecone namespace for user isolation"
    )

    args = parser.parse_args()

    if not os.path.exists(args.folder):
        print(f"Error: Folder not found: {args.folder}")
        sys.exit(1)

    batch_upload(
        folder_path=args.folder,
        source_type=args.source_type,
        namespace=args.namespace
    )


if __name__ == "__main__":
    main()

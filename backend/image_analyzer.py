"""
Image Analyzer - Extract and analyze images/graphs from PDFs using Claude Vision

This module:
1. Extracts images from PDF pages
2. Sends them to Claude for visual analysis
3. Returns text descriptions of charts, graphs, and figures
"""

import os
import io
import base64
import logging
from typing import List, Dict, Any, Optional
from pathlib import Path

logger = logging.getLogger(__name__)

# Check for required dependencies
try:
    import fitz  # PyMuPDF
    PYMUPDF_AVAILABLE = True
except ImportError:
    PYMUPDF_AVAILABLE = False
    logger.warning("PyMuPDF not installed. Install with: pip install pymupdf")

try:
    from anthropic import Anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False
    logger.warning("Anthropic SDK not installed")


class ImageAnalyzer:
    """
    Extracts images from PDFs and analyzes them using Claude Vision.
    """

    def __init__(self, api_key: str = None):
        """
        Initialize the image analyzer.

        Args:
            api_key: Anthropic API key (or uses ANTHROPIC_API_KEY env var)
        """
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
        self.client = None

        if ANTHROPIC_AVAILABLE and self.api_key:
            self.client = Anthropic(api_key=self.api_key)

    def is_available(self) -> bool:
        """Check if image analysis is available."""
        return PYMUPDF_AVAILABLE and ANTHROPIC_AVAILABLE and self.client is not None

    def extract_images_from_pdf(self, file_path: str, min_size: int = 100) -> List[Dict[str, Any]]:
        """
        Extract images from a PDF file.

        Args:
            file_path: Path to the PDF file
            min_size: Minimum image dimension (width or height) to extract

        Returns:
            List of dicts with 'page_num', 'image_bytes', 'width', 'height', 'format'
        """
        if not PYMUPDF_AVAILABLE:
            logger.warning("PyMuPDF not available for image extraction")
            return []

        images = []

        try:
            doc = fitz.open(file_path)

            for page_num, page in enumerate(doc, 1):
                # Get list of images on this page
                image_list = page.get_images()

                for img_index, img in enumerate(image_list):
                    try:
                        xref = img[0]
                        base_image = doc.extract_image(xref)

                        if base_image:
                            image_bytes = base_image["image"]
                            width = base_image.get("width", 0)
                            height = base_image.get("height", 0)
                            img_format = base_image.get("ext", "png")

                            # Skip small images (likely icons or artifacts)
                            if width >= min_size and height >= min_size:
                                images.append({
                                    "page_num": page_num,
                                    "image_bytes": image_bytes,
                                    "width": width,
                                    "height": height,
                                    "format": img_format,
                                    "index": img_index
                                })
                    except Exception as e:
                        logger.warning(f"Failed to extract image {img_index} from page {page_num}: {e}")

                # Also render the page as an image to catch graphs that are vector-based
                # (not embedded as raster images)
                if len(image_list) == 0:
                    # No embedded images, render the page
                    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))  # 2x zoom for clarity
                    if pix.width >= min_size and pix.height >= min_size:
                        images.append({
                            "page_num": page_num,
                            "image_bytes": pix.tobytes("png"),
                            "width": pix.width,
                            "height": pix.height,
                            "format": "png",
                            "index": 0,
                            "is_page_render": True
                        })

            doc.close()

        except Exception as e:
            logger.error(f"Failed to extract images from PDF: {e}")

        return images

    def analyze_image(self, image_bytes: bytes, page_num: int, image_format: str = "png") -> Optional[str]:
        """
        Analyze a single image using Claude Vision.

        Args:
            image_bytes: Raw image bytes
            page_num: Page number for context
            image_format: Image format (png, jpeg, etc.)

        Returns:
            Text description of the image content, or None if analysis fails
        """
        if not self.client:
            logger.warning("Claude client not available for image analysis")
            return None

        try:
            # Convert to base64
            image_b64 = base64.standard_b64encode(image_bytes).decode("utf-8")

            # Map format to media type
            media_type_map = {
                "png": "image/png",
                "jpeg": "image/jpeg",
                "jpg": "image/jpeg",
                "gif": "image/gif",
                "webp": "image/webp"
            }
            media_type = media_type_map.get(image_format.lower(), "image/png")

            # Call Claude Vision API
            response = self.client.messages.create(
                model="claude-sonnet-4-20250514",  # Use Sonnet for cost efficiency
                max_tokens=1024,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": media_type,
                                    "data": image_b64
                                }
                            },
                            {
                                "type": "text",
                                "text": """Analyze this image from a financial annual report. Focus on:
1. If it's a chart/graph: Extract ALL data points, values, trends, and labels
2. If it's a table: Extract all rows and columns with their values
3. If it's a diagram: Describe what it represents

Be specific with numbers, percentages, dates, and company names.
Format your response as structured data that can be searched later.
Start with [CHART], [GRAPH], [TABLE], or [FIGURE] to indicate the type.

If this image doesn't contain meaningful financial/business data (e.g., decorative images, logos), respond with [SKIP]."""
                            }
                        ]
                    }
                ]
            )

            result = response.content[0].text

            # Skip non-meaningful images
            if result.strip().startswith("[SKIP]"):
                return None

            return f"[IMAGE ANALYSIS from Page {page_num}]\n{result}"

        except Exception as e:
            logger.error(f"Failed to analyze image: {e}")
            return None

    def analyze_pdf_images(
        self,
        file_path: str,
        max_images: int = 10,
        min_size: int = 150
    ) -> List[Dict[str, Any]]:
        """
        Extract and analyze all images from a PDF.

        Args:
            file_path: Path to the PDF file
            max_images: Maximum number of images to analyze (to control costs)
            min_size: Minimum image dimension to consider

        Returns:
            List of dicts with 'page_num', 'description', 'width', 'height'
        """
        if not self.is_available():
            logger.warning("Image analysis not available")
            return []

        # Extract images
        images = self.extract_images_from_pdf(file_path, min_size=min_size)

        if not images:
            logger.info("No images found in PDF")
            return []

        logger.info(f"Found {len(images)} images in PDF, analyzing up to {max_images}")

        # Analyze images (limit to max_images for cost control)
        analyzed = []

        for img in images[:max_images]:
            description = self.analyze_image(
                img["image_bytes"],
                img["page_num"],
                img["format"]
            )

            if description:
                analyzed.append({
                    "page_num": img["page_num"],
                    "description": description,
                    "width": img["width"],
                    "height": img["height"]
                })

        logger.info(f"Successfully analyzed {len(analyzed)} images")
        return analyzed


def get_image_analyzer() -> Optional[ImageAnalyzer]:
    """Get an ImageAnalyzer instance if available."""
    analyzer = ImageAnalyzer()
    if analyzer.is_available():
        return analyzer
    return None

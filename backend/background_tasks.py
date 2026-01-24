"""
Background Tasks - Async processing for image analysis

This module handles:
1. Task tracking for image analysis jobs
2. Background processing of images with Claude Vision
3. Updating Pinecone vectors with image descriptions
"""

import asyncio
import logging
from typing import Dict, Optional
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime

logger = logging.getLogger(__name__)


class TaskStatus(Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class ImageAnalysisTask:
    """Tracks the status of an image analysis job."""
    filename: str
    pdf_path: str
    status: TaskStatus = TaskStatus.PENDING
    images_total: int = 0
    images_processed: int = 0
    error: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None


# In-memory task store (use Redis for production)
_tasks: Dict[str, ImageAnalysisTask] = {}


def create_task(filename: str, pdf_path: str) -> ImageAnalysisTask:
    """Create a new image analysis task."""
    task = ImageAnalysisTask(filename=filename, pdf_path=pdf_path)
    _tasks[filename] = task
    logger.info(f"Created image analysis task for {filename}")
    return task


def get_task(filename: str) -> Optional[ImageAnalysisTask]:
    """Get task status by filename."""
    return _tasks.get(filename)


def update_task_progress(filename: str, images_processed: int, images_total: int):
    """Update task progress."""
    task = _tasks.get(filename)
    if task:
        task.images_processed = images_processed
        task.images_total = images_total
        task.status = TaskStatus.PROCESSING


def complete_task(filename: str, success: bool = True, error: str = None):
    """Mark task as completed or failed."""
    task = _tasks.get(filename)
    if task:
        task.status = TaskStatus.COMPLETED if success else TaskStatus.FAILED
        task.error = error
        task.completed_at = datetime.utcnow()
        logger.info(f"Task {filename} completed: {'success' if success else 'failed'}")


async def analyze_images_background(pdf_path: str, filename: str, namespace: str = ""):
    """
    Background task to analyze images and update vectors.

    This function:
    1. Extracts images from the PDF
    2. Analyzes each image with Claude Vision
    3. Updates Pinecone vectors with image descriptions (in user's namespace)

    Args:
        pdf_path: Path to the PDF file
        filename: Name of the PDF file
        namespace: Pinecone namespace for user isolation (defaults to "")
    """
    from image_analyzer import get_image_analyzer
    from embeddings import update_vectors_with_image_data
    from config import ANALYZE_IMAGES

    if not ANALYZE_IMAGES:
        logger.info(f"Image analysis disabled, skipping {filename}")
        complete_task(filename, success=True)
        return

    task = get_task(filename)
    if not task:
        logger.error(f"Task not found for {filename}")
        return

    try:
        task.status = TaskStatus.PROCESSING

        # Get the image analyzer
        analyzer = get_image_analyzer()
        if not analyzer:
            logger.warning("Image analyzer not available")
            complete_task(filename, success=True)  # Not a failure, just not available
            return

        # Extract images first to get count
        logger.info(f"Extracting images from {filename}")
        images = analyzer.extract_images_from_pdf(pdf_path, min_size=150)

        if not images:
            logger.info(f"No significant images found in {filename}")
            complete_task(filename, success=True)
            return

        # Limit images to analyze (cost control)
        max_images = 15
        images = images[:max_images]
        task.images_total = len(images)

        logger.info(f"Analyzing {len(images)} images from {filename}")

        # Analyze images one by one, updating progress
        image_descriptions = []

        for i, img in enumerate(images):
            try:
                description = analyzer.analyze_image(
                    img["image_bytes"],
                    img["page_num"],
                    img["format"]
                )

                if description:
                    image_descriptions.append({
                        "page_num": img["page_num"],
                        "description": description
                    })

                task.images_processed = i + 1
                logger.info(f"Analyzed image {i + 1}/{len(images)} from {filename}")

                # Small delay to avoid rate limiting
                await asyncio.sleep(0.5)

            except Exception as e:
                logger.warning(f"Failed to analyze image {i + 1}: {e}")
                continue

        # Update vectors with image descriptions (in user's namespace)
        if image_descriptions:
            logger.info(f"Updating vectors with {len(image_descriptions)} image descriptions for {filename}")
            await update_vectors_with_image_data(filename, image_descriptions, namespace)

        complete_task(filename, success=True)
        logger.info(f"Completed image analysis for {filename}: {len(image_descriptions)} images analyzed")

    except Exception as e:
        logger.error(f"Image analysis failed for {filename}: {e}")
        complete_task(filename, success=False, error=str(e))


def get_task_status_dict(filename: str) -> dict:
    """Get task status as a dictionary for API response."""
    task = get_task(filename)

    if not task:
        return {
            "filename": filename,
            "status": "not_found",
            "images_processed": 0,
            "images_total": 0
        }

    return {
        "filename": filename,
        "status": task.status.value,
        "images_processed": task.images_processed,
        "images_total": task.images_total,
        "error": task.error
    }


# ============== Debug Helper Functions ==============

def get_all_tasks() -> list[dict]:
    """Get all image analysis tasks for debugging."""
    return [
        {
            "filename": task.filename,
            "status": task.status.value,
            "images_processed": task.images_processed,
            "images_total": task.images_total,
            "error": task.error,
            "created_at": task.created_at.isoformat() if task.created_at else None,
            "completed_at": task.completed_at.isoformat() if task.completed_at else None
        }
        for task in _tasks.values()
    ]


def get_tasks_summary() -> dict:
    """Get summary of all tasks for debugging."""
    pending = sum(1 for t in _tasks.values() if t.status == TaskStatus.PENDING)
    processing = sum(1 for t in _tasks.values() if t.status == TaskStatus.PROCESSING)
    completed = sum(1 for t in _tasks.values() if t.status == TaskStatus.COMPLETED)
    failed = sum(1 for t in _tasks.values() if t.status == TaskStatus.FAILED)

    return {
        "total_tasks": len(_tasks),
        "pending": pending,
        "processing": processing,
        "completed": completed,
        "failed": failed,
        "tasks": get_all_tasks()
    }

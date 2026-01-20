"""
Configuration - Loads API keys from .env file

This is the first file that runs. It reads your secret API keys
from the .env file so other files can use them safely.
"""

import os
from dotenv import load_dotenv

# Load variables from .env file into the environment
load_dotenv()

# API Keys - pulled from your .env file
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")
PINECONE_INDEX = os.getenv("PINECONE_INDEX", "annual-reports")

# Embedding settings
EMBEDDING_DIMENSIONS = 1024  # Matches your Pinecone free tier index

# Check that all required keys are present
def validate_config():
    """Make sure all API keys are set before running."""
    missing = []
    if not ANTHROPIC_API_KEY:
        missing.append("ANTHROPIC_API_KEY")
    if not OPENAI_API_KEY:
        missing.append("OPENAI_API_KEY")
    if not PINECONE_API_KEY:
        missing.append("PINECONE_API_KEY")

    if missing:
        raise ValueError(f"Missing API keys in .env file: {', '.join(missing)}")

    return True

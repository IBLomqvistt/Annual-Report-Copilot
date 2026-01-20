"""
Embeddings & Vector Store - Stores document chunks in Pinecone

This file handles:
1. Converting text chunks into "embeddings" (lists of numbers that capture meaning)
2. Storing those embeddings in Pinecone (a vector database)
3. Searching for similar chunks when you ask a question

Think of embeddings like GPS coordinates for meaning:
- Similar meanings = close coordinates
- Different meanings = far apart coordinates
"""

from langchain_openai import OpenAIEmbeddings
from langchain_pinecone import PineconeVectorStore
from pinecone import Pinecone
from langchain_core.documents import Document

from config import (
    OPENAI_API_KEY,
    PINECONE_API_KEY,
    PINECONE_INDEX,
    EMBEDDING_DIMENSIONS
)


def get_embeddings_model():
    """
    Creates the embedding model that converts text → numbers.

    Uses OpenAI's text-embedding-3-small model with 1024 dimensions
    to match your Pinecone free tier index.
    """
    return OpenAIEmbeddings(
        model="text-embedding-3-small",
        dimensions=EMBEDDING_DIMENSIONS,  # 1024 to match Pinecone
        openai_api_key=OPENAI_API_KEY
    )


def get_vector_store():
    """
    Connects to your Pinecone index.

    Returns a vector store object that can:
    - Add new documents
    - Search for similar documents
    """
    # Initialize Pinecone client
    pc = Pinecone(api_key=PINECONE_API_KEY)

    # Get the embeddings model
    embeddings = get_embeddings_model()

    # Connect to the existing index
    vector_store = PineconeVectorStore(
        index=pc.Index(PINECONE_INDEX),
        embedding=embeddings,
        text_key="text"
    )

    return vector_store


def add_documents_to_store(documents: list[dict]) -> int:
    """
    Stores document chunks in Pinecone.

    This is what happens:
    1. Each chunk's text gets converted to a 1024-number embedding
    2. The embedding + metadata gets stored in Pinecone
    3. Now it's searchable by meaning!

    Args:
        documents: List of dicts with 'text' and 'metadata' keys

    Returns:
        Number of documents added
    """
    vector_store = get_vector_store()

    # Convert our dicts to LangChain Document objects
    langchain_docs = [
        Document(
            page_content=doc["text"],
            metadata=doc["metadata"]
        )
        for doc in documents
    ]

    # Add to Pinecone (this creates embeddings automatically)
    vector_store.add_documents(langchain_docs)

    return len(langchain_docs)


def search_similar(query: str, top_k: int = 4) -> list[Document]:
    """
    Finds document chunks most similar to your question.

    How it works:
    1. Your question gets converted to an embedding
    2. Pinecone finds the closest embeddings in the database
    3. Returns the original text chunks

    Args:
        query: Your question (e.g., "What was Apple's revenue?")
        top_k: How many results to return (default 4)

    Returns:
        List of the most relevant document chunks
    """
    vector_store = get_vector_store()
    results = vector_store.similarity_search(query, k=top_k)
    return results

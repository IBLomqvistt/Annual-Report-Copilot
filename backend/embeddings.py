"""
Embeddings & Vector Store - Stores document chunks in Pinecone

V2 Update: Added hybrid search support (BM25 + vector).

This file handles:
1. Converting text chunks into "embeddings" (lists of numbers that capture meaning)
2. Storing those embeddings in Pinecone (a vector database)
3. Searching for similar chunks when you ask a question

Think of embeddings like GPS coordinates for meaning:
- Similar meanings = close coordinates
- Different meanings = far apart coordinates
"""

import logging
from langchain_openai import OpenAIEmbeddings
# Handle different versions of langchain-pinecone
try:
    from langchain_pinecone import PineconeVectorStore
except ImportError:
    from langchain_pinecone import Pinecone as PineconeVectorStore
from pinecone import Pinecone
from langchain_core.documents import Document

from config import (
    OPENAI_API_KEY,
    PINECONE_API_KEY,
    PINECONE_INDEX,
    EMBEDDING_DIMENSIONS,
    SEARCH_MODE,
    HYBRID_ALPHA,
    RETRIEVAL_TOP_K,
)

logger = logging.getLogger(__name__)


def get_embeddings_model():
    """
    Creates the embedding model that converts text -> numbers.

    Uses OpenAI's text-embedding-3-small model with 1024 dimensions
    to match your Pinecone free tier index.
    """
    return OpenAIEmbeddings(
        model="text-embedding-3-small",
        dimensions=EMBEDDING_DIMENSIONS,  # 1024 to match Pinecone
        openai_api_key=OPENAI_API_KEY
    )


def get_pinecone_index():
    """Get the raw Pinecone index for direct operations."""
    pc = Pinecone(api_key=PINECONE_API_KEY)
    return pc.Index(PINECONE_INDEX)


def get_vector_store(namespace: str = ""):
    """
    Connects to your Pinecone index with optional namespace for user isolation.

    Args:
        namespace: Optional namespace for user data isolation (defaults to "")

    Returns a vector store object that can:
    - Add new documents
    - Search for similar documents
    """
    pc = Pinecone(api_key=PINECONE_API_KEY)
    embeddings = get_embeddings_model()

    vector_store = PineconeVectorStore(
        index=pc.Index(PINECONE_INDEX),
        embedding=embeddings,
        text_key="text",
        namespace=namespace
    )

    return vector_store


def add_documents_to_store(documents: list[dict], namespace: str = "", source_type: str = None) -> int:
    """
    Stores document chunks in Pinecone.

    V2: Also stores sparse vectors for hybrid search if enabled.
    V3: Added namespace parameter for user data isolation.
    V3.3: Added source_type parameter for distinguishing document types.

    This is what happens:
    1. Each chunk's text gets converted to a 1024-number embedding
    2. For hybrid search, BM25 sparse vectors are also computed
    3. The embedding + metadata gets stored in Pinecone
    4. Now it's searchable by meaning AND keywords!

    Args:
        documents: List of dicts with 'text' and 'metadata' keys
        namespace: Pinecone namespace for user isolation (defaults to "")
        source_type: Type of document ("10k_filing", "analyst_report", etc.)

    Returns:
        Number of documents added
    """
    vector_store = get_vector_store(namespace)

    # Convert our dicts to LangChain Document objects
    # Add source_type to metadata if provided
    langchain_docs = [
        Document(
            page_content=doc["text"],
            metadata={
                **doc["metadata"],
                **({"source_type": source_type} if source_type else {})
            }
        )
        for doc in documents
    ]

    # Standard vector storage
    vector_store.add_documents(langchain_docs)

    # If hybrid search is enabled, initialize the BM25 encoder with the corpus
    if SEARCH_MODE == "hybrid":
        try:
            from hybrid_search import get_hybrid_searcher
            searcher = get_hybrid_searcher()
            texts = [doc["text"] for doc in documents]
            searcher.initialize(corpus=texts)
            logger.info("Updated BM25 encoder with new documents")
        except Exception as e:
            logger.warning(f"Failed to update BM25 encoder: {e}")

    return len(langchain_docs)


def search_similar(query: str, top_k: int = None, filter_source: str = None, namespace: str = "", metadata_filter: dict = None) -> list[Document]:
    """
    Finds document chunks most similar to your question.

    V2: Uses hybrid search (BM25 + vector) if enabled.
    V2.2: Supports filtering by source document for comparative queries.
    V3: Added namespace parameter for user data isolation.
    V4: Added metadata_filter for fiscal quarter/year/company filtering.

    How it works:
    1. Your question gets converted to an embedding
    2. If hybrid mode: also computes BM25 sparse vector
    3. Pinecone finds the closest matches (optionally filtered by metadata)
    4. Returns the original text chunks

    Args:
        query: Your question (e.g., "What was Apple's revenue?")
        top_k: How many results to return
        filter_source: Optional filename to filter results (e.g., "nvidia.pdf")
        namespace: Pinecone namespace for user isolation (defaults to "")
        metadata_filter: Optional dict of metadata filters (e.g., {"company_ticker": "PLTR", "fiscal_quarter": "Q3"})

    Returns:
        List of the most relevant document chunks
    """

    import time
    search_start = time.time()

    if top_k is None:
        top_k = RETRIEVAL_TOP_K if SEARCH_MODE == "hybrid" else 10

    # DEBUG: Log namespace being searched
    print(f"[TIMING] search_similar START namespace='{namespace}', query='{query[:50]}...', top_k={top_k}")
    logger.info(f"Searching Pinecone namespace='{namespace}', query='{query[:50]}...', top_k={top_k}")

    # Use hybrid search if enabled
    if SEARCH_MODE == "hybrid":
        results = _hybrid_search(query, top_k, filter_source, namespace, metadata_filter)
    else:
        results = _vector_search(query, top_k, filter_source, namespace, metadata_filter)

    print(f"[TIMING] search_similar END: {time.time() - search_start:.2f}s, found {len(results)} docs")
    return results


def _vector_search(query: str, top_k: int, filter_source: str = None, namespace: str = "", metadata_filter: dict = None) -> list[Document]:
    """Standard vector similarity search (V1 behavior). V4: Added metadata filtering."""
    import time

    vs_start = time.time()
    vector_store = get_vector_store(namespace)
    print(f"[TIMING] get_vector_store: {time.time() - vs_start:.2f}s")

    # Build combined filter from filter_source and metadata_filter
    pinecone_filter = {}
    if filter_source:
        pinecone_filter["source"] = filter_source
    if metadata_filter:
        pinecone_filter.update(metadata_filter)

    # Apply filter if any specified
    pinecone_start = time.time()
    if pinecone_filter:
        results = vector_store.similarity_search(
            query,
            k=top_k,
            filter=pinecone_filter
        )
    else:
        results = vector_store.similarity_search(query, k=top_k)
    print(f"[TIMING] Pinecone similarity_search: {time.time() - pinecone_start:.2f}s")

    return results


def _hybrid_search(query: str, top_k: int, filter_source: str = None, namespace: str = "", metadata_filter: dict = None) -> list[Document]:
    """
    Hybrid search combining BM25 sparse vectors with dense vectors.
    V4: Added metadata_filter support.

    Falls back to vector-only if hybrid search is not available.
    """
    try:
        from hybrid_search import get_hybrid_searcher, hybrid_search_pinecone

        # Get embeddings model and index
        embeddings_model = get_embeddings_model()
        index = get_pinecone_index()

        # Get dense vector
        dense_vector = embeddings_model.embed_query(query)

        # Get sparse vector
        searcher = get_hybrid_searcher()
        searcher.initialize()  # Ensure initialized
        sparse_vector = searcher.encode_sparse(query)

        # Build combined filter from filter_source and metadata_filter
        combined_filter = {}
        if filter_source:
            combined_filter["source"] = {"$eq": filter_source}
        if metadata_filter:
            for key, value in metadata_filter.items():
                combined_filter[key] = {"$eq": value}

        # Perform hybrid search with namespace
        results = hybrid_search_pinecone(
            index=index,
            query_dense=dense_vector,
            query_sparse=sparse_vector,
            top_k=top_k,
            alpha=HYBRID_ALPHA,
            filter=combined_filter if combined_filter else None,
            namespace=namespace
        )

        # Convert to LangChain Document format
        documents = []
        for result in results:
            metadata = result.get("metadata", {})
            text = metadata.pop("text", result.get("text", ""))
            documents.append(
                Document(
                    page_content=text,
                    metadata=metadata
                )
            )

        return documents

    except Exception as e:
        logger.warning(f"Hybrid search failed, falling back to vector search: {e}")
        return _vector_search(query, top_k, filter_source, namespace, metadata_filter)


# ============== Debug Helper Functions ==============

def get_vector_store_stats() -> dict:
    """Get statistics about vectors in Pinecone for debugging."""
    try:
        index = get_pinecone_index()
        stats = index.describe_index_stats()

        # Convert namespaces to plain dict (NamespaceSummary objects aren't JSON serializable)
        namespaces = {}
        if stats.namespaces:
            for ns_name, ns_info in stats.namespaces.items():
                namespaces[ns_name] = {
                    "vector_count": ns_info.vector_count if hasattr(ns_info, 'vector_count') else ns_info.get('vector_count', 0)
                }

        return {
            "total_vectors": stats.total_vector_count,
            "dimension": stats.dimension,
            "namespaces": namespaces
        }
    except Exception as e:
        logger.error(f"Failed to get vector store stats: {e}")
        return {"error": str(e)}


def search_vector_only(query: str, top_k: int = 5) -> list[dict]:
    """
    Pure vector search for comparison (ignores hybrid mode setting).

    Returns results with scores for debugging.
    """
    try:
        vector_store = get_vector_store()
        results = vector_store.similarity_search_with_score(query, k=top_k)

        return [
            {
                "text": doc.page_content[:200] + "..." if len(doc.page_content) > 200 else doc.page_content,
                "score": float(score),
                "source": doc.metadata.get("source", "unknown"),
                "page": doc.metadata.get("page", 0)
            }
            for doc, score in results
        ]
    except Exception as e:
        logger.error(f"Vector search failed: {e}")
        return [{"error": str(e)}]


async def update_vectors_with_image_data(filename: str, image_descriptions: list[dict], namespace: str = "") -> int:
    """
    Update existing Pinecone vectors with image analysis data.

    This function:
    1. Groups image descriptions by page
    2. Creates new chunks for the image data
    3. Embeds and stores them in Pinecone

    Args:
        filename: Name of the PDF file (source)
        image_descriptions: List of dicts with 'page_num' and 'description'
        namespace: Pinecone namespace for user isolation (defaults to "")

    Returns:
        Number of new vectors added
    """
    if not image_descriptions:
        return 0

    logger.info(f"Adding {len(image_descriptions)} image descriptions to vectors for {filename}")

    # Group descriptions by page
    by_page = {}
    for item in image_descriptions:
        page = item["page_num"]
        if page not in by_page:
            by_page[page] = []
        by_page[page].append(item["description"])

    # Create new documents for image data
    documents = []
    for page_num, descriptions in by_page.items():
        combined_text = "\n\n".join(descriptions)

        documents.append({
            "text": combined_text,
            "metadata": {
                "source": filename,
                "page": page_num,
                "chunk_index": 9000 + page_num,  # High index to avoid collision
                "has_tables": False,
                "element_types": ["Image", "Chart", "Graph"],
                "is_image_analysis": True
            }
        })

    # Add to vector store
    count = add_documents_to_store(documents, namespace)
    logger.info(f"Added {count} image analysis vectors for {filename}")

    return count

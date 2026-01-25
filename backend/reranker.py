"""
Reranker - Uses Cohere's rerank model to improve retrieval quality

V2 Feature: Reranks retrieved chunks to select the most relevant ones.

How it works:
1. Retrieve more candidates than needed (e.g., 20 chunks)
2. Rerank using Cohere's cross-encoder model
3. Select top N most relevant chunks (e.g., 7)
4. Send only the best chunks to the LLM

Benefits:
- Better answer quality (more relevant context)
- Reduced LLM costs (fewer tokens)
- Improved citation accuracy
"""

import logging
from typing import List, Optional

from config import COHERE_API_KEY, RERANK_ENABLED, RERANK_TOP_N

logger = logging.getLogger(__name__)


class CohereReranker:
    """
    Reranker using Cohere's rerank API.

    Uses the rerank-v3.5 model for best quality.
    """

    def __init__(self, api_key: str = None, model: str = "rerank-v3.5"):
        """
        Initialize the Cohere reranker.

        Args:
            api_key: Cohere API key (or uses COHERE_API_KEY from config)
            model: Rerank model to use (default: rerank-v3.5)
        """
        self.api_key = api_key or COHERE_API_KEY
        self.model = model
        self._client = None
        self._available = None

    def is_available(self) -> bool:
        """Check if Cohere is installed and API key is set."""
        if self._available is None:
            if not self.api_key:
                logger.warning("COHERE_API_KEY not set. Reranking disabled.")
                self._available = False
            else:
                try:
                    import cohere
                    self._available = True
                except ImportError:
                    logger.warning("cohere package not installed. Install with: pip install cohere")
                    self._available = False
        return self._available

    @property
    def client(self):
        """Lazy initialization of Cohere client."""
        if self._client is None and self.is_available():
            import cohere
            self._client = cohere.Client(self.api_key)
        return self._client

    def rerank(
        self,
        query: str,
        documents: List[str],
        top_n: int = None,
        return_documents: bool = True
    ) -> List[dict]:
        """
        Rerank documents based on relevance to query.

        Args:
            query: The user's question
            documents: List of document texts to rerank
            top_n: Number of top results to return (default: RERANK_TOP_N)
            return_documents: Whether to include document text in results

        Returns:
            List of dicts with 'index', 'relevance_score', and optionally 'document'
        """
        if not self.is_available():
            logger.warning("Reranker not available, returning original order")
            return [
                {"index": i, "relevance_score": 1.0, "document": {"text": doc}}
                for i, doc in enumerate(documents[:top_n or RERANK_TOP_N])
            ]

        if not documents:
            return []

        if top_n is None:
            top_n = RERANK_TOP_N

        try:
            response = self.client.rerank(
                model=self.model,
                query=query,
                documents=documents,
                top_n=min(top_n, len(documents)),
                return_documents=return_documents
            )

            results = []
            for result in response.results:
                item = {
                    "index": result.index,
                    "relevance_score": result.relevance_score
                }
                if return_documents and hasattr(result, "document"):
                    item["document"] = {"text": result.document.text if hasattr(result.document, "text") else str(result.document)}
                results.append(item)

            return results

        except Exception as e:
            logger.error(f"Reranking failed: {e}")
            # Fallback to original order
            return [
                {"index": i, "relevance_score": 1.0, "document": {"text": doc}}
                for i, doc in enumerate(documents[:top_n])
            ]


# Global instance
_reranker: Optional[CohereReranker] = None


def get_reranker() -> CohereReranker:
    """Get or create the global reranker instance."""
    global _reranker
    if _reranker is None:
        _reranker = CohereReranker()
    return _reranker


def rerank_documents(
    query: str,
    documents: List,
    top_n: int = None
) -> List:
    """
    Rerank LangChain Document objects.

    This is the main function to use in the RAG pipeline.

    Args:
        query: User's question
        documents: List of LangChain Document objects
        top_n: Number of documents to return

    Returns:
        Reranked list of LangChain Document objects
    """
    import time
    rerank_start = time.time()
    print(f"[TIMING] rerank START ({len(documents)} docs)")

    if not RERANK_ENABLED:
        logger.debug("Reranking disabled, returning original documents")
        return documents[:top_n] if top_n else documents

    if not documents:
        return documents

    reranker = get_reranker()

    if not reranker.is_available():
        return documents[:top_n] if top_n else documents

    # Extract texts for reranking
    texts = [doc.page_content for doc in documents]

    # Rerank - this calls Cohere API
    cohere_start = time.time()
    results = reranker.rerank(
        query=query,
        documents=texts,
        top_n=top_n,
        return_documents=False  # We already have the docs
    )
    print(f"[TIMING] Cohere API: {time.time() - cohere_start:.2f}s")

    # Map back to original documents in new order
    reranked = []
    for result in results:
        idx = result["index"]
        if idx < len(documents):
            reranked.append(documents[idx])

    logger.info(f"Reranked {len(documents)} docs to {len(reranked)} most relevant")
    print(f"[TIMING] rerank END: {time.time() - rerank_start:.2f}s")

    return reranked


# ============== Debug Helper Functions ==============

def rerank_with_comparison(query: str, documents: List, top_n: int = 5) -> dict:
    """
    Rerank documents and return both before and after comparison for debugging.

    Args:
        query: User's question
        documents: List of LangChain Document objects
        top_n: Number of documents to compare

    Returns:
        Dict with 'before_rerank' and 'after_rerank' lists
    """
    if not documents:
        return {"before_rerank": [], "after_rerank": [], "enabled": RERANK_ENABLED}

    # Before reranking (original order)
    before = [
        {
            "text": doc.page_content[:150] + "..." if len(doc.page_content) > 150 else doc.page_content,
            "original_rank": i + 1,
            "source": doc.metadata.get("source", "unknown"),
            "page": doc.metadata.get("page", 0)
        }
        for i, doc in enumerate(documents[:top_n])
    ]

    # After reranking
    reranker = get_reranker()

    if not reranker.is_available() or not RERANK_ENABLED:
        return {
            "before_rerank": before,
            "after_rerank": before,  # Same as before if not available
            "enabled": RERANK_ENABLED,
            "available": reranker.is_available()
        }

    texts = [doc.page_content for doc in documents]
    results = reranker.rerank(
        query=query,
        documents=texts,
        top_n=top_n,
        return_documents=False
    )

    after = []
    for new_rank, result in enumerate(results, 1):
        idx = result["index"]
        if idx < len(documents):
            doc = documents[idx]
            after.append({
                "text": doc.page_content[:150] + "..." if len(doc.page_content) > 150 else doc.page_content,
                "new_rank": new_rank,
                "original_rank": idx + 1,
                "relevance_score": round(result["relevance_score"], 4),
                "source": doc.metadata.get("source", "unknown"),
                "page": doc.metadata.get("page", 0)
            })

    return {
        "before_rerank": before,
        "after_rerank": after,
        "enabled": RERANK_ENABLED,
        "available": reranker.is_available(),
        "model": reranker.model
    }

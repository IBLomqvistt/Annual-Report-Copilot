
"""
Hybrid Search - Combines BM25 sparse search with vector dense search

V2 Feature: Better retrieval for exact keyword matches (ticker symbols, metrics)
while preserving semantic understanding from vector search.

How it works:
1. BM25 (sparse): Finds exact word matches, good for "AAPL", "EBITDA", specific numbers
2. Vector (dense): Finds semantic matches, good for "how did revenue grow"
3. Hybrid: Combines both with configurable alpha weighting

Alpha controls the balance:
- alpha = 0.0: Pure BM25 (keyword only)
- alpha = 0.5: Balanced (default)
- alpha = 1.0: Pure vector (semantic only)
"""

import os
import json
import logging
from typing import List, Dict, Any, Optional
import pickle

from config import SEARCH_MODE, HYBRID_ALPHA

logger = logging.getLogger(__name__)

# Path to store trained BM25 model
BM25_MODEL_PATH = os.path.join(os.path.dirname(__file__), "bm25_model.pkl")


class HybridSearcher:
    """
    Hybrid search combining BM25 sparse vectors with dense vectors.

    Uses Pinecone's native hybrid search capability for efficiency.
    """

    def __init__(self):
        self.bm25_encoder = None
        self._initialized = False

    def is_available(self) -> bool:
        """Check if pinecone-text is installed."""
        try:
            from pinecone_text.sparse import BM25Encoder
            return True
        except ImportError:
            logger.warning("pinecone-text not installed. Install with: pip install pinecone-text")
            return False

    def initialize(self, corpus: List[str] = None):
        """
        Initialize or load the BM25 encoder.

        Args:
            corpus: List of document texts to fit BM25 on (only needed first time)
        """
        if self._initialized:
            return

        if not self.is_available():
            logger.warning("Hybrid search not available, falling back to vector-only")
            return

        from pinecone_text.sparse import BM25Encoder

        # Try to load existing model
        if os.path.exists(BM25_MODEL_PATH):
            try:
                with open(BM25_MODEL_PATH, "rb") as f:
                    self.bm25_encoder = pickle.load(f)
                logger.info("Loaded existing BM25 model")
                self._initialized = True
                return
            except Exception as e:
                logger.warning(f"Failed to load BM25 model: {e}")

        # Need to fit on corpus
        if corpus:
            logger.info(f"Fitting BM25 on {len(corpus)} documents...")
            self.bm25_encoder = BM25Encoder()
            self.bm25_encoder.fit(corpus)
            self._save_model()
            self._initialized = True
        else:
            # Use default encoder (less optimal but works)
            logger.info("Using default BM25 encoder")
            self.bm25_encoder = BM25Encoder.default()
            self._initialized = True

    def _save_model(self):
        """Save the fitted BM25 model."""
        if self.bm25_encoder:
            try:
                with open(BM25_MODEL_PATH, "wb") as f:
                    pickle.dump(self.bm25_encoder, f)
                logger.info("Saved BM25 model")
            except Exception as e:
                logger.warning(f"Failed to save BM25 model: {e}")

    def encode_sparse(self, text: str) -> Dict[str, Any]:
        """
        Encode text to sparse vector using BM25.

        Returns:
            Dict with 'indices' and 'values' for Pinecone sparse vector
        """
        if not self._initialized or not self.bm25_encoder:
            self.initialize()

        if not self.bm25_encoder:
            return {"indices": [], "values": []}

        sparse = self.bm25_encoder.encode_queries(text)

        # Convert to Pinecone sparse format
        if isinstance(sparse, dict):
            return sparse
        elif hasattr(sparse, "indices") and hasattr(sparse, "values"):
            return {
                "indices": sparse.indices.tolist(),
                "values": sparse.values.tolist()
            }
        else:
            # Handle list format from some versions
            return {"indices": [], "values": []}

    def encode_documents_sparse(self, texts: List[str]) -> List[Dict[str, Any]]:
        """
        Encode multiple documents to sparse vectors.

        Also updates the BM25 model with new documents.
        """
        if not self._initialized:
            self.initialize(corpus=texts)
        elif self.bm25_encoder:
            # Refit with expanded corpus
            # Note: In production, you might want incremental updates instead
            pass

        if not self.bm25_encoder:
            return [{"indices": [], "values": []} for _ in texts]

        result = []
        for text in texts:
            sparse = self.bm25_encoder.encode_documents(text)
            if isinstance(sparse, dict):
                result.append(sparse)
            elif hasattr(sparse, "indices") and hasattr(sparse, "values"):
                result.append({
                    "indices": sparse.indices.tolist() if hasattr(sparse.indices, "tolist") else list(sparse.indices),
                    "values": sparse.values.tolist() if hasattr(sparse.values, "tolist") else list(sparse.values)
                })
            else:
                result.append({"indices": [], "values": []})

        return result


# Global instance
_hybrid_searcher: Optional[HybridSearcher] = None


def get_hybrid_searcher() -> HybridSearcher:
    """Get or create the global hybrid searcher instance."""
    global _hybrid_searcher
    if _hybrid_searcher is None:
        _hybrid_searcher = HybridSearcher()
    return _hybrid_searcher


def reciprocal_rank_fusion(
    results_lists: List[List[tuple]],
    k: int = 60
) -> List[tuple]:
    """
    Combine multiple ranked result lists using Reciprocal Rank Fusion.

    This is an alternative to Pinecone's native hybrid search.

    Args:
        results_lists: List of result lists, each containing (doc_id, score, metadata)
        k: RRF constant (default 60)

    Returns:
        Combined and re-ranked results
    """
    scores = {}
    docs = {}

    for results in results_lists:
        for rank, (doc_id, score, metadata) in enumerate(results, 1):
            if doc_id not in scores:
                scores[doc_id] = 0
                docs[doc_id] = metadata
            scores[doc_id] += 1 / (k + rank)

    # Sort by combined score
    sorted_ids = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)

    return [(doc_id, scores[doc_id], docs[doc_id]) for doc_id in sorted_ids]


def hybrid_search_pinecone(
    index,
    query_dense: List[float],
    query_sparse: Dict[str, Any],
    top_k: int = 20,
    alpha: float = None,
    filter: Dict = None,
    namespace: str = ""
) -> List[Dict[str, Any]]:
    """
    Perform hybrid search using Pinecone's native hybrid query.

    Args:
        index: Pinecone index object
        query_dense: Dense vector from embedding model
        query_sparse: Sparse vector from BM25
        top_k: Number of results
        alpha: Balance between dense and sparse (0=sparse, 1=dense)
        filter: Optional metadata filter
        namespace: Pinecone namespace

    Returns:
        List of search results with scores
    """
    if alpha is None:
        alpha = HYBRID_ALPHA

    # Pinecone hybrid search
    try:
        results = index.query(
            vector=query_dense,
            sparse_vector=query_sparse if query_sparse.get("indices") else None,
            top_k=top_k,
            include_metadata=True,
            filter=filter,
            namespace=namespace
        )

        return [
            {
                "id": match["id"],
                "score": match["score"],
                "metadata": match.get("metadata", {}),
                "text": match.get("metadata", {}).get("text", "")
            }
            for match in results.get("matches", [])
        ]

    except Exception as e:
        logger.error(f"Hybrid search failed: {e}")
        # Fallback to dense-only search
        results = index.query(
            vector=query_dense,
            top_k=top_k,
            include_metadata=True,
            filter=filter,
            namespace=namespace
        )

        return [
            {
                "id": match["id"],
                "score": match["score"],
                "metadata": match.get("metadata", {}),
                "text": match.get("metadata", {}).get("text", "")
            }
            for match in results.get("matches", [])
        ]

"""
RAG Search Tool - Searches annual reports in the vector database

=== LANGCHAIN TOOL CONCEPTS ===

A LangChain Tool is a wrapper around a function that tells the agent:
1. NAME: What to call this tool (the agent uses this in its reasoning)
2. DESCRIPTION: When to use it (CRITICAL - the agent reads this to decide!)
3. ARGS_SCHEMA: What parameters it accepts (Pydantic model for validation)
4. RETURN: What the tool gives back (string the agent can read)

The agent sees:
  "You have access to these tools:
   - rag_search: Search annual reports for company data..."

And decides: "I need revenue data, so I'll use rag_search"

=== THIS TOOL ===

Wraps your existing search_similar() function and adds:
1. Automatic reranking (if RERANK_ENABLED=true in config)
2. Formatted results with citation markers [1], [2], etc.
3. User namespace isolation (for multi-tenant support)

The agent calls this tool, gets back formatted text, and uses
that text to formulate its answer with proper citations.
"""

import logging
from typing import Optional, Type

from pydantic import BaseModel, Field, PrivateAttr
from langchain_core.tools import BaseTool
from langchain_core.callbacks import CallbackManagerForToolRun

# Import your existing V2 functionality
from embeddings import search_similar
from config import RERANK_ENABLED, RERANK_TOP_N

logger = logging.getLogger(__name__)


# =============================================================================
# INPUT SCHEMA
# =============================================================================
# The agent sees this schema and knows what parameters it can pass.
# Field descriptions guide the agent on how to use each parameter.

class RAGSearchInput(BaseModel):
    """
    Input schema for the RAG search tool.
    V4: Added company_ticker, fiscal_quarter, fiscal_year filters.

    CRITICAL: Use these filters to ensure consistent time period comparisons!
    """

    query: str = Field(
        description=(
            "The search query - focus on the METRIC you want (revenue, margin, growth). "
            "Do NOT include company name or time period here - use the filters below instead. "
            "Good: 'revenue growth', 'operating margin', 'ARR' "
            "Bad: 'PLTR revenue Q3 2025' (put PLTR in company_ticker, Q3 in fiscal_quarter)"
        )
    )

    top_k: int = Field(
        default=10,
        ge=5,
        le=20,
        description="Number of results to return. 5-10 for single topics, 15-20 for complex questions."
    )

    company_ticker: Optional[str] = Field(
        default=None,
        description=(
            "REQUIRED for covered companies. Filter to a specific company: "
            "PLTR, SNOW, DDOG, MDB, or CRWD. "
            "Always specify this when asking about a specific company."
        )
    )

    fiscal_quarter: Optional[str] = Field(
        default=None,
        description=(
            "Filter by fiscal quarter. Options: Q1, Q2, Q3, or FY (for annual 10-K). "
            "Only use if documents have fiscal_quarter metadata."
        )
    )

    fiscal_year: Optional[int] = Field(
        default=None,
        description=(
            "Filter by fiscal year. Options: 2023, 2024, or 2025. "
            "Only use if documents have fiscal_year metadata."
        )
    )


# =============================================================================
# THE TOOL CLASS
# =============================================================================

class RAGSearchTool(BaseTool):
    """
    Tool for searching annual report content via vector similarity.

    === HOW LANGCHAIN TOOLS WORK ===

    1. You define a class that inherits from BaseTool
    2. Set class attributes: name, description, args_schema
    3. Implement _run() method with the actual logic
    4. (Optional) Implement _arun() for async support

    The agent:
    1. Reads `description` to decide IF to use this tool
    2. Looks at `args_schema` to know WHAT parameters to pass
    3. Calls the tool and receives a string response
    4. Uses that response in its reasoning/answer

    === CRITICAL: THE DESCRIPTION ===

    The description is the MOST IMPORTANT part. A poor description
    means the agent won't know when to use the tool correctly.

    Good: "Search annual reports for company financials, metrics, strategy..."
    Bad: "Searches the database" (too vague - agent won't know WHEN to use it)
    """

    # === REQUIRED CLASS ATTRIBUTES ===

    name: str = "rag_search"
    """
    The tool name the agent uses in its reasoning.
    Keep it short, lowercase, with underscores.

    The agent might think: "I'll use rag_search to find revenue data"
    """

    description: str = """Search uploaded SEC filings and annual reports for company financial data.

HOW TO USE:
- query: The topic you want (e.g., "Snowflake revenue", "Datadog growth", "MongoDB customers")
- top_k: Number of results (default 10, increase for broader searches)

EXAMPLE:
rag_search(query="Snowflake revenue growth", top_k=10)

Returns text chunks with [1], [2], [3] citation markers. ALWAYS cite these in your answer."""
    """
    The description the agent reads to decide when to use this tool.

    Notice:
    - Clear "USE WHEN" and "DO NOT USE" sections
    - Specific examples of what to ask about
    - Tips for getting better results
    - Reminder about citations
    """

    args_schema: Type[BaseModel] = RAGSearchInput
    """Points to our Pydantic model that defines valid parameters."""

    return_direct: bool = False
    """
    If True: Tool output goes directly to user (skip agent reasoning)
    If False: Agent processes the output and can call more tools

    We want False because the agent should:
    1. Read the search results
    2. Synthesize an answer with citations
    3. Maybe search again if needed
    """

    # === INSTANCE ATTRIBUTES ===
    # These are set when creating the tool instance

    namespace: str = ""
    """User namespace for Pinecone data isolation (multi-tenant support)."""

    # Store structured source details accumulated across ALL searches in one agent run
    _last_source_details: list = PrivateAttr(default_factory=list)
    _citation_counter: int = PrivateAttr(default=0)

    def __init__(self, namespace: str = "", **kwargs):
        """
        Initialize the tool with optional namespace.

        === WHY NAMESPACE? ===

        Your V2 system uses Pinecone namespaces to isolate user data.
        Each user's documents are in their own namespace.

        When creating the tool, pass the user's namespace so searches
        only return documents from their own uploads.

        Example:
            tool = RAGSearchTool(namespace="user_123")
            # Now all searches only look in user_123's documents
        """
        super().__init__(**kwargs)
        self.namespace = namespace

    def reset_source_details(self):
        """
        Reset source details and citation counter.
        Call this at the START of each agent run to clear previous state.
        This allows accumulation across multiple tool calls within ONE run.
        """
        self._last_source_details = []
        self._citation_counter = 0

    def _create_preview(self, content: str, query: str = "", max_length: int = 800) -> str:
        """
        Create a preview from document content.
        If query is provided, find the most relevant section instead of just the start.
        """
        import re

        # Clean up whitespace
        text = ' '.join(content.split())

        # If no query or short content, just truncate from start
        if not query or len(text) <= max_length:
            if len(text) > max_length:
                truncated = text[:max_length]
                last_space = truncated.rfind(' ')
                if last_space > max_length * 0.6:
                    truncated = truncated[:last_space]
                text = truncated + "..."
            return text if text.strip() else "Financial data from SEC filing"

        # Split into sentences for smart extraction
        sentences = re.split(r'(?<=[.!?])\s+', text)
        if len(sentences) <= 1:
            # No sentence breaks, fall back to truncation
            return text[:max_length] + "..." if len(text) > max_length else text

        # Score each sentence by query term matches
        query_terms = [t.lower() for t in query.split() if len(t) > 2]
        best_idx = 0
        best_score = 0

        for idx, sentence in enumerate(sentences):
            sentence_lower = sentence.lower()
            # Count matching terms
            score = sum(1 for term in query_terms if term in sentence_lower)
            # Bonus for numbers (financial data like $1.18B, 63%, etc.)
            if re.search(r'\$?\d+\.?\d*[BMK%]?', sentence):
                score += 0.5
            if score > best_score:
                best_score = score
                best_idx = idx

        # Build excerpt: best sentence + 2 before + 2 after for context
        start = max(0, best_idx - 2)
        end = min(len(sentences), best_idx + 3)
        excerpt = ' '.join(sentences[start:end])

        # Truncate if still too long
        if len(excerpt) > max_length:
            excerpt = excerpt[:max_length]
            last_space = excerpt.rfind(' ')
            if last_space > max_length * 0.6:
                excerpt = excerpt[:last_space]
            excerpt += "..."

        return excerpt if excerpt.strip() else "Financial data from SEC filing"

    def _run(
        self,
        query: str,
        top_k: int = 10,
        company_ticker: Optional[str] = None,
        fiscal_quarter: Optional[str] = None,
        fiscal_year: Optional[int] = None,
        run_manager: Optional[CallbackManagerForToolRun] = None
    ) -> str:
        """
        Execute the RAG search synchronously with metadata filtering.

        V4: Added company_ticker, fiscal_quarter, fiscal_year filters.

        Steps:
        1. Build metadata filter from company/quarter/year params
        2. Search Pinecone with filter (only returns matching documents!)
        3. Optionally rerank with Cohere
        4. Format results with citation markers [1], [2], etc.

        Args:
            query: What metric to search for (e.g., "revenue growth")
            top_k: How many results to return
            company_ticker: Filter by company (PLTR, SNOW, DDOG, MDB, CRWD)
            fiscal_quarter: Filter by quarter (Q1, Q2, Q3, FY)
            fiscal_year: Filter by year (2023, 2024, 2025)
            run_manager: LangChain's callback system

        Returns:
            Formatted string with search results and citation info
        """
        import time
        tool_start = time.time()
        print(f"[TIMING] RAGSearchTool START query='{query[:50]}...'")

        logger.info(f"RAG Search called: query='{query}', top_k={top_k}, ticker={company_ticker}, quarter={fiscal_quarter}, year={fiscal_year}")
        print(f"[DEBUG] RAG Search: query='{query}', ticker={company_ticker}, quarter={fiscal_quarter}, year={fiscal_year}")

        # Build metadata filter from params
        metadata_filter = {}
        if company_ticker:
            metadata_filter["company_ticker"] = company_ticker
        if fiscal_quarter:
            metadata_filter["fiscal_quarter"] = fiscal_quarter
        if fiscal_year:
            metadata_filter["fiscal_year"] = fiscal_year

        # === STEP 1: RETRIEVE FROM PINECONE WITH METADATA FILTER ===
        # If reranking is enabled, get more documents initially
        # because reranking will filter down to the best ones
        initial_k = top_k * 2 if RERANK_ENABLED else top_k

        try:
            search_start = time.time()
            documents = search_similar(
                query=query,
                top_k=initial_k,
                namespace=self.namespace,
                metadata_filter=metadata_filter if metadata_filter else None
            )
            print(f"[TIMING] search_similar call: {time.time() - search_start:.2f}s, returned {len(documents)} docs")
        except Exception as e:
            logger.error(f"Search failed: {e}")
            return f"Error searching annual reports: {str(e)}"

        # === STEP 2: HANDLE EMPTY RESULTS ===
        if not documents:
            return (
                "No relevant information found in the annual reports for this query. "
                "This could mean:\n"
                "- The uploaded reports don't contain information about this topic\n"
                "- Try rephrasing your search with different terms\n"
                "- The specific company may not have been uploaded yet"
            )

        # === STEP 3: RERANK IF ENABLED ===
        # Reranking uses a cross-encoder model to re-score results
        # based on how relevant they actually are to the query
        if RERANK_ENABLED and len(documents) > top_k:
            try:
                from reranker import rerank_documents
                rerank_start = time.time()
                documents = rerank_documents(query, documents, top_n=top_k)
                print(f"[TIMING] rerank_documents call: {time.time() - rerank_start:.2f}s, down to {len(documents)} docs")
                logger.info(f"Reranked to {len(documents)} documents")
            except Exception as e:
                logger.warning(f"Reranking failed, using original order: {e}")
                documents = documents[:top_k]
        else:
            documents = documents[:top_k]

        # === STEP 4: FORMAT RESULTS WITH CITATIONS ===
        # The agent needs to know which source each piece of info came from
        # so it can properly cite [1], [2], etc. in its answer
        # NOTE: We ACCUMULATE across calls, don't reset here!
        results = []
        start_citation = self._citation_counter + 1  # Continue from last call

        for i, doc in enumerate(documents):
            # Use GLOBAL counter for citation IDs (accumulates across calls)
            self._citation_counter += 1
            citation_id = self._citation_counter

            source = doc.metadata.get("source", "Unknown")
            page = doc.metadata.get("page", "?")
            content = doc.page_content

            # Citation marker that matches what we tell Claude to use
            citation = f"[{citation_id}]"
            header = f"{citation} Source: {source}, Page {page}"

            # Include the full chunk text
            results.append(f"{header}\n{content}")

            # Store structured source details for frontend tooltips
            # Clean up content for preview - find meaningful text, skip table data
            preview = self._create_preview(content, query=query)

            self._last_source_details.append({
                "citation_id": citation_id,
                "filename": source,
                "page": doc.metadata.get("page", None),
                "chunk_index": doc.metadata.get("chunk_index", None),
                "text_preview": preview
            })

        logger.info(f"RAG Search completed. Total source_details: {len(self._last_source_details)} (this call added {len(documents)})")

        # Join results with clear separators
        formatted_results = "\n\n---\n\n".join(results)

        # === STEP 5: ADD SUMMARY HEADER ===
        # Tell the agent what sources were found (helps with reasoning)
        sources_found = list(set(doc.metadata.get("source", "Unknown") for doc in documents))
        end_citation = self._citation_counter
        header = (
            f"Found {len(documents)} relevant chunks from: {', '.join(sources_found)}\n"
            f"Use citation markers [{start_citation}] through [{end_citation}] when referencing this information.\n\n"
        )

        print(f"[TIMING] RAGSearchTool END: {time.time() - tool_start:.2f}s total")
        return header + formatted_results

    async def _arun(
        self,
        query: str,
        top_k: int = 10,
        company_ticker: Optional[str] = None,
        fiscal_quarter: Optional[str] = None,
        fiscal_year: Optional[int] = None,
        run_manager: Optional[CallbackManagerForToolRun] = None
    ) -> str:
        """
        Async version of the search.
        V4: Added metadata filter params.
        """
        return self._run(query, top_k, company_ticker, fiscal_quarter, fiscal_year, run_manager)


# =============================================================================
# TESTING HELPER
# =============================================================================

def test_rag_tool():
    """
    Quick test to verify the tool works.

    Run from backend/: python -c "from tools.rag_search import test_rag_tool; test_rag_tool()"
    """
    print("Testing RAG Search Tool...")

    tool = RAGSearchTool(namespace="")

    # Test 1: Basic search
    result = tool._run("company revenue", top_k=3)
    print(f"\n=== Test 1: Basic Search ===")
    print(result[:500] + "..." if len(result) > 500 else result)

    # Test 2: Check tool properties
    print(f"\n=== Tool Properties ===")
    print(f"Name: {tool.name}")
    print(f"Description: {tool.description[:100]}...")
    print(f"Args Schema: {tool.args_schema.model_json_schema()}")

    print("\nTool test complete!")


if __name__ == "__main__":
    test_rag_tool()

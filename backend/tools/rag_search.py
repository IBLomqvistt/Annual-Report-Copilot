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

from pydantic import BaseModel, Field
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
        default="Q3",
        description=(
            "Filter by fiscal quarter. Options: Q1, Q2, Q3, or FY (for annual 10-K). "
            "Default: Q3 (most recent quarterly data). "
            "ALWAYS use the same quarter when comparing multiple companies!"
        )
    )

    fiscal_year: Optional[int] = Field(
        default=2025,
        description=(
            "Filter by fiscal year. Options: 2023, 2024, or 2025. "
            "Default: 2025 (most recent data). "
            "ALWAYS use the same year when comparing multiple companies!"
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

    description: str = """Search SEC filings (10-K, 10-Q) for company financial data.

COVERAGE: PLTR, SNOW, DDOG, MDB, CRWD (Q1 2023 - Q3 2025)

HOW TO USE - ALWAYS specify filters:
1. query: The METRIC you want (revenue, margin, ARR, growth)
2. company_ticker: Which company (PLTR, SNOW, DDOG, MDB, CRWD)
3. fiscal_quarter: Q3 (default), Q1, Q2, or FY
4. fiscal_year: 2025 (default), 2024, or 2023

CORRECT USAGE:
rag_search(query="revenue growth", company_ticker="PLTR", fiscal_quarter="Q3", fiscal_year=2025)

WRONG USAGE:
rag_search(query="PLTR revenue Q3 2025")  # DON'T put company/time in query!

FOR COMPARISONS - search each company with SAME quarter:
1. rag_search(query="revenue", company_ticker="PLTR", fiscal_quarter="Q3", fiscal_year=2025)
2. rag_search(query="revenue", company_ticker="SNOW", fiscal_quarter="Q3", fiscal_year=2025)
3. rag_search(query="revenue", company_ticker="DDOG", fiscal_quarter="Q3", fiscal_year=2025)
...

Returns text chunks with [1], [2], [3] citations. ALWAYS cite in your answer."""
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

    def _run(
        self,
        query: str,
        top_k: int = 10,
        company_ticker: Optional[str] = None,
        fiscal_quarter: Optional[str] = "Q3",
        fiscal_year: Optional[int] = 2025,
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
        logger.info(f"RAG Search: query='{query}', ticker={company_ticker}, quarter={fiscal_quarter}, year={fiscal_year}")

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
            documents = search_similar(
                query=query,
                top_k=initial_k,
                namespace=self.namespace,
                metadata_filter=metadata_filter if metadata_filter else None
            )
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
                documents = rerank_documents(query, documents, top_n=top_k)
                logger.info(f"Reranked to {len(documents)} documents")
            except Exception as e:
                logger.warning(f"Reranking failed, using original order: {e}")
                documents = documents[:top_k]
        else:
            documents = documents[:top_k]

        # === STEP 4: FORMAT RESULTS WITH CITATIONS ===
        # The agent needs to know which source each piece of info came from
        # so it can properly cite [1], [2], etc. in its answer
        results = []
        for i, doc in enumerate(documents, 1):
            source = doc.metadata.get("source", "Unknown")
            page = doc.metadata.get("page", "?")

            # Citation marker that matches what we tell Claude to use
            citation = f"[{i}]"
            header = f"{citation} Source: {source}, Page {page}"

            # Include the full chunk text
            results.append(f"{header}\n{doc.page_content}")

        # Join results with clear separators
        formatted_results = "\n\n---\n\n".join(results)

        # === STEP 5: ADD SUMMARY HEADER ===
        # Tell the agent what sources were found (helps with reasoning)
        sources_found = list(set(doc.metadata.get("source", "Unknown") for doc in documents))
        header = (
            f"Found {len(documents)} relevant chunks from: {', '.join(sources_found)}\n"
            f"Use citation markers [1] through [{len(documents)}] when referencing this information.\n\n"
        )

        return header + formatted_results

    async def _arun(
        self,
        query: str,
        top_k: int = 10,
        company_ticker: Optional[str] = None,
        fiscal_quarter: Optional[str] = "Q3",
        fiscal_year: Optional[int] = 2025,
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

"""
Web Search Tool - Searches the web for real-time information using Tavily API

=== WHY WEB SEARCH? ===

Annual reports contain historical data (revenue, profits from past fiscal years).
But users often want CURRENT information:
- "What is NVIDIA's stock price today?"
- "Latest news about Apple?"
- "Current market cap of Microsoft?"

This tool fills that gap by searching the web for real-time data.

=== HOW TAVILY WORKS ===

Tavily is a search API designed specifically for AI agents:
1. You send a query
2. Tavily searches the web
3. Returns clean, structured results (not raw HTML)
4. Results are optimized for LLM consumption

The agent sees results like:
    [1] Source: finance.yahoo.com
    NVIDIA (NVDA) stock closed at $875.28, up 2.3%...

=== AGENT TOOL SELECTION ===

With both rag_search and web_search, the agent must decide which to use.
This decision is based on the tool DESCRIPTIONS:

    rag_search: "Search annual reports for company financials..."
    web_search: "Search for current stock prices, recent news..."

The agent reads these and thinks:
    "User wants today's stock price → that's real-time → use web_search"
    "User wants 2024 revenue → that's historical → use rag_search"

This is why good tool descriptions are CRITICAL.
"""

import logging
from typing import Optional, Type

from pydantic import BaseModel, Field
from langchain_core.tools import BaseTool
from langchain_core.callbacks import CallbackManagerForToolRun

from config import TAVILY_API_KEY

logger = logging.getLogger(__name__)


# =============================================================================
# INPUT SCHEMA
# =============================================================================

class WebSearchInput(BaseModel):
    """
    Input schema for the web search tool.

    The agent reads these field descriptions to understand how to use the tool.
    """

    query: str = Field(
        description=(
            "The search query for finding current/real-time information. "
            "Be specific and include company names and what you're looking for. "
            "Examples: 'NVIDIA stock price today', 'Apple latest news January 2025', "
            "'Microsoft current market cap'"
        )
    )

    max_results: int = Field(
        default=5,
        ge=1,
        le=10,
        description=(
            "Number of search results to return (1-10). "
            "Use 3-5 for specific questions, 7-10 for broader research."
        )
    )


# =============================================================================
# THE TOOL CLASS
# =============================================================================

class WebSearchTool(BaseTool):
    """
    Tool for searching the web using Tavily API.

    === WHEN THE AGENT USES THIS ===

    The agent reads the description below and decides to use this tool when:
    - User asks about current/real-time data
    - User wants recent news or events
    - Information that changes frequently (stock prices, market data)

    The agent will NOT use this for:
    - Historical company data from annual reports (uses rag_search instead)
    - Questions about specific fiscal year results
    """

    name: str = "web_search"
    """Short name the agent uses to call this tool."""

    description: str = """Search the web for current, real-time information.

USE THIS TOOL WHEN the user asks about:
- Current stock prices ("What is NVIDIA's stock price today?")
- Recent news or events ("Latest news about Apple")
- Real-time market data (today's trading volume, current PE ratios)
- Current market cap or valuation
- Recent company announcements or press releases
- Information that changes frequently and wouldn't be in annual reports

DO NOT USE THIS TOOL WHEN:
- User asks about historical financials from annual reports (use rag_search)
- User asks about specific fiscal year data like "2024 revenue" (use rag_search)
- User asks about company strategy or business segments from filings (use rag_search)

The web provides CURRENT data. Annual reports provide HISTORICAL data. Choose accordingly.

Results include source URLs for reference."""
    """
    Critical description that guides the agent's decision.

    Notice the clear USE/DO NOT USE sections that help the agent
    decide between web_search and rag_search.
    """

    args_schema: Type[BaseModel] = WebSearchInput
    """Points to the Pydantic model defining valid parameters."""

    return_direct: bool = False
    """
    False = Agent processes the output before responding.
    This allows the agent to combine web results with its reasoning.
    """

    def _run(
        self,
        query: str,
        max_results: int = 5,
        run_manager: Optional[CallbackManagerForToolRun] = None
    ) -> str:
        """
        Execute the web search synchronously.

        Args:
            query: What to search for
            max_results: How many results to return
            run_manager: LangChain callback system

        Returns:
            Formatted string with search results
        """
        logger.info(f"Web Search Tool called: query='{query}', max_results={max_results}")

        # Check if API key is configured
        if not TAVILY_API_KEY:
            return (
                "Error: Web search is not configured. TAVILY_API_KEY is missing. "
                "I can only search annual reports using rag_search. "
                "For current stock prices or news, please check financial websites directly."
            )

        try:
            # Import Tavily client
            from tavily import TavilyClient

            client = TavilyClient(api_key=TAVILY_API_KEY)

            # Execute search
            response = client.search(
                query=query,
                max_results=max_results,
                search_depth="basic",  # "basic" is faster, "advanced" for deeper search
                include_answer=True,   # Get a direct answer if available
                include_raw_content=False  # We don't need raw HTML
            )

            # Format results
            results = []

            # Include the direct answer if available
            if response.get("answer"):
                results.append(f"**Quick Answer:** {response['answer']}\n")

            # Format each search result
            for i, result in enumerate(response.get("results", []), 1):
                title = result.get("title", "No title")
                url = result.get("url", "")
                content = result.get("content", "No content")

                # Truncate long content
                if len(content) > 500:
                    content = content[:500] + "..."

                results.append(
                    f"[{i}] **{title}**\n"
                    f"Source: {url}\n"
                    f"{content}"
                )

            if not results:
                return f"No web results found for '{query}'. Try rephrasing your search."

            # Add header with search info
            header = (
                f"Web search results for: \"{query}\"\n"
                f"Found {len(response.get('results', []))} results:\n\n"
            )

            return header + "\n\n---\n\n".join(results)

        except ImportError:
            logger.error("tavily package not installed")
            return (
                "Error: The tavily package is not installed. "
                "Please install it with: pip install tavily-python"
            )
        except Exception as e:
            logger.error(f"Web search failed: {e}")
            return f"Error performing web search: {str(e)}"

    async def _arun(
        self,
        query: str,
        max_results: int = 5,
        run_manager: Optional[CallbackManagerForToolRun] = None
    ) -> str:
        """
        Async version of web search.

        For now, just calls the sync version.
        Could be made truly async with aiohttp if needed.
        """
        return self._run(query, max_results, run_manager)


# =============================================================================
# TESTING HELPER
# =============================================================================

def test_web_search_tool():
    """
    Quick test to verify the tool works.

    Run from backend/: python -c "from tools.web_search import test_web_search_tool; test_web_search_tool()"
    """
    print("Testing Web Search Tool...")
    print("=" * 50)

    tool = WebSearchTool()

    # Test 1: Check tool properties
    print(f"\n=== Tool Properties ===")
    print(f"Name: {tool.name}")
    print(f"Description: {tool.description[:100]}...")

    # Test 2: Run a search (only if API key is set)
    if TAVILY_API_KEY:
        print(f"\n=== Test Search ===")
        result = tool._run("NVIDIA stock price", max_results=3)
        print(result[:800] + "..." if len(result) > 800 else result)
    else:
        print("\n=== Skipping live search (no API key) ===")
        print("Set TAVILY_API_KEY in .env to test live searches")

    print("\n" + "=" * 50)
    print("Web Search Tool test complete!")


if __name__ == "__main__":
    test_web_search_tool()

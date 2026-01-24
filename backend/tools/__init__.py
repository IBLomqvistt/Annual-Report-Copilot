"""
Tools Module - LangChain tools for the Annual Report Agent

This module contains all the tools that the agent can use.
Each tool wraps a specific capability and exposes it to the agent
with a name, description, and input schema.

V3: Initial release with RAG search tool
V3.1: Added web search tool (Tavily API)
V3.2: Added SEC scraper tool (auto-download 10-K filings)
"""

from tools.rag_search import RAGSearchTool
from tools.web_search import WebSearchTool
from tools.sec_scraper import SECScraperTool

__all__ = ["RAGSearchTool", "WebSearchTool", "SECScraperTool"]

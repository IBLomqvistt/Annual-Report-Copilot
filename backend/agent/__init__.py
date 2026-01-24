"""
Agent Module - LangChain agent for Annual Report analysis

This module contains the agent that orchestrates tool usage
to answer questions about annual reports.

=== WHAT IS AN AGENT? ===

An agent is an LLM that can:
1. REASON about what information it needs
2. DECIDE which tools to use
3. CALL tools and observe results
4. REPEAT until it has enough info to answer
5. GENERATE a final response

This is different from a chain (fixed sequence of steps).
The agent chooses its own path based on the question.

V3: Initial release with RAG search tool
"""

from agent.agent import create_annual_report_agent, run_agent

__all__ = ["create_annual_report_agent", "run_agent"]

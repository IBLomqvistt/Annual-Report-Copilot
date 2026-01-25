"""
Agent Module - Creates and runs the Annual Report analysis agent

=== LANGCHAIN/LANGGRAPH AGENT ARCHITECTURE ===

In LangChain 1.x+, agents are built using LangGraph, which provides:
- Graph-based execution (nodes and edges)
- Better state management
- More reliable tool calling

A LangGraph agent has these components:

1. LLM (The Brain)
   - Claude in your case
   - Does the reasoning and decides what to do

2. Tools (The Capabilities)
   - Functions the agent can call
   - RAGSearchTool searches your annual reports

3. create_react_agent (The Graph Builder)
   - Creates a pre-built ReAct agent graph
   - Handles the think -> act -> observe loop

=== HOW AN AGENT WORKS ===

The agent follows the ReAct pattern (Reasoning + Acting):

    User: "What was NVIDIA's revenue?"
           |
           v
    ┌─────────────────────────────────────────────────┐
    │ THOUGHT: I need to search for NVIDIA's revenue  │
    │          in the annual reports                  │
    │                                                 │
    │ ACTION: rag_search(                             │
    │           query="NVIDIA revenue",               │
    │           top_k=10                              │
    │         )                                       │
    └─────────────────────────────────────────────────┘
           |
           v
    ┌─────────────────────────────────────────────────┐
    │ OBSERVATION: Found 10 chunks...                 │
    │ [1] Source: nvidia-2024.pdf, Page 45            │
    │ Revenue for fiscal 2024 was $60.9 billion...    │
    └─────────────────────────────────────────────────┘
           |
           v
    ┌─────────────────────────────────────────────────┐
    │ THOUGHT: I found the revenue data. I can now    │
    │          answer the question with citations.    │
    │                                                 │
    │ FINAL ANSWER: NVIDIA's revenue for fiscal 2024  │
    │               was $60.9 billion [1]...          │
    └─────────────────────────────────────────────────┘

V3: Initial agent implementation with RAG search using LangGraph
"""

import logging
import re
from typing import Optional

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langgraph.prebuilt import create_react_agent

from config import ANTHROPIC_API_KEY
from tools.rag_search import RAGSearchTool
from tools.web_search import WebSearchTool
from tools.sec_scraper import SECScraperTool
from agent.prompts import AGENT_SYSTEM_PROMPT

logger = logging.getLogger(__name__)


# =============================================================================
# AGENT CONFIGURATION
# =============================================================================
# These could be moved to config.py later

AGENT_MODEL = "claude-sonnet-4-20250514"  # Claude Sonnet for tool calling
AGENT_TEMPERATURE = 0  # 0 = deterministic (good for factual answers)
AGENT_MAX_TOKENS = 4096  # Max response length


# =============================================================================
# LLM CREATION
# =============================================================================

def get_agent_llm() -> ChatAnthropic:
    """
    Create the Claude LLM instance for the agent.

    === WHY THESE SETTINGS? ===

    - model: Claude Sonnet balances quality, speed, and cost
    - temperature=0: Deterministic for consistent tool calling
    - max_tokens: Enough for detailed financial answers

    Returns:
        ChatAnthropic instance ready for agent use
    """
    return ChatAnthropic(
        model=AGENT_MODEL,
        anthropic_api_key=ANTHROPIC_API_KEY,
        temperature=AGENT_TEMPERATURE,
        max_tokens=AGENT_MAX_TOKENS
    )


# =============================================================================
# AGENT CREATION
# =============================================================================

def create_annual_report_agent(
    namespace: str = "",
    additional_tools: list = None
):
    """
    Create the annual report analysis agent using LangGraph.

    === THE CREATION PROCESS (LANGGRAPH) ===

    1. Initialize LLM (Claude)
    2. Create tools list (RAGSearchTool + any extras)
    3. Use create_react_agent() to build the agent graph
    4. The graph handles the ReAct loop automatically

    Args:
        namespace: User namespace for Pinecone data isolation
        additional_tools: Extra tools to include (web search, etc.)

    Returns:
        LangGraph agent ready to handle questions

    === EXAMPLE USAGE ===

    ```python
    agent = create_annual_report_agent(namespace="user_123")
    result = agent.invoke({
        "messages": [HumanMessage(content="What was NVIDIA's revenue?")]
    })
    ```
    """
    # === STEP 1: CREATE THE LLM ===
    llm = get_agent_llm()
    logger.info(f"Created LLM: {AGENT_MODEL}")

    # === STEP 2: CREATE TOOLS ===
    # Each tool is instantiated with the user's namespace
    # The agent reads each tool's description to decide which to use
    tools = [
        RAGSearchTool(namespace=namespace),  # For annual report data
        WebSearchTool(),  # For real-time data (stock prices, news)
        SECScraperTool(namespace=namespace)  # For auto-downloading SEC filings
    ]

    # Add any additional tools (for future: SEC scraper, calculator)
    if additional_tools:
        tools.extend(additional_tools)

    logger.info(f"Created {len(tools)} tools: {[t.name for t in tools]}")

    # === STEP 3: CREATE THE LANGGRAPH AGENT ===
    # create_react_agent builds a pre-configured ReAct agent:
    # - Uses Claude's native tool calling
    # - Handles the think -> act -> observe loop
    # - Returns a compiled graph ready to invoke

    agent = create_react_agent(
        model=llm,
        tools=tools,
        prompt=AGENT_SYSTEM_PROMPT
    )

    logger.info("LangGraph agent created successfully")
    return agent, tools  # Return tools too so we can access source_details


# =============================================================================
# AGENT EXECUTION
# =============================================================================

def run_agent(
    question: str,
    namespace: str = "",
    history: list[dict] = None
) -> dict:
    """
    Run the agent to answer a question.

    === THE MAIN ENTRY POINT ===

    This function:
    1. Creates an agent for the user's namespace
    2. Converts conversation history to LangChain format
    3. Invokes the agent with the question
    4. Extracts the answer and sources
    5. Returns structured response

    Args:
        question: User's question about annual reports
        namespace: User's Pinecone namespace (for data isolation)
        history: Previous messages as list of {"role": str, "content": str}
                 role should be "user" or "assistant"

    Returns:
        Dict with:
        - answer: The agent's response
        - sources: List of source filenames cited
        - intermediate_steps: Tool calls and observations (for debugging)

    === EXAMPLE ===

    ```python
    result = run_agent(
        question="What was NVIDIA's revenue in 2024?",
        namespace="user_123",
        history=[
            {"role": "user", "content": "Tell me about NVIDIA"},
            {"role": "assistant", "content": "NVIDIA is a tech company..."}
        ]
    )
    print(result["answer"])
    # "NVIDIA's revenue for fiscal 2024 was $60.9 billion [1]..."
    ```
    """
    import time
    total_start = time.time()
    logger.info(f"Running agent for question: '{question[:50]}...'")

    # === CREATE AGENT ===
    create_start = time.time()
    agent, tools = create_annual_report_agent(namespace=namespace)
    print(f"[TIMING] create_agent: {time.time() - create_start:.2f}s")

    # Find RAGSearchTool for extracting source_details later
    rag_tool = next((t for t in tools if t.name == "rag_search"), None)

    # Reset tool state to accumulate fresh source_details for this run
    if rag_tool:
        rag_tool.reset_source_details()
        logger.info("Reset RAG tool source_details for new agent run")

    # === BUILD MESSAGE LIST ===
    # LangGraph expects a list of messages
    messages = []

    # Add conversation history
    if history:
        # Limit to last 10 messages to avoid context overflow
        for msg in history[-10:]:
            if msg.get("role") == "user":
                messages.append(HumanMessage(content=msg["content"]))
            elif msg.get("role") == "assistant":
                messages.append(AIMessage(content=msg["content"]))

    # Add current question
    messages.append(HumanMessage(content=question))

    logger.info(f"Total messages including history: {len(messages)}")

    # === INVOKE AGENT ===
    try:
        invoke_start = time.time()
        result = agent.invoke({
            "messages": messages
        })
        print(f"[TIMING] agent.invoke() (Claude API + tools): {time.time() - invoke_start:.2f}s")

        # === EXTRACT ANSWER ===
        parse_start = time.time()
        # LangGraph returns messages in the result
        output_messages = result.get("messages", [])

        # Find the last AI message (the answer)
        answer = "I couldn't generate a response."
        for msg in reversed(output_messages):
            if isinstance(msg, AIMessage) and msg.content:
                answer = msg.content
                break

        # === EXTRACT SOURCES AND TOOL CALLS ===
        # Parse through messages to find tool calls and their results
        intermediate_steps = []
        sources = set()

        for msg in output_messages:
            # Check for tool calls in AI messages
            if isinstance(msg, AIMessage) and hasattr(msg, 'tool_calls') and msg.tool_calls:
                for tool_call in msg.tool_calls:
                    intermediate_steps.append({
                        "tool": tool_call.get("name", "unknown"),
                        "input": tool_call.get("args", {}),
                        "output": None  # Will be filled by tool message
                    })

            # Check for tool results
            if hasattr(msg, 'type') and msg.type == 'tool':
                # This is a tool result message
                content = str(msg.content)
                # Extract sources from tool output
                matches = re.findall(r'Source: ([^,\n]+\.pdf)', content)
                sources.update(matches)

                # Update the corresponding step with output
                if intermediate_steps:
                    intermediate_steps[-1]["output"] = content[:500] + "..." if len(content) > 500 else content

        logger.info(f"Agent completed. Sources: {list(sources)}")

        # Collect source_details from RAG tool for citation tooltips
        source_details = []
        if rag_tool and hasattr(rag_tool, '_last_source_details'):
            source_details = rag_tool._last_source_details
            logger.info(f"Collected {len(source_details)} source_details from RAG tool")
        else:
            logger.warning(f"RAG tool not found or no _last_source_details. rag_tool={rag_tool}")

        # Filter and RENUMBER citations to be sequential [1], [2], [3]...
        print(f"[DEBUG] source_details count: {len(source_details)}")
        if source_details:
            # Find citations in order of first appearance
            citation_pattern = r'\[(\d+)\]'
            seen = set()
            used_citations_ordered = []
            for match in re.findall(citation_pattern, answer):
                cid = int(match)
                if cid not in seen:
                    seen.add(cid)
                    used_citations_ordered.append(cid)

            print(f"[DEBUG] used_citations_ordered: {used_citations_ordered}")

            if used_citations_ordered:
                # Create mapping: old_id -> new_id (1-indexed)
                id_mapping = {old: new for new, old in enumerate(used_citations_ordered, 1)}
                print(f"[DEBUG] id_mapping: {id_mapping}")

                # Filter and renumber source_details
                source_details = [
                    {**detail, "citation_id": id_mapping[detail["citation_id"]]}
                    for detail in source_details
                    if detail.get("citation_id") in id_mapping
                ]
                # Sort by new citation_id
                source_details.sort(key=lambda x: x["citation_id"])

                # Update answer text: replace [old] with [new]
                print(f"[DEBUG] Answer BEFORE renumber: {answer[:200]}...")
                for old_id, new_id in sorted(id_mapping.items(), key=lambda x: -x[0]):
                    answer = answer.replace(f"[{old_id}]", f"[§{new_id}§]")
                answer = answer.replace("§", "")  # Remove temp markers
                print(f"[DEBUG] Answer AFTER renumber: {answer[:200]}...")

                logger.info(f"Renumbered {len(source_details)} citations: {id_mapping}")

        print(f"[TIMING] parse_results: {time.time() - parse_start:.2f}s")
        print(f"[TIMING] run_agent TOTAL: {time.time() - total_start:.2f}s")
        return {
            "answer": answer,
            "sources": list(sources),
            "source_details": source_details,
            "intermediate_steps": intermediate_steps
        }

    except Exception as e:
        logger.error(f"Agent execution failed: {e}", exc_info=True)
        return {
            "answer": f"I encountered an error while processing your question: {str(e)}",
            "sources": [],
            "source_details": [],
            "intermediate_steps": []
        }


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def extract_sources_from_steps(steps: list) -> list[str]:
    """
    Extract unique source filenames from agent's intermediate steps.

    Args:
        steps: List of step dicts from run_agent

    Returns:
        List of unique source filenames
    """
    sources = set()

    for step in steps:
        output = step.get("output", "")
        if output:
            matches = re.findall(r'Source: ([^,\n]+\.pdf)', str(output))
            sources.update(matches)

    return list(sources)


def format_steps_for_response(steps: list) -> list[dict]:
    """
    Format intermediate steps for API response.

    Converts the raw steps into a cleaner format
    that's easier to display in the frontend.

    Args:
        steps: Raw intermediate_steps from run_agent

    Returns:
        List of dicts with tool, input, and output_preview
    """
    formatted = []

    for step in steps:
        output = step.get("output", "")
        formatted.append({
            "tool": step.get("tool", "unknown"),
            "input": step.get("input", {}),
            "output_preview": (
                str(output)[:300] + "..."
                if len(str(output)) > 300
                else str(output)
            )
        })

    return formatted


# =============================================================================
# STREAMING SUPPORT
# =============================================================================

def _extract_text_from_content(content) -> str:
    """
    Extract text from various content formats returned by Claude.

    Content can be:
    - A plain string
    - A list of content blocks (dicts or objects)
    - A ContentBlock object with .text attribute
    """
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        texts = []
        for item in content:
            # Dict with type="text"
            if isinstance(item, dict):
                if item.get("type") == "text":
                    texts.append(item.get("text", ""))
            # ContentBlock object with .text attribute
            elif hasattr(item, "text"):
                texts.append(item.text)
            # ContentBlock object with .type and check for text type
            elif hasattr(item, "type") and item.type == "text" and hasattr(item, "text"):
                texts.append(item.text)
        return "".join(texts)

    # Single ContentBlock object
    if hasattr(content, "text"):
        return content.text

    # Fallback: try to convert to string but avoid [object Object]
    try:
        text = str(content)
        if "[object" not in text.lower():
            return text
    except:
        pass

    return ""


async def stream_agent_response(
    question: str,
    namespace: str = "",
    history: list[dict] = None
):
    """
    Async generator that yields events AND token chunks as the agent works.

    Yields events like:
    - {"type": "thinking", "message": "Analyzing..."}
    - {"type": "tool_call", "tool": "rag_search", "args": {...}}
    - {"type": "tool_result", "preview": "Found 10 chunks..."}
    - {"type": "token", "content": "partial text"}  <-- ACTUAL STREAMING
    - {"type": "complete", "answer": "full answer", "source_details": [...]}

    Args:
        question: User's question
        namespace: Pinecone namespace
        history: Previous conversation messages

    Yields:
        dict: Event objects for real-time streaming
    """
    logger.info(f"Streaming agent for question: '{question[:50]}...'")

    # Create agent
    agent, tools = create_annual_report_agent(namespace=namespace)
    rag_tool = next((t for t in tools if t.name == "rag_search"), None)
    if rag_tool:
        rag_tool.reset_source_details()

    # Build messages
    messages = []
    if history:
        for msg in history[-10:]:
            if msg.get("role") == "user":
                messages.append(HumanMessage(content=msg["content"]))
            elif msg.get("role") == "assistant":
                messages.append(AIMessage(content=msg["content"]))
    messages.append(HumanMessage(content=question))

    try:
        yield {"type": "thinking", "message": "Analyzing your question..."}

        # Track state
        full_answer = ""
        is_final_response = False
        tool_call_count = 0

        # Use astream_events for token-level streaming
        async for event in agent.astream_events(
            {"messages": messages},
            version="v2"
        ):
            event_type = event.get("event")

            # Tool call started
            if event_type == "on_tool_start":
                tool_call_count += 1
                tool_name = event.get("name", "unknown")
                tool_input = event.get("data", {}).get("input", {})
                yield {
                    "type": "tool_call",
                    "tool": tool_name,
                    "args": tool_input
                }

            # Tool call finished
            elif event_type == "on_tool_end":
                tool_output = event.get("data", {}).get("output", "")
                yield {
                    "type": "tool_result",
                    "preview": str(tool_output)[:300] + "..." if len(str(tool_output)) > 300 else str(tool_output)
                }

            # LLM token streaming - this is the key part!
            elif event_type == "on_chat_model_stream":
                chunk = event.get("data", {}).get("chunk")
                if chunk and hasattr(chunk, "content") and chunk.content:
                    content = chunk.content
                    text = _extract_text_from_content(content)
                    if text:
                        full_answer += text
                        yield {"type": "token", "content": text}

            # LLM finished
            elif event_type == "on_chat_model_end":
                # Check if this was the final response
                output = event.get("data", {}).get("output")
                if output and hasattr(output, "content") and output.content:
                    # If we didn't stream tokens (fallback), send the full response
                    if not full_answer:
                        text = _extract_text_from_content(output.content)
                        if text:
                            full_answer = text
                            yield {"type": "token", "content": text}

        # Get source details from RAG tool
        source_details = []
        if rag_tool and hasattr(rag_tool, '_last_source_details'):
            source_details = rag_tool._last_source_details

        yield {
            "type": "complete",
            "answer": full_answer,
            "source_details": source_details
        }

    except Exception as e:
        logger.error(f"Stream error: {e}", exc_info=True)
        yield {"type": "error", "error": str(e)}


# =============================================================================
# TESTING
# =============================================================================

def test_agent():
    """
    Quick test to verify the agent works.

    Run from backend/: python -c "from agent.agent import test_agent; test_agent()"
    """
    print("Testing Annual Report Agent...")
    print("=" * 50)

    # Test with a simple question
    result = run_agent(
        question="What companies have annual reports uploaded?",
        namespace=""
    )

    print(f"\nQuestion: What companies have annual reports uploaded?")
    print(f"\nAnswer:\n{result['answer']}")
    print(f"\nSources: {result['sources']}")
    print(f"\nSteps taken: {len(result['intermediate_steps'])}")

    for i, step in enumerate(result['intermediate_steps'], 1):
        print(f"\n  Step {i}: {step.get('tool')}({step.get('input')})")

    print("\n" + "=" * 50)
    print("Agent test complete!")


if __name__ == "__main__":
    test_agent()

"""
RAG Chain - The question-answering brain

This file connects everything together:
1. Takes your question
2. Finds relevant chunks from the annual reports (retrieval)
3. Reranks chunks for better relevance (V2)
4. Sends those chunks + your question to Claude (generation)
5. Returns Claude's answer based on the actual documents

This is the "RAG" in Retrieval-Augmented Generation!

V2 Updates:
- Conversation history support for follow-up questions
- Cohere reranking for better retrieval quality
"""

import logging
from langchain_anthropic import ChatAnthropic
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import HumanMessage, AIMessage
from langchain_core.documents import Document

from config import ANTHROPIC_API_KEY, RERANK_ENABLED, RERANK_TOP_N, RETRIEVAL_TOP_K
from embeddings import search_similar

logger = logging.getLogger(__name__)


def detect_comparative_query(question: str, available_sources: list[str]) -> list[str]:
    """
    Detect if question compares multiple companies and return their source files.

    V2.2: Enables balanced retrieval for comparative questions like
    "Compare NVIDIA and Databricks revenue" by searching each company separately.

    Args:
        question: User's question
        available_sources: List of uploaded PDF filenames

    Returns:
        List of source filenames mentioned in the question, or empty list
    """
    question_lower = question.lower()

    # Check for comparative keywords
    comparative_keywords = ["compare", "vs", "versus", "difference", "between", "both", "and"]
    is_comparative = any(kw in question_lower for kw in comparative_keywords)

    if not is_comparative:
        return []

    # Find which sources are mentioned
    mentioned_sources = []
    for source in available_sources:
        # Extract company name from filename (e.g., "nvidia.pdf" -> "nvidia")
        # Handle various filename formats: nvidia.pdf, NVIDIA-2024.pdf, nvidia_annual_report.pdf
        source_lower = source.lower()
        company_parts = source_lower.replace(".pdf", "").replace("-", " ").replace("_", " ").split()
        # Check if any part of the filename is mentioned in question
        for part in company_parts:
            # Skip common words that aren't company names
            if part in ["annual", "report", "fy", "q1", "q2", "q3", "q4", "2024", "2025", "2026"]:
                continue
            if len(part) >= 3 and part in question_lower:
                mentioned_sources.append(source)
                break

    # Remove duplicates while preserving order
    seen = set()
    unique_sources = []
    for s in mentioned_sources:
        if s not in seen:
            seen.add(s)
            unique_sources.append(s)

    # Only return if 2+ companies mentioned
    return unique_sources if len(unique_sources) >= 2 else []


def get_llm():
    """
    Creates the Claude AI model for answering questions.

    Uses Claude 3.5 Sonnet - fast, smart, and cost-effective.
    """
    return ChatAnthropic(
        model="claude-sonnet-4-20250514",
        anthropic_api_key=ANTHROPIC_API_KEY,
        temperature=0  # 0 = focused/factual, 1 = creative
    )


def format_context(documents: list[Document]) -> str:
    """
    Formats retrieved chunks into readable context for Claude with citation IDs.

    Args:
        documents: List of relevant document chunks

    Returns:
        Formatted string with all chunks labeled for citation
    """
    context_parts = []

    for i, doc in enumerate(documents, 1):
        source = doc.metadata.get("source", "Unknown")
        page = doc.metadata.get("page", "?")
        chunk_idx = doc.metadata.get("chunk_index", i)

        # Create a citation reference like [1], [2], etc.
        citation_id = f"[{i}]"
        header = f"{citation_id} Source: {source}, Page {page}"

        context_parts.append(f"{header}\n{doc.page_content}")

    return "\n\n---\n\n".join(context_parts)


def get_source_details(documents: list[Document]) -> list[dict]:
    """
    Extracts detailed source information for the API response.
    Each citation gets a UNIQUE source detail based on its position in the list.

    Args:
        documents: List of relevant document chunks

    Returns:
        List of source details with citation ID, filename, page, and text preview
    """
    sources = []
    for i, doc in enumerate(documents, 1):
        # Get first 350 chars for preview, but try to end at a sentence
        content = doc.page_content
        preview_length = min(350, len(content))
        preview = content[:preview_length]

        # Try to end at a sentence boundary
        last_period = preview.rfind(". ")
        if last_period > 150:  # Only cut if we have enough content
            preview = preview[:last_period + 1]
        elif len(content) > preview_length:
            preview += "..."

        sources.append({
            "citation_id": i,
            "filename": doc.metadata.get("source", "Unknown"),
            "page": doc.metadata.get("page", None),
            "chunk_index": doc.metadata.get("chunk_index", None),
            "text_preview": preview
        })
    return sources


# The prompt template tells Claude how to behave
RAG_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are a helpful financial analyst assistant that answers questions about company annual reports.

Your job is to:
1. Answer questions based ONLY on the provided context from annual reports
2. ALWAYS cite your sources using the citation numbers provided (e.g., [1], [2], [3])
3. If the context doesn't contain enough information, say so honestly
4. Be specific with numbers, dates, and facts when available

CITATION RULES (VERY IMPORTANT):
- Every fact, number, or claim MUST have a citation like [1] or [2]
- Place citations immediately after the relevant information
- You can cite multiple sources for one fact: [1][3]
- Use the citation numbers that appear at the start of each context section

Example format:
"The company's revenue was $3.6 billion [1], representing a 25% increase from the previous year [2]."

Important rules:
- Only use information from the provided context
- If you're not sure, say "Based on the provided documents, I cannot find this information"
- Always cite which source number you're referencing"""),

    ("human", """Here is the relevant context from annual reports (each section has a citation number):

{context}

---

Question: {question}

Please answer based on the context above. Remember to cite sources using [1], [2], etc.""")
])


def ask_question(question: str, namespace: str = "") -> dict:
    """
    The main RAG function - takes a question, returns an answer.

    V2 Steps:
    1. Search Pinecone for relevant document chunks (more if reranking enabled)
    2. Rerank chunks with Cohere (if enabled)
    3. Format those chunks as context with citation IDs
    4. Send to Claude with your question
    5. Return the answer with detailed source information

    V2.2: Detects comparative queries and searches each company separately
    for balanced results (e.g., "Compare NVIDIA and Databricks")

    V3: Added namespace parameter for user data isolation.

    Args:
        question: Your question about the annual reports
        namespace: Pinecone namespace for user isolation (defaults to "")

    Returns:
        Dictionary with 'answer', 'sources' (filenames), and 'source_details' (full info)
    """
    import os
    from pdf_processor import get_all_pdfs

    # Get list of available PDFs for comparative query detection
    reports_folder = os.path.join(os.path.dirname(__file__), "..", "data", "reports")
    available_sources = [os.path.basename(f) for f in get_all_pdfs(reports_folder)]

    # Step 1: Check if this is a comparative query
    initial_k = RETRIEVAL_TOP_K if RERANK_ENABLED else 10
    comparative_sources = detect_comparative_query(question, available_sources)

    if comparative_sources:
        # Comparative query: search each company separately for balanced results
        logger.info(f"Comparative query detected - searching {len(comparative_sources)} sources separately")
        all_docs = []
        docs_per_source = max(3, initial_k // len(comparative_sources))

        for source in comparative_sources:
            source_docs = search_similar(question, top_k=docs_per_source, filter_source=source, namespace=namespace)
            logger.info(f"Found {len(source_docs)} docs for {source}")
            all_docs.extend(source_docs)

        relevant_docs = all_docs
    else:
        # Normal single search
        relevant_docs = search_similar(question, top_k=initial_k, namespace=namespace)

    if not relevant_docs:
        return {
            "answer": "I don't have any annual reports loaded yet. Please upload some PDFs first.",
            "sources": [],
            "source_details": []
        }

    # Step 2: Rerank if enabled
    if RERANK_ENABLED:
        try:
            from reranker import rerank_documents
            relevant_docs = rerank_documents(question, relevant_docs, top_n=RERANK_TOP_N)
            logger.info(f"Reranked to {len(relevant_docs)} documents")
        except Exception as e:
            logger.warning(f"Reranking failed, using original order: {e}")
            relevant_docs = relevant_docs[:10]  # Fallback to top 10

    # Step 3: Format context with citation IDs
    context = format_context(relevant_docs)

    # Step 4: Get answer from Claude
    llm = get_llm()
    prompt = RAG_PROMPT.format_messages(context=context, question=question)
    response = llm.invoke(prompt)

    # Step 5: Collect sources (simple list of unique filenames)
    sources = list(set(doc.metadata.get("source", "Unknown") for doc in relevant_docs))

    # Step 6: Get detailed source information
    source_details = get_source_details(relevant_docs)

    return {
        "answer": response.content,
        "sources": sources,
        "source_details": source_details
    }


# System prompt for conversations with history
RAG_SYSTEM_PROMPT = """You are a helpful financial analyst assistant that answers questions about company annual reports.

Your job is to:
1. Answer questions based ONLY on the provided context from annual reports
2. ALWAYS cite your sources using the citation numbers provided (e.g., [1], [2], [3])
3. If the context doesn't contain enough information, say so honestly
4. Be specific with numbers, dates, and facts when available
5. Consider the conversation history when answering follow-up questions

CITATION RULES (VERY IMPORTANT):
- Every fact, number, or claim MUST have a citation like [1] or [2]
- Place citations immediately after the relevant information
- You can cite multiple sources for one fact: [1][3]
- Use the citation numbers that appear at the start of each context section

Example format:
"The company's revenue was $3.6 billion [1], representing a 25% increase from the previous year [2]."

Important rules:
- Only use information from the provided context
- If you're not sure, say "Based on the provided documents, I cannot find this information"
- Always cite which source number you're referencing
- For follow-up questions, use conversation context to understand what the user is referring to"""


def format_history(history: list[dict]) -> list:
    """
    Convert conversation history to LangChain message format.

    Args:
        history: List of dicts with 'role' and 'content' keys

    Returns:
        List of LangChain message objects
    """
    messages = []
    for msg in history:
        if msg["role"] == "user":
            messages.append(HumanMessage(content=msg["content"]))
        elif msg["role"] == "assistant":
            messages.append(AIMessage(content=msg["content"]))
    return messages


def ask_with_history(question: str, history: list[dict] | None = None, namespace: str = "") -> dict:
    """
    RAG function with conversation history support for follow-up questions.

    V2: Includes reranking for better retrieval quality.
    V2.2: Detects comparative queries and searches each company separately.
    V3: Added namespace parameter for user data isolation.

    Args:
        question: The current question
        history: Previous messages in the conversation (optional)
                 Each message should have 'role' ('user'/'assistant') and 'content'
        namespace: Pinecone namespace for user isolation (defaults to "")

    Returns:
        Dictionary with 'answer', 'sources', and 'source_details'
    """
    import os
    from pdf_processor import get_all_pdfs

    # Limit history to last 10 messages to avoid context overflow
    if history:
        history = history[-10:]
    else:
        history = []

    # Step 1: Retrieve relevant chunks
    # For follow-up questions, combine with context from history for better retrieval
    search_query = question
    if history:
        # Include last user message for context if it helps with retrieval
        last_messages = [m["content"] for m in history[-2:] if m["role"] == "user"]
        if last_messages and len(question.split()) < 5:
            # Short question might be a follow-up, add context
            search_query = f"{' '.join(last_messages)} {question}"

    # Get list of available PDFs for comparative query detection
    reports_folder = os.path.join(os.path.dirname(__file__), "..", "data", "reports")
    available_sources = [os.path.basename(f) for f in get_all_pdfs(reports_folder)]

    # Check if this is a comparative query
    initial_k = RETRIEVAL_TOP_K if RERANK_ENABLED else 10
    comparative_sources = detect_comparative_query(question, available_sources)

    if comparative_sources:
        # Comparative query: search each company separately for balanced results
        logger.info(f"Comparative query detected - searching {len(comparative_sources)} sources separately")
        all_docs = []
        docs_per_source = max(3, initial_k // len(comparative_sources))

        for source in comparative_sources:
            source_docs = search_similar(search_query, top_k=docs_per_source, filter_source=source, namespace=namespace)
            logger.info(f"Found {len(source_docs)} docs for {source}")
            all_docs.extend(source_docs)

        relevant_docs = all_docs
    else:
        # Normal single search
        relevant_docs = search_similar(search_query, top_k=initial_k, namespace=namespace)

    if not relevant_docs:
        return {
            "answer": "I don't have any annual reports loaded yet. Please upload some PDFs first.",
            "sources": [],
            "source_details": []
        }

    # Step 2: Rerank if enabled
    if RERANK_ENABLED:
        try:
            from reranker import rerank_documents
            relevant_docs = rerank_documents(question, relevant_docs, top_n=RERANK_TOP_N)
            logger.info(f"Reranked to {len(relevant_docs)} documents")
        except Exception as e:
            logger.warning(f"Reranking failed, using original order: {e}")
            relevant_docs = relevant_docs[:10]

    # Step 3: Format context with citation IDs
    context = format_context(relevant_docs)

    # Step 3: Build messages with history
    llm = get_llm()

    messages = [
        {"role": "system", "content": RAG_SYSTEM_PROMPT}
    ]

    # Add conversation history (limit to avoid token overflow)
    for msg in history:
        messages.append({"role": msg["role"], "content": msg["content"]})

    # Add current question with context
    current_message = f"""Here is the relevant context from annual reports (each section has a citation number):

{context}

---

Question: {question}

Please answer based on the context above. Remember to cite sources using [1], [2], etc."""

    messages.append({"role": "user", "content": current_message})

    # Convert to LangChain format
    from langchain_core.messages import SystemMessage
    lc_messages = []
    for msg in messages:
        if msg["role"] == "system":
            lc_messages.append(SystemMessage(content=msg["content"]))
        elif msg["role"] == "user":
            lc_messages.append(HumanMessage(content=msg["content"]))
        elif msg["role"] == "assistant":
            lc_messages.append(AIMessage(content=msg["content"]))

    response = llm.invoke(lc_messages)

    # Step 4: Collect sources
    sources = list(set(doc.metadata.get("source", "Unknown") for doc in relevant_docs))

    # Step 5: Get detailed source information
    source_details = get_source_details(relevant_docs)

    return {
        "answer": response.content,
        "sources": sources,
        "source_details": source_details
    }

"""
RAG Chain - The question-answering brain

This file connects everything together:
1. Takes your question
2. Finds relevant chunks from the annual reports (retrieval)
3. Sends those chunks + your question to Claude (generation)
4. Returns Claude's answer based on the actual documents

This is the "RAG" in Retrieval-Augmented Generation!
"""

from langchain_anthropic import ChatAnthropic
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.documents import Document

from config import ANTHROPIC_API_KEY
from embeddings import search_similar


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
    Formats retrieved chunks into readable context for Claude.

    Args:
        documents: List of relevant document chunks

    Returns:
        Formatted string with all chunks and their sources
    """
    context_parts = []

    for i, doc in enumerate(documents, 1):
        source = doc.metadata.get("source", "Unknown")
        context_parts.append(f"[Source: {source}]\n{doc.page_content}")

    return "\n\n---\n\n".join(context_parts)


# The prompt template tells Claude how to behave
RAG_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are a helpful financial analyst assistant that answers questions about company annual reports.

Your job is to:
1. Answer questions based ONLY on the provided context from annual reports
2. Cite which report/source your information comes from
3. If the context doesn't contain enough information, say so honestly
4. Be specific with numbers, dates, and facts when available

Important rules:
- Only use information from the provided context
- If you're not sure, say "Based on the provided documents, I cannot find this information"
- Always mention which company/report you're referencing"""),

    ("human", """Here is the relevant context from annual reports:

{context}

---

Question: {question}

Please answer based on the context above.""")
])


def ask_question(question: str) -> dict:
    """
    The main RAG function - takes a question, returns an answer.

    Steps:
    1. Search Pinecone for relevant document chunks
    2. Format those chunks as context
    3. Send to Claude with your question
    4. Return the answer

    Args:
        question: Your question about the annual reports

    Returns:
        Dictionary with 'answer' and 'sources' used
    """
    # Step 1: Retrieve relevant chunks
    relevant_docs = search_similar(question, top_k=4)

    if not relevant_docs:
        return {
            "answer": "I don't have any annual reports loaded yet. Please upload some PDFs first.",
            "sources": []
        }

    # Step 2: Format context
    context = format_context(relevant_docs)

    # Step 3: Get answer from Claude
    llm = get_llm()
    prompt = RAG_PROMPT.format_messages(context=context, question=question)
    response = llm.invoke(prompt)

    # Step 4: Collect sources
    sources = list(set(doc.metadata.get("source", "Unknown") for doc in relevant_docs))

    return {
        "answer": response.content,
        "sources": sources
    }

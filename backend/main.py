"""
Main API Server - The entry point for your RAG application

V3 Endpoints (NEW - Agent-based):
- POST /agent/chat - Ask a question using the AI agent with tools

V2 Endpoints (Still work):
1. POST /upload - Upload a PDF annual report
2. POST /ask - Ask a question (legacy fixed RAG pipeline)
3. GET /health - Check if the server is running
4. GET /reports - List uploaded reports
5. POST /conversations - Create a new conversation
6. GET /conversations - List all conversations
7. GET /conversations/{id} - Get conversation with messages
8. DELETE /conversations/{id} - Delete a conversation
9. PUT /conversations/{id} - Update conversation title
10. POST /conversations/{id}/messages - Send message with history

Run this with: uvicorn main:app --reload
"""

import os
import shutil
import traceback
import uuid
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, UploadFile, File, HTTPException, Depends, BackgroundTasks, Header
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import json
from sqlalchemy.orm import Session

from config import validate_config, ANALYZE_IMAGES
from auth import get_current_user, get_user_namespace
from pdf_processor import process_pdf_text_only, get_all_pdfs
from embeddings import add_documents_to_store
from rag_chain import ask_question, ask_with_history
from database import init_db, get_db, ConversationDB, MessageDB
from models import (
    QuestionRequest, QuestionResponse, UploadResponse, SourceDetail,
    ConversationCreate, ConversationUpdate, ConversationSummary,
    ConversationDetail, MessageCreate, MessageResponse,
    AgentRequest, AgentResponse, AgentToolStep
)
from background_tasks import (
    create_task, get_task_status_dict, analyze_images_background
)

# Validate API keys on startup
validate_config()

# Initialize database
init_db()

# Create the FastAPI app
app = FastAPI(
    title="Annual Report Copilot",
    description="A RAG system for analyzing company annual reports with conversation memory and AI agents",
    version="3.0.0"
)

# Allow requests from web browsers (CORS)
# In production, set FRONTEND_URL environment variable
FRONTEND_URL = os.getenv("FRONTEND_URL", "*")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_URL] if FRONTEND_URL != "*" else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Path to store uploaded PDFs
REPORTS_FOLDER = os.path.join(os.path.dirname(__file__), "..", "data", "reports")


@app.get("/health")
def health_check():
    """
    Simple health check to verify the server is running.

    Visit http://localhost:8000/health to test.
    """
    return {"status": "healthy", "message": "Annual Report Copilot is running!"}


@app.post("/upload", response_model=UploadResponse)
async def upload_pdf(
    file: UploadFile = File(...),
    background_tasks: BackgroundTasks = None,
    user: Optional[dict] = Depends(get_current_user)
):
    """
    Upload a PDF annual report.

    What happens:
    1. PDF is saved to data/reports/
    2. Text is extracted from the PDF (fast)
    3. Text is split into chunks
    4. Chunks are embedded and stored in Pinecone (in user's namespace)
    5. Image analysis is queued for background processing (if enabled)

    After this, you can ask questions about the report!
    Image data will be added once background processing completes.

    Authentication is optional but recommended - authenticated users get
    data isolation via their user_id as namespace.
    """
    try:
        # Get namespace from authenticated user (or empty for anonymous)
        namespace = get_user_namespace(user)

        # Check if it's a PDF
        if not file.filename.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="Only PDF files are allowed")

        # Create reports folder if it doesn't exist
        os.makedirs(REPORTS_FOLDER, exist_ok=True)

        # Save the uploaded file
        file_path = os.path.join(REPORTS_FOLDER, file.filename)

        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        # Process the PDF: extract text ONLY (fast, no image analysis)
        documents = process_pdf_text_only(file_path)

        # Store in Pinecone (using user_id as namespace for data isolation)
        chunks_added = add_documents_to_store(documents, namespace=namespace)

        # Queue image analysis for background processing
        image_analysis_status = "disabled"
        if ANALYZE_IMAGES and background_tasks:
            create_task(file.filename, file_path)
            background_tasks.add_task(analyze_images_background, file_path, file.filename, namespace)
            image_analysis_status = "processing"

        return UploadResponse(
            filename=file.filename,
            chunks_created=chunks_added,
            message=f"Successfully processed {file.filename}. Created {chunks_added} searchable chunks.",
            image_analysis_status=image_analysis_status
        )
    except HTTPException:
        raise
    except Exception as e:
        error_detail = f"{type(e).__name__}: {str(e)}\n{traceback.format_exc()}"
        raise HTTPException(status_code=500, detail=error_detail)


@app.get("/upload/{filename}/status")
async def get_upload_status(filename: str):
    """
    Check the status of image analysis for an uploaded file.

    Returns:
    - status: "not_found", "pending", "processing", "completed", or "failed"
    - images_processed: Number of images analyzed so far
    - images_total: Total number of images to analyze
    """
    return get_task_status_dict(filename)


@app.post("/ask", response_model=QuestionResponse)
async def ask(
    request: QuestionRequest,
    db: Session = Depends(get_db),
    user: Optional[dict] = Depends(get_current_user)
):
    """
    Ask a question about your uploaded annual reports.

    Optionally include a conversation_id to maintain context across messages.
    Authentication is optional - authenticated users get data isolation.

    Example questions:
    - "What was Apple's total revenue in 2023?"
    - "How did Microsoft's cloud business perform?"
    - "Compare the profit margins across the reports"
    """
    try:
        # Get namespace from authenticated user (or empty for anonymous)
        namespace = get_user_namespace(user)

        if not request.question.strip():
            raise HTTPException(status_code=400, detail="Question cannot be empty")

        # If conversation_id provided, use history-aware version
        if request.conversation_id:
            conversation = db.query(ConversationDB).filter(
                ConversationDB.id == request.conversation_id
            ).first()

            if conversation:
                history = [
                    {"role": msg.role, "content": msg.content}
                    for msg in conversation.messages
                ]
                result = ask_with_history(request.question, history, namespace=namespace)
            else:
                result = ask_question(request.question, namespace=namespace)
        else:
            result = ask_question(request.question, namespace=namespace)

        return QuestionResponse(
            answer=result["answer"],
            sources=result["sources"],
            source_details=[SourceDetail(**sd) for sd in result["source_details"]]
        )
    except HTTPException:
        raise
    except Exception as e:
        error_detail = f"{type(e).__name__}: {str(e)}\n{traceback.format_exc()}"
        raise HTTPException(status_code=500, detail=error_detail)


@app.get("/reports")
def list_reports():
    """
    List all uploaded PDF reports.
    """
    pdf_files = get_all_pdfs(REPORTS_FOLDER)
    filenames = [os.path.basename(f) for f in pdf_files]

    return {
        "count": len(filenames),
        "reports": filenames
    }


# ============== Conversation Endpoints ==============

@app.post("/conversations", response_model=ConversationSummary)
def create_conversation(
    request: ConversationCreate = None,
    db: Session = Depends(get_db)
):
    """
    Create a new conversation.

    Optionally provide a title, or it will default to "New Chat".
    """
    conversation_id = str(uuid.uuid4())
    title = request.title if request and request.title else "New Chat"

    conversation = ConversationDB(
        id=conversation_id,
        title=title,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )

    db.add(conversation)
    db.commit()
    db.refresh(conversation)

    return ConversationSummary(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        message_count=0
    )


@app.get("/conversations", response_model=list[ConversationSummary])
def list_conversations(
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db)
):
    """
    List all conversations, ordered by most recent.
    """
    conversations = (
        db.query(ConversationDB)
        .order_by(ConversationDB.updated_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    return [
        ConversationSummary(
            id=conv.id,
            title=conv.title,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
            message_count=len(conv.messages)
        )
        for conv in conversations
    ]


@app.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: str, db: Session = Depends(get_db)):
    """
    Get a conversation with all its messages.
    """
    conversation = db.query(ConversationDB).filter(ConversationDB.id == conversation_id).first()

    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    messages = [
        MessageResponse(
            id=msg.id,
            conversation_id=msg.conversation_id,
            role=msg.role,
            content=msg.content,
            sources=msg.sources,
            source_details=[SourceDetail(**sd) for sd in msg.source_details] if msg.source_details else None,
            created_at=msg.created_at
        )
        for msg in conversation.messages
    ]

    return ConversationDetail(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=messages
    )


@app.put("/conversations/{conversation_id}", response_model=ConversationSummary)
def update_conversation(
    conversation_id: str,
    request: ConversationUpdate,
    db: Session = Depends(get_db)
):
    """
    Update a conversation's title.
    """
    conversation = db.query(ConversationDB).filter(ConversationDB.id == conversation_id).first()

    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    conversation.title = request.title
    conversation.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(conversation)

    return ConversationSummary(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        message_count=len(conversation.messages)
    )


@app.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: str, db: Session = Depends(get_db)):
    """
    Delete a conversation and all its messages.
    """
    conversation = db.query(ConversationDB).filter(ConversationDB.id == conversation_id).first()

    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    db.delete(conversation)
    db.commit()

    return {"message": "Conversation deleted successfully"}


@app.post("/conversations/{conversation_id}/messages", response_model=MessageResponse)
async def send_message(
    conversation_id: str,
    request: MessageCreate,
    db: Session = Depends(get_db),
    user: Optional[dict] = Depends(get_current_user)
):
    """
    Send a message in a conversation and get an AI response.

    This endpoint:
    1. Saves the user's message
    2. Retrieves conversation history
    3. Generates an AI response with context (searches only user's documents)
    4. Saves and returns the AI response

    Authentication is optional but recommended - authenticated users get
    data isolation via their user_id as namespace.
    """
    try:
        import time
        request_start = time.time()
        print(f"[TIMING] === MESSAGE REQUEST: {request.content[:50]}... ===")

        # Get namespace from authenticated user (or empty for anonymous)
        namespace = get_user_namespace(user)

        # Get conversation
        conversation = db.query(ConversationDB).filter(ConversationDB.id == conversation_id).first()

        if not conversation:
            raise HTTPException(status_code=404, detail="Conversation not found")

        # Save user message
        user_message_id = str(uuid.uuid4())
        user_message = MessageDB(
            id=user_message_id,
            conversation_id=conversation_id,
            role="user",
            content=request.content,
            created_at=datetime.utcnow()
        )
        db.add(user_message)

        # Get conversation history for context
        history = [
            {"role": msg.role, "content": msg.content}
            for msg in conversation.messages
        ]

        # Generate AI response with V3 agent (has RAG + web search tools)
        from agent.agent import run_agent
        agent_start = time.time()
        result = run_agent(
            question=request.content,
            namespace=namespace,
            history=history
        )
        print(f"[TIMING] run_agent() total: {time.time() - agent_start:.2f}s")

        # Save AI response
        ai_message_id = str(uuid.uuid4())
        ai_message = MessageDB(
            id=ai_message_id,
            conversation_id=conversation_id,
            role="assistant",
            content=result["answer"],
            sources=result["sources"],
            source_details=result.get("source_details"),  # Structured citation data for tooltips
            created_at=datetime.utcnow()
        )
        db.add(ai_message)

        # Update conversation title if it's the first message
        if conversation.title == "New Chat" and len(history) == 0:
            # Use first ~50 chars of the question as title
            new_title = request.content[:50]
            if len(request.content) > 50:
                new_title += "..."
            conversation.title = new_title

        conversation.updated_at = datetime.utcnow()

        db.commit()
        db.refresh(ai_message)

        print(f"[TIMING] === MESSAGE COMPLETE: {time.time() - request_start:.2f}s ===")
        return MessageResponse(
            id=ai_message.id,
            conversation_id=ai_message.conversation_id,
            role=ai_message.role,
            content=ai_message.content,
            sources=ai_message.sources,
            source_details=[SourceDetail(**sd) for sd in ai_message.source_details] if ai_message.source_details else None,
            created_at=ai_message.created_at
        )

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        error_detail = f"{type(e).__name__}: {str(e)}\n{traceback.format_exc()}"
        raise HTTPException(status_code=500, detail=error_detail)


# ============== Agent Endpoints (V3) ==============
#
# These endpoints use the new LangChain agent architecture.
# The agent can reason about what information it needs and
# decide which tools to use to answer questions.

@app.post("/agent/chat", response_model=AgentResponse)
async def agent_chat(
    request: AgentRequest,
    db: Session = Depends(get_db),
    user: Optional[dict] = Depends(get_current_user)
):
    """
    Ask a question using the AI agent (V3).

    === HOW THE AGENT WORKS ===

    Unlike the fixed RAG pipeline (/ask endpoint), the agent:
    1. REASONS about what information it needs
    2. DECIDES which tools to use (currently: rag_search)
    3. May SEARCH multiple times with different queries
    4. SYNTHESIZES an answer with proper citations

    === WHEN TO USE THIS ===

    Use /agent/chat when you want:
    - More intelligent question handling
    - The AI to reformulate searches if needed
    - Multi-step reasoning for complex questions

    Use /ask when you want:
    - Simple, direct RAG pipeline (faster)
    - Predictable single-search behavior

    === AUTHENTICATION ===

    Authentication is optional but recommended. Authenticated users
    get data isolation via their user_id as Pinecone namespace.

    === EXAMPLE ===

    Request:
    ```json
    {
        "question": "Compare NVIDIA and AMD's data center revenue growth",
        "conversation_id": "optional-uuid-for-context"
    }
    ```

    The agent might:
    1. Search for "NVIDIA data center revenue growth"
    2. Search for "AMD data center revenue growth"
    3. Synthesize a comparison with citations
    """
    try:
        import time
        request_start = time.time()
        print(f"[TIMING] === REQUEST RECEIVED: {request.question[:50]}... ===")

        # Import here to avoid circular imports and allow V2 to work without agent
        from agent.agent import run_agent, format_steps_for_response

        if not request.question.strip():
            raise HTTPException(status_code=400, detail="Question cannot be empty")

        # Get namespace from authenticated user (or empty for anonymous)
        namespace = get_user_namespace(user)

        # Get conversation history if conversation_id provided
        history = []
        if request.conversation_id:
            conversation = db.query(ConversationDB).filter(
                ConversationDB.id == request.conversation_id
            ).first()
            if conversation:
                history = [
                    {"role": msg.role, "content": msg.content}
                    for msg in conversation.messages
                ]

        # Run the agent
        agent_start = time.time()
        result = run_agent(
            question=request.question,
            namespace=namespace,
            history=history
        )
        print(f"[TIMING] run_agent() total: {time.time() - agent_start:.2f}s")

        # Format intermediate steps for response
        steps = format_steps_for_response(result.get("intermediate_steps", []))

        print(f"[TIMING] === REQUEST COMPLETE: {time.time() - request_start:.2f}s ===")
        return AgentResponse(
            answer=result["answer"],
            sources=result["sources"],
            steps=[AgentToolStep(**step) for step in steps] if steps else None
        )

    except HTTPException:
        raise
    except Exception as e:
        error_detail = f"{type(e).__name__}: {str(e)}\n{traceback.format_exc()}"
        raise HTTPException(status_code=500, detail=error_detail)


# ============== Streaming Agent Endpoint ==============

@app.post("/agent/chat-stream")
async def agent_chat_stream(
    request: AgentRequest,
    db: Session = Depends(get_db),
    user: Optional[dict] = Depends(get_current_user)
):
    """
    Stream agent responses using Server-Sent Events (SSE).

    Returns a stream of JSON events:
    - {"type": "thinking", "message": "Analyzing..."}
    - {"type": "tool_call", "tool": "rag_search", "args": {...}}
    - {"type": "tool_result", "preview": "Found 10 chunks..."}
    - {"type": "token", "content": "..."} - STREAMING TEXT CHUNKS
    - {"type": "complete", "answer": "...", "source_details": [...]}
    - {"type": "error", "error": "..."}
    """
    from fastapi.responses import StreamingResponse
    import json
    from agent.agent import stream_agent_response

    namespace = get_user_namespace(user)

    # Get conversation history if exists
    history = []
    if request.conversation_id:
        conv = db.query(ConversationDB).filter(
            ConversationDB.id == request.conversation_id
        ).first()
        if conv:
            history = [{"role": m.role, "content": m.content} for m in conv.messages]

    async def event_generator():
        try:
            # Use async for since stream_agent_response is now an async generator
            async for event in stream_agent_response(request.question, namespace, history):
                yield f"data: {json.dumps(event)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        }
    )


# ============== Debug Endpoint ==============

@app.get("/debug/features")
async def debug_features(
    test_query: str = "revenue growth",
    db: Session = Depends(get_db)
):
    """
    Test all V2 features and return diagnostic information.

    Returns JSON with:
    - pdf_processing: Stats from uploaded PDFs
    - hybrid_search: Vector-only results (hybrid not fully implemented in debug)
    - reranking: Before/after reranking comparison
    - memory: Current conversations and message counts
    - vision: Image analysis status and descriptions
    - config: Current configuration settings
    """
    try:
        from config import (
            PARSER_MODE, SEARCH_MODE, HYBRID_ALPHA,
            RERANK_ENABLED, RERANK_TOP_N, RETRIEVAL_TOP_K
        )
        from embeddings import get_vector_store_stats, search_vector_only, search_similar
        from reranker import rerank_with_comparison
        from background_tasks import get_tasks_summary
    except Exception as e:
        return {"import_error": f"{type(e).__name__}: {str(e)}\n{traceback.format_exc()}"}

    result = {}

    # 1. PDF Processing Stats
    try:
        uploaded_files = [os.path.basename(f) for f in get_all_pdfs(REPORTS_FOLDER)]
        vector_stats = get_vector_store_stats()
        result["pdf_processing"] = {
            "uploaded_files": uploaded_files,
            "file_count": len(uploaded_files),
            "vector_store_stats": vector_stats,
            "parser_mode": PARSER_MODE
        }
    except Exception as e:
        result["pdf_processing"] = {"error": str(e)}

    # 2. Search Test (Vector and Hybrid comparison)
    try:
        vector_results = search_vector_only(test_query, top_k=5)
        result["search_test"] = {
            "enabled": True,
            "search_mode": SEARCH_MODE,
            "hybrid_alpha": HYBRID_ALPHA,
            "test_query": test_query,
            "vector_results": vector_results
        }
    except Exception as e:
        result["search_test"] = {"error": str(e)}

    # 3. Reranking Test
    try:
        # Get documents for reranking test
        docs = search_similar(test_query, top_k=10)
        rerank_comparison = rerank_with_comparison(test_query, docs, top_n=5)
        result["reranking"] = {
            "test_query": test_query,
            **rerank_comparison
        }
    except Exception as e:
        result["reranking"] = {"error": str(e)}

    # 4. Memory Test (Conversations)
    try:
        conversations = db.query(ConversationDB).order_by(
            ConversationDB.updated_at.desc()
        ).limit(10).all()

        result["memory"] = {
            "total_conversations": db.query(ConversationDB).count(),
            "conversations": [
                {
                    "id": conv.id,
                    "title": conv.title[:50] + "..." if len(conv.title) > 50 else conv.title,
                    "message_count": len(conv.messages),
                    "updated_at": conv.updated_at.isoformat()
                }
                for conv in conversations
            ]
        }
    except Exception as e:
        result["memory"] = {"error": str(e)}

    # 5. Vision/Image Analysis Test
    try:
        tasks_summary = get_tasks_summary()
        result["vision"] = {
            "enabled": ANALYZE_IMAGES,
            **tasks_summary
        }
    except Exception as e:
        result["vision"] = {"error": str(e)}

    # 6. Current Configuration
    try:
        result["config"] = {
            "parser_mode": PARSER_MODE,
            "search_mode": SEARCH_MODE,
            "hybrid_alpha": HYBRID_ALPHA,
            "rerank_enabled": RERANK_ENABLED,
            "rerank_top_n": RERANK_TOP_N,
            "retrieval_top_k": RETRIEVAL_TOP_K,
            "analyze_images": ANALYZE_IMAGES
        }
    except Exception as e:
        result["config"] = {"error": str(e)}

    # Use JSONResponse with default serializer to avoid recursion issues
    def safe_serialize(obj):
        """Convert non-serializable objects to strings."""
        try:
            return str(obj)
        except Exception:
            return "<non-serializable>"

    try:
        return JSONResponse(content=json.loads(json.dumps(result, default=safe_serialize)))
    except Exception as e:
        return JSONResponse(content={"error": f"Serialization failed: {str(e)}"})


# This runs when you execute: python main.py
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

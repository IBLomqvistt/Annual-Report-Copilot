"""
Models - Pydantic schemas for API requests and responses

These define the shape of data flowing through the API.
"""

from datetime import datetime
from pydantic import BaseModel, Field


# ============== Source/Citation Models ==============

class SourceDetail(BaseModel):
    """Detailed information about a source citation."""
    citation_id: int
    filename: str
    page: int | None
    chunk_index: int | None
    text_preview: str


# ============== Message Models ==============

class MessageBase(BaseModel):
    """Base message fields."""
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str


class MessageCreate(BaseModel):
    """Request body for creating a new message (asking a question)."""
    content: str = Field(..., min_length=1)


class MessageResponse(BaseModel):
    """Full message with all fields for API response."""
    id: str
    conversation_id: str
    role: str
    content: str
    sources: list[str] | None = None
    source_details: list[SourceDetail] | None = None
    created_at: datetime

    class Config:
        from_attributes = True


# ============== Conversation Models ==============

class ConversationCreate(BaseModel):
    """Request body for creating a new conversation."""
    title: str | None = Field(default=None, max_length=255)


class ConversationUpdate(BaseModel):
    """Request body for updating a conversation."""
    title: str = Field(..., min_length=1, max_length=255)


class ConversationSummary(BaseModel):
    """Brief conversation info for list view."""
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: int

    class Config:
        from_attributes = True


class ConversationDetail(BaseModel):
    """Full conversation with messages."""
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    messages: list[MessageResponse]

    class Config:
        from_attributes = True


# ============== Legacy Models (kept for backward compatibility) ==============

class QuestionRequest(BaseModel):
    """Schema for asking a question (legacy /ask endpoint)."""
    question: str
    conversation_id: str | None = None  # Optional: link to conversation


class QuestionResponse(BaseModel):
    """Schema for the answer response with detailed citations."""
    answer: str
    sources: list[str]
    source_details: list[SourceDetail]


class UploadResponse(BaseModel):
    """Schema for upload confirmation."""
    filename: str
    chunks_created: int
    message: str
    image_analysis_status: str | None = None  # "processing", "disabled", or None


# ============== Agent Models (V3) ==============

class AgentToolStep(BaseModel):
    """
    A single step in the agent's reasoning process.

    This shows what tool was called, what input was provided,
    and a preview of the output. Useful for debugging and
    understanding how the agent arrived at its answer.
    """
    tool: str  # Name of the tool called (e.g., "rag_search")
    input: dict  # The arguments passed to the tool
    output_preview: str  # First ~300 chars of tool output


class AgentRequest(BaseModel):
    """
    Request body for the agent chat endpoint.

    The agent can maintain conversation context if a conversation_id
    is provided, allowing for follow-up questions.
    """
    question: str = Field(..., min_length=1, description="Your question about the annual reports")
    conversation_id: str | None = Field(
        default=None,
        description="Optional: Include conversation_id for follow-up questions with context"
    )


class AgentResponse(BaseModel):
    """
    Response from the agent chat endpoint.

    Includes the answer, sources cited, and optionally the
    intermediate steps showing the agent's reasoning process.
    """
    answer: str = Field(..., description="The agent's response with citations")
    sources: list[str] = Field(
        default_factory=list,
        description="List of source PDF filenames that were cited"
    )
    source_details: list[SourceDetail] | None = Field(
        default=None,
        description="Detailed citation information for each source"
    )
    steps: list[AgentToolStep] | None = Field(
        default=None,
        description="The agent's reasoning steps (tools called and their outputs)"
    )

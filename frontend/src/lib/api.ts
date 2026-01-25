/**
 * API Client - Centralized API calls for the Annual Report Analyzer
 *
 * Handles all backend communication with proper typing.
 * Supports Clerk authentication when available.
 */

// API base URL - uses environment variable in production, localhost in development
export const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

// ============== Auth Token Management ==============

// Global token getter - set this from your React component using useAuth()
let authTokenGetter: (() => Promise<string | null>) | null = null;

/**
 * Set the auth token getter function (call this from your app's root component)
 * @param getter - A function that returns the Clerk auth token
 */
export function setAuthTokenGetter(getter: () => Promise<string | null>) {
  authTokenGetter = getter;
}

/**
 * Get the current auth token (if available)
 */
async function getAuthToken(): Promise<string | null> {
  if (!authTokenGetter) return null;
  try {
    return await authTokenGetter();
  } catch {
    return null;
  }
}

/**
 * Build headers for API requests
 * Includes Authorization header if auth token is available
 */
async function buildHeaders(includeContentType = true): Promise<HeadersInit> {
  const headers: HeadersInit = {};

  if (includeContentType) {
    headers["Content-Type"] = "application/json";
  }

  // Add auth token if available
  const token = await getAuthToken();
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  return headers;
}

// ============== Types ==============

export interface SourceDetail {
  citation_id: number;
  filename: string;
  page: number | null;
  chunk_index: number | null;
  text_preview: string;
}

export interface Message {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  sources?: string[] | null;
  source_details?: SourceDetail[] | null;
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  message_count: number;
}

export interface ConversationDetail {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages: Message[];
}

export interface UploadedFile {
  filename: string;
  chunks_created: number;
  message: string;
}

export interface AskResponse {
  answer: string;
  sources: string[];
  source_details: SourceDetail[];
}

// Stream event types from the backend
export type StreamEvent =
  | { type: "thinking"; message: string }
  | { type: "tool_call"; tool: string; args: Record<string, unknown> }
  | { type: "tool_result"; preview: string }
  | { type: "token"; content: string }
  | { type: "complete"; answer: string; source_details: SourceDetail[] }
  | { type: "error"; error: string };

// ============== API Functions ==============

/**
 * Upload a PDF file to the backend
 */
export async function uploadFile(file: File): Promise<UploadedFile> {
  const formData = new FormData();
  formData.append("file", file);

  // Don't include Content-Type for FormData (browser sets it with boundary)
  const headers = await buildHeaders(false);

  const response = await fetch(`${API_BASE}/upload`, {
    method: "POST",
    headers,
    body: formData,
  });

  if (!response.ok) {
    const error = await response.text();
    throw new Error(`Upload failed: ${error}`);
  }

  return response.json();
}

/**
 * Ask a question (legacy endpoint, works without conversation)
 */
export async function askQuestion(question: string, conversationId?: string): Promise<AskResponse> {
  const headers = await buildHeaders();

  const response = await fetch(`${API_BASE}/ask`, {
    method: "POST",
    headers,
    body: JSON.stringify({
      question,
      conversation_id: conversationId
    }),
  });

  if (!response.ok) {
    const error = await response.text();
    throw new Error(`Request failed: ${error}`);
  }

  return response.json();
}

/**
 * Create a new conversation
 */
export async function createConversation(title?: string): Promise<Conversation> {
  const headers = await buildHeaders();

  const response = await fetch(`${API_BASE}/conversations`, {
    method: "POST",
    headers,
    body: JSON.stringify({ title }),
  });

  if (!response.ok) {
    const error = await response.text();
    throw new Error(`Failed to create conversation: ${error}`);
  }

  return response.json();
}

/**
 * Get all conversations
 */
export async function getConversations(skip = 0, limit = 50): Promise<Conversation[]> {
  const headers = await buildHeaders(false);

  const response = await fetch(`${API_BASE}/conversations?skip=${skip}&limit=${limit}`, {
    headers,
  });

  if (!response.ok) {
    const error = await response.text();
    throw new Error(`Failed to fetch conversations: ${error}`);
  }

  return response.json();
}

/**
 * Get a single conversation with all messages
 */
export async function getConversation(id: string): Promise<ConversationDetail> {
  const headers = await buildHeaders(false);

  const response = await fetch(`${API_BASE}/conversations/${id}`, {
    headers,
  });

  if (!response.ok) {
    const error = await response.text();
    throw new Error(`Failed to fetch conversation: ${error}`);
  }

  return response.json();
}

/**
 * Update a conversation's title
 */
export async function updateConversation(id: string, title: string): Promise<Conversation> {
  const headers = await buildHeaders();

  const response = await fetch(`${API_BASE}/conversations/${id}`, {
    method: "PUT",
    headers,
    body: JSON.stringify({ title }),
  });

  if (!response.ok) {
    const error = await response.text();
    throw new Error(`Failed to update conversation: ${error}`);
  }

  return response.json();
}

/**
 * Delete a conversation
 */
export async function deleteConversation(id: string): Promise<void> {
  const headers = await buildHeaders(false);

  const response = await fetch(`${API_BASE}/conversations/${id}`, {
    method: "DELETE",
    headers,
  });

  if (!response.ok) {
    const error = await response.text();
    throw new Error(`Failed to delete conversation: ${error}`);
  }
}

/**
 * Send a message in a conversation and get AI response
 */
export async function sendMessage(conversationId: string, content: string): Promise<Message> {
  const headers = await buildHeaders();

  const response = await fetch(`${API_BASE}/conversations/${conversationId}/messages`, {
    method: "POST",
    headers,
    body: JSON.stringify({ content }),
  });

  if (!response.ok) {
    const error = await response.text();
    throw new Error(`Failed to send message: ${error}`);
  }

  return response.json();
}

/**
 * Send a message with streaming response (Server-Sent Events)
 * Yields stream events as they arrive from the backend
 */
export async function* sendMessageStream(
  conversationId: string,
  content: string
): AsyncGenerator<StreamEvent> {
  const headers = await buildHeaders();

  const response = await fetch(`${API_BASE}/agent/chat-stream`, {
    method: "POST",
    headers,
    body: JSON.stringify({
      question: content,
      conversation_id: conversationId,
    }),
  });

  if (!response.ok) {
    const error = await response.text();
    throw new Error(`Failed to send message: ${error}`);
  }

  const reader = response.body?.getReader();
  if (!reader) {
    throw new Error("No response body");
  }

  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });

      // Parse SSE events from buffer
      const lines = buffer.split("\n");
      buffer = lines.pop() || ""; // Keep incomplete line in buffer

      for (const line of lines) {
        if (line.startsWith("data: ")) {
          const jsonStr = line.slice(6).trim();
          if (jsonStr) {
            try {
              const event = JSON.parse(jsonStr) as StreamEvent;
              yield event;
            } catch (e) {
              console.warn("Failed to parse SSE event:", jsonStr);
            }
          }
        }
      }
    }

    // Process any remaining buffer
    if (buffer.startsWith("data: ")) {
      const jsonStr = buffer.slice(6).trim();
      if (jsonStr) {
        try {
          const event = JSON.parse(jsonStr) as StreamEvent;
          yield event;
        } catch (e) {
          console.warn("Failed to parse final SSE event:", jsonStr);
        }
      }
    }
  } finally {
    reader.releaseLock();
  }
}

/**
 * Get list of uploaded reports
 */
export async function getReports(): Promise<{ count: number; reports: string[] }> {
  const headers = await buildHeaders(false);

  const response = await fetch(`${API_BASE}/reports`, {
    headers,
  });

  if (!response.ok) {
    const error = await response.text();
    throw new Error(`Failed to fetch reports: ${error}`);
  }

  return response.json();
}

/**
 * Health check
 */
export async function healthCheck(): Promise<{ status: string; message: string }> {
  const response = await fetch(`${API_BASE}/health`);

  if (!response.ok) {
    throw new Error("Backend is not healthy");
  }

  return response.json();
}

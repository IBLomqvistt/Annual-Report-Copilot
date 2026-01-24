/**
 * API Client - Centralized API calls for the Annual Report Analyzer
 *
 * Handles all backend communication with proper typing.
 */

import { getUserId } from './userSession';

// API base URL - uses environment variable in production, localhost in development
export const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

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

// ============== API Functions ==============

/**
 * Upload a PDF file to the backend
 */
export async function uploadFile(file: File): Promise<UploadedFile> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(`${API_BASE}/upload`, {
    method: "POST",
    headers: {
      "X-User-Id": getUserId(),
    },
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
  const response = await fetch(`${API_BASE}/ask`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-User-Id": getUserId(),
    },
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
  const response = await fetch(`${API_BASE}/conversations`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-User-Id": getUserId(),
    },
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
  const response = await fetch(`${API_BASE}/conversations?skip=${skip}&limit=${limit}`, {
    headers: {
      "X-User-Id": getUserId(),
    },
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
  const response = await fetch(`${API_BASE}/conversations/${id}`, {
    headers: {
      "X-User-Id": getUserId(),
    },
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
  const response = await fetch(`${API_BASE}/conversations/${id}`, {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
      "X-User-Id": getUserId(),
    },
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
  const response = await fetch(`${API_BASE}/conversations/${id}`, {
    method: "DELETE",
    headers: {
      "X-User-Id": getUserId(),
    },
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
  const response = await fetch(`${API_BASE}/conversations/${conversationId}/messages`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-User-Id": getUserId(),
    },
    body: JSON.stringify({ content }),
  });

  if (!response.ok) {
    const error = await response.text();
    throw new Error(`Failed to send message: ${error}`);
  }

  return response.json();
}

/**
 * Get list of uploaded reports
 */
export async function getReports(): Promise<{ count: number; reports: string[] }> {
  const response = await fetch(`${API_BASE}/reports`, {
    headers: {
      "X-User-Id": getUserId(),
    },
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

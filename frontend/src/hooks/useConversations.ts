/**
 * Conversation Hooks - React Query hooks for conversation management
 */

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  getConversations,
  getConversation,
  createConversation,
  updateConversation,
  deleteConversation,
  sendMessage,
  type Conversation,
  type ConversationDetail,
  type Message,
} from "@/lib/api";

// Query keys for cache management
export const conversationKeys = {
  all: ["conversations"] as const,
  lists: () => [...conversationKeys.all, "list"] as const,
  list: (filters: { skip?: number; limit?: number }) =>
    [...conversationKeys.lists(), filters] as const,
  details: () => [...conversationKeys.all, "detail"] as const,
  detail: (id: string) => [...conversationKeys.details(), id] as const,
};

/**
 * Hook to fetch all conversations
 */
export function useConversations(skip = 0, limit = 50) {
  return useQuery({
    queryKey: conversationKeys.list({ skip, limit }),
    queryFn: () => getConversations(skip, limit),
    staleTime: 30000, // Consider data fresh for 30 seconds
  });
}

/**
 * Hook to fetch a single conversation with messages
 */
export function useConversation(id: string | null) {
  return useQuery({
    queryKey: conversationKeys.detail(id || ""),
    queryFn: () => getConversation(id!),
    enabled: !!id, // Only fetch if id is provided
    staleTime: 10000,
  });
}

/**
 * Hook to create a new conversation
 */
export function useCreateConversation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (title?: string) => createConversation(title),
    onSuccess: (newConversation) => {
      // Add to cache
      queryClient.setQueryData<Conversation[]>(
        conversationKeys.lists(),
        (old) => {
          if (!old) return [newConversation];
          return [newConversation, ...old];
        }
      );
      // Invalidate to ensure fresh data
      queryClient.invalidateQueries({ queryKey: conversationKeys.lists() });
    },
  });
}

/**
 * Hook to update a conversation's title
 */
export function useUpdateConversation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, title }: { id: string; title: string }) =>
      updateConversation(id, title),
    onSuccess: (updated) => {
      // Update in cache
      queryClient.setQueryData<Conversation[]>(
        conversationKeys.lists(),
        (old) => {
          if (!old) return [updated];
          return old.map((c) => (c.id === updated.id ? updated : c));
        }
      );
      // Also update detail cache if exists
      queryClient.setQueryData<ConversationDetail>(
        conversationKeys.detail(updated.id),
        (old) => {
          if (!old) return undefined;
          return { ...old, title: updated.title, updated_at: updated.updated_at };
        }
      );
    },
  });
}

/**
 * Hook to delete a conversation
 */
export function useDeleteConversation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => deleteConversation(id),
    onSuccess: (_, deletedId) => {
      // Remove from cache
      queryClient.setQueryData<Conversation[]>(
        conversationKeys.lists(),
        (old) => {
          if (!old) return [];
          return old.filter((c) => c.id !== deletedId);
        }
      );
      // Remove detail from cache
      queryClient.removeQueries({ queryKey: conversationKeys.detail(deletedId) });
    },
  });
}

/**
 * Hook to send a message in a conversation
 */
export function useSendMessage() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      conversationId,
      content,
    }: {
      conversationId: string;
      content: string;
    }) => sendMessage(conversationId, content),
    onSuccess: (newMessage, { conversationId }) => {
      // Add message to conversation detail cache
      queryClient.setQueryData<ConversationDetail>(
        conversationKeys.detail(conversationId),
        (old) => {
          if (!old) return undefined;

          // Create user message (we need to reconstruct it since the API only returns the AI message)
          const userMessage: Message = {
            id: `user-${Date.now()}`,
            conversation_id: conversationId,
            role: "user",
            content: newMessage.content, // This is actually the AI response
            created_at: new Date().toISOString(),
          };

          return {
            ...old,
            messages: [...old.messages, newMessage],
            updated_at: new Date().toISOString(),
          };
        }
      );
      // Update the conversation list to reflect updated_at
      queryClient.invalidateQueries({ queryKey: conversationKeys.lists() });
    },
  });
}

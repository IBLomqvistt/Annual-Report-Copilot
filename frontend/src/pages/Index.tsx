import { useState, useRef, useEffect, ReactNode } from "react";
import { ArrowRight, ArrowLeft, TrendingUp, Zap, Search, Users } from "lucide-react";
import { toast } from "sonner";
import { useNavigate } from "react-router-dom";
import {
  sendMessageStream,
  createConversation,
  getConversation,
  type SourceDetail,
  type StreamEvent,
} from "@/lib/api";
import { useConversations } from "@/hooks/useConversations";

// Check if Clerk is available
const isClerkAvailable = !!import.meta.env.VITE_CLERK_PUBLISHABLE_KEY;

// Import Clerk components only if available
import * as ClerkReact from "@clerk/clerk-react";

// Wrapper components that handle missing Clerk gracefully
const SignedIn = ({ children }: { children: ReactNode }) => {
  if (!isClerkAvailable) return <>{children}</>;
  return <ClerkReact.SignedIn>{children}</ClerkReact.SignedIn>;
};

const SignedOut = ({ children }: { children: ReactNode }) => {
  if (!isClerkAvailable) return null;
  return <ClerkReact.SignedOut>{children}</ClerkReact.SignedOut>;
};

const SignIn = (props: any) => {
  if (!isClerkAvailable) return null;
  return <ClerkReact.SignIn {...props} />;
};

const UserButton = (props: any) => {
  if (!isClerkAvailable) return null;
  return <ClerkReact.UserButton {...props} />;
};

// ============================================================================
// TYPES
// ============================================================================

interface LocalMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: string[];
  sourceDetails?: SourceDetail[];
}

// ============================================================================
// COMPONENTS
// ============================================================================

// Logo component - clickable, navigates to landing page
const Logo = ({
  size = "default",
  onClick
}: {
  size?: "small" | "default" | "large";
  onClick?: () => void;
}) => {
  const width = {
    small: "180px",
    default: "220px",
    large: "280px",
  }[size];

  return (
    <button
      onClick={onClick}
      className="flex items-center hover:opacity-80 transition-opacity cursor-pointer"
    >
      <img
        src="/logos/chainiq-logo.png"
        alt="ChainIQ"
        className="h-auto object-contain"
        style={{ width }}
      />
    </button>
  );
};

// Suggestion category with icon
const SuggestionCategory = ({
  icon: Icon,
  category,
  examples,
  onQueryClick,
}: {
  icon: React.ElementType;
  category: string;
  examples: string[];
  onQueryClick: (query: string) => void;
}) => (
  <div className="space-y-3">
    <div className="flex items-center gap-2 text-[#64748b]">
      <Icon className="w-4 h-4" />
      <span className="text-xs font-medium uppercase tracking-wider">{category}</span>
    </div>
    <div className="space-y-2">
      {examples.map((query) => (
        <button
          key={query}
          onClick={() => onQueryClick(query)}
          className="
            w-full p-3 rounded-lg text-left text-sm
            bg-[#111827] border border-[#1e293b]
            hover:border-blue-500/50 hover:bg-[#1e293b]
            text-[#94a3b8] hover:text-white
            transition-all duration-200
          "
        >
          {query}
        </button>
      ))}
    </div>
  </div>
);

// Citation badge component
const CitationBadge = ({
  citationId,
  sourceDetail,
}: {
  citationId: number;
  sourceDetail?: SourceDetail;
}) => {
  const [showTooltip, setShowTooltip] = useState(false);

  return (
    <span className="relative inline-block">
      <button
        onMouseEnter={() => setShowTooltip(true)}
        onMouseLeave={() => setShowTooltip(false)}
        className="
          inline-flex items-center justify-center
          min-w-[1.25rem] h-5 px-1.5 mx-0.5
          text-[10px] font-medium
          bg-[#1e293b] text-[#94a3b8]
          hover:bg-[#2d3748] hover:text-white
          rounded-full cursor-pointer transition-colors
        "
      >
        {citationId}
      </button>
      {showTooltip && sourceDetail && (
        <div className="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 w-64 p-3 bg-[#1e293b] border border-[#2d3748] rounded-lg shadow-xl z-50">
          <div className="text-xs font-medium text-blue-400 mb-1 truncate">
            {sourceDetail.filename}
            {sourceDetail.page && ` · Page ${sourceDetail.page}`}
          </div>
          <p className="text-xs text-[#94a3b8] leading-relaxed line-clamp-3">
            {sourceDetail.text_preview}
          </p>
        </div>
      )}
    </span>
  );
};

// Render content with citations
const renderContentWithCitations = (
  content: string,
  sourceDetails?: SourceDetail[]
) => {
  const citationRegex = /\[(\d+)\]/g;
  const parts: (string | JSX.Element)[] = [];
  let lastIndex = 0;
  let match;

  while ((match = citationRegex.exec(content)) !== null) {
    if (match.index > lastIndex) {
      parts.push(content.slice(lastIndex, match.index));
    }

    const citationId = parseInt(match[1], 10);
    const sourceDetail = sourceDetails?.find((s) => s.citation_id === citationId);

    parts.push(
      <CitationBadge
        key={`citation-${match.index}`}
        citationId={citationId}
        sourceDetail={sourceDetail}
      />
    );

    lastIndex = match.index + match[0].length;
  }

  if (lastIndex < content.length) {
    parts.push(content.slice(lastIndex));
  }

  return parts.length > 0 ? parts : content;
};

// Format message content with bold sections
const formatMessageContent = (
  content: string,
  sourceDetails?: SourceDetail[]
) => {
  const boldRegex = /\*\*([^*]+)\*\*/g;
  const segments: { text: string; isBold: boolean }[] = [];
  let lastIdx = 0;
  let boldMatch;

  while ((boldMatch = boldRegex.exec(content)) !== null) {
    if (boldMatch.index > lastIdx) {
      segments.push({ text: content.slice(lastIdx, boldMatch.index), isBold: false });
    }
    segments.push({ text: boldMatch[1], isBold: true });
    lastIdx = boldMatch.index + boldMatch[0].length;
  }

  if (lastIdx < content.length) {
    segments.push({ text: content.slice(lastIdx), isBold: false });
  }

  if (segments.length === 0) {
    return renderContentWithCitations(content, sourceDetails);
  }

  return segments.map((segment, idx) => {
    const renderedContent = renderContentWithCitations(segment.text, sourceDetails);
    if (segment.isBold) {
      return (
        <span key={idx} className="font-semibold text-blue-400">
          {renderedContent}
        </span>
      );
    }
    return <span key={idx}>{renderedContent}</span>;
  });
};

// User message component
const UserMessage = ({ content }: { content: string }) => (
  <div className="flex justify-end mb-4">
    <div
      className="
        max-w-[70%] px-5 py-3
        bg-gradient-to-r from-blue-500 to-purple-500
        text-white text-sm leading-relaxed
        rounded-2xl rounded-br-md
      "
    >
      {content}
    </div>
  </div>
);

// AI message component
const AIMessage = ({
  content,
  sourceDetails,
  isLoading,
  isStreaming,
}: {
  content: string;
  sourceDetails?: SourceDetail[];
  isLoading?: boolean;
  isStreaming?: boolean;
}) => (
  <div className="flex justify-start mb-4">
    <div
      className="
        max-w-[85%] p-6
        bg-[#111827] border border-[#1e293b]
        text-[#f8fafc] text-sm leading-relaxed
        rounded-2xl rounded-bl-md
        relative
      "
    >
      {/* ChainIQ icon */}
      <div className="absolute -top-3 -left-3 w-7 h-7 rounded-lg bg-gradient-to-br from-blue-500 to-purple-500 flex items-center justify-center shadow-lg">
        <span className="text-white text-xs font-bold">IQ</span>
      </div>

      {isLoading && !content ? (
        <div className="flex items-center gap-3 py-2">
          <div className="flex gap-1">
            <span
              className="w-2 h-2 bg-blue-400 rounded-full animate-bounce"
              style={{ animationDelay: "0ms" }}
            />
            <span
              className="w-2 h-2 bg-purple-400 rounded-full animate-bounce"
              style={{ animationDelay: "150ms" }}
            />
            <span
              className="w-2 h-2 bg-blue-400 rounded-full animate-bounce"
              style={{ animationDelay: "300ms" }}
            />
          </div>
          <span className="text-[#94a3b8]">Analyzing SEC filings...</span>
        </div>
      ) : (
        <div className="whitespace-pre-wrap">
          {formatMessageContent(content, sourceDetails)}
          {isStreaming && (
            <span className="inline-block w-2 h-4 bg-blue-400 animate-pulse ml-0.5" />
          )}
        </div>
      )}
    </div>
  </div>
);

// ============================================================================
// MAIN COMPONENT
// ============================================================================

const Index = () => {
  const navigate = useNavigate();
  const [messages, setMessages] = useState<LocalMessage[]>([]);
  const [isAsking, setIsAsking] = useState(false);
  const [inputValue, setInputValue] = useState("");
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  // Conversation state
  const [currentConversationId, setCurrentConversationId] = useState<string | null>(null);
  const skipLoadRef = useRef(false);

  // Fetch conversations
  const { refetch: refetchConversations } = useConversations();

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  // Load conversation messages when switching
  useEffect(() => {
    if (currentConversationId && !skipLoadRef.current) {
      loadConversation(currentConversationId);
    }
    skipLoadRef.current = false;
  }, [currentConversationId]);

  const loadConversation = async (conversationId: string) => {
    try {
      const conversation = await getConversation(conversationId);
      setMessages(
        conversation.messages.map((msg) => ({
          id: msg.id,
          role: msg.role as "user" | "assistant",
          content: msg.content,
          sources: msg.sources || undefined,
          sourceDetails: msg.source_details || undefined,
        }))
      );
    } catch (error) {
      console.error("Failed to load conversation:", error);
      toast.error("Failed to load conversation");
    }
  };

  const handleSendMessage = async (content: string) => {
    if (!content.trim()) return;

    // Create conversation if not exists
    let conversationId = currentConversationId;
    if (!conversationId) {
      try {
        const conversation = await createConversation();
        conversationId = conversation.id;
        skipLoadRef.current = true;
        setCurrentConversationId(conversationId);
        refetchConversations();
      } catch (error) {
        console.error("Failed to create conversation:", error);
        toast.error("Failed to start conversation");
        return;
      }
    }

    // Add user message to UI immediately
    const userMessage: LocalMessage = {
      id: `user-${Date.now()}`,
      role: "user",
      content,
    };
    setMessages((prev) => [...prev, userMessage]);
    setInputValue("");
    setIsAsking(true);

    // Add placeholder assistant message for streaming
    const assistantMessageId = `assistant-${Date.now()}`;
    const placeholderMessage: LocalMessage = {
      id: assistantMessageId,
      role: "assistant",
      content: "",
    };
    setMessages((prev) => [...prev, placeholderMessage]);

    try {
      let streamedContent = "";
      let sourceDetails: SourceDetail[] = [];

      // Stream the response
      for await (const event of sendMessageStream(conversationId, content)) {
        switch (event.type) {
          case "token":
            // Append token to the streamed content
            streamedContent += event.content;
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMessageId
                  ? { ...msg, content: streamedContent }
                  : msg
              )
            );
            break;

          case "complete":
            // Finalize with source details
            sourceDetails = event.source_details || [];
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMessageId
                  ? {
                      ...msg,
                      content: event.answer || streamedContent,
                      sourceDetails,
                    }
                  : msg
              )
            );
            break;

          case "error":
            console.error("Stream error:", event.error);
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMessageId
                  ? { ...msg, content: `Error: ${event.error}` }
                  : msg
              )
            );
            break;

          case "thinking":
          case "tool_call":
          case "tool_result":
            // Could show these as status updates if desired
            break;
        }
      }

      refetchConversations();
    } catch (error) {
      console.error("Ask error:", error);
      toast.error("Failed to get response. Please check if the backend is running.");

      setMessages((prev) =>
        prev.map((msg) =>
          msg.id === assistantMessageId
            ? {
                ...msg,
                content:
                  "Sorry, I couldn't connect to the backend. Please ensure the server is running.",
              }
            : msg
        )
      );
    } finally {
      setIsAsking(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    handleSendMessage(inputValue);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage(inputValue);
    }
  };

  // Categorized suggestions showcasing all capabilities
  const suggestionCategories = [
    {
      icon: TrendingUp,
      category: "Financial Analysis",
      examples: [
        "Compare Q3 2025 operating margins across all 5 companies",
        "Which company has the highest revenue growth?",
      ],
    },
    {
      icon: Zap,
      category: "Real-Time Data",
      examples: [
        "What's CRWD's stock price today?",
        "Latest news on Snowflake earnings",
      ],
    },
    {
      icon: Search,
      category: "Deep Research",
      examples: [
        "What are Datadog's main competitive risks?",
        "How is Palantir positioning for AI growth?",
      ],
    },
    {
      icon: Users,
      category: "Competitive Intel",
      examples: [
        "Compare net retention rates across all companies",
        "Who's winning in cloud observability?",
      ],
    },
  ];

  const hasMessages = messages.length > 0;

  return (
    <>
      {/* Sign-in screen for unauthenticated users */}
      <SignedOut>
        <div className="min-h-screen bg-[#0a0e1a] flex flex-col items-center justify-center px-4">
          <div className="text-center mb-8">
            <Logo size="large" onClick={() => navigate("/")} />
            <p className="mt-4 text-lg text-[#94a3b8]">
              Sign in to start analyzing AI companies
            </p>
          </div>
          <SignIn
            routing="hash"
            appearance={{
              elements: {
                rootBox: "mx-auto",
                card: "bg-[#111827] border border-[#1e293b] shadow-xl",
              },
            }}
          />
          <button
            onClick={() => navigate("/")}
            className="mt-6 text-sm text-[#64748b] hover:text-white transition-colors"
          >
            ← Back to home
          </button>
        </div>
      </SignedOut>

      {/* Main chat interface for authenticated users */}
      <SignedIn>
        <div className="min-h-screen bg-[#0a0e1a] flex flex-col">
      {/* ================================================================== */}
      {/* HEADER */}
      {/* ================================================================== */}
      <header className="fixed top-0 left-0 right-0 z-50 h-16 bg-[#0a0e1a]/90 backdrop-blur-lg border-b border-[#1e293b]/50">
        <div className="max-w-5xl mx-auto px-4 h-full flex items-center justify-between">
          <Logo size="small" onClick={() => navigate("/")} />

          <div className="flex items-center gap-4">
            <span className="text-xs text-[#64748b] hidden sm:block">
              PLTR · SNOW · DDOG · MDB · CRWD
            </span>
            <SignedIn>
              <UserButton
                afterSignOutUrl="/"
                appearance={{
                  elements: {
                    avatarBox: "w-8 h-8",
                  },
                }}
              />
            </SignedIn>
          </div>
        </div>
      </header>

      {/* ================================================================== */}
      {/* MAIN CONTENT */}
      {/* ================================================================== */}
      <main className="flex-1 pt-16 pb-32 overflow-y-auto">
        {!hasMessages ? (
          /* Empty State */
          <div className="max-w-3xl mx-auto px-4 pt-16 md:pt-24">
            <div className="text-center mb-12">
              <div className="flex justify-center mb-6">
                <Logo size="large" />
              </div>
              <p className="text-lg md:text-xl text-[#94a3b8]">
                What do you want to know about AI companies?
              </p>
            </div>

            {/* Large Input */}
            <form onSubmit={handleSubmit} className="mb-12">
              <div
                className="
                  flex items-center gap-3
                  h-14 px-5
                  bg-[#111827] border border-[#1e293b]
                  rounded-2xl
                  focus-within:border-blue-500
                  transition-colors
                "
              >
                <input
                  ref={inputRef}
                  type="text"
                  value={inputValue}
                  onChange={(e) => setInputValue(e.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder="Ask anything about PLTR, SNOW, DDOG, MDB, CRWD..."
                  className="
                    flex-1 bg-transparent border-0
                    text-white placeholder:text-[#64748b]
                    focus:outline-none text-base
                  "
                />
                <button
                  type="submit"
                  disabled={!inputValue.trim()}
                  className="
                    w-10 h-10 rounded-full
                    bg-gradient-to-r from-blue-500 to-purple-500
                    flex items-center justify-center
                    hover:shadow-lg hover:shadow-purple-500/25
                    disabled:opacity-50 disabled:cursor-not-allowed
                    transition-all
                  "
                >
                  <ArrowRight className="w-5 h-5 text-white" />
                </button>
              </div>
            </form>

            {/* Categorized Suggestions */}
            <div>
              <p className="text-sm text-[#64748b] mb-6">Explore what I can do:</p>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                {suggestionCategories.map((cat) => (
                  <SuggestionCategory
                    key={cat.category}
                    icon={cat.icon}
                    category={cat.category}
                    examples={cat.examples}
                    onQueryClick={handleSendMessage}
                  />
                ))}
              </div>
            </div>
          </div>
        ) : (
          /* Conversation View */
          <div className="max-w-3xl mx-auto px-4 pt-6">
            {messages.map((message, index) =>
              message.role === "user" ? (
                <UserMessage key={message.id} content={message.content} />
              ) : (
                <AIMessage
                  key={message.id}
                  content={message.content}
                  sourceDetails={message.sourceDetails}
                  isLoading={isAsking && !message.content}
                  isStreaming={isAsking && index === messages.length - 1 && !!message.content}
                />
              )
            )}
            <div ref={messagesEndRef} />
          </div>
        )}
      </main>

      {/* ================================================================== */}
      {/* INPUT BAR (when in conversation) */}
      {/* ================================================================== */}
      {hasMessages && (
        <div className="fixed bottom-0 left-0 right-0 bg-[#0a0e1a] border-t border-[#1e293b]">
          <div className="max-w-3xl mx-auto px-4 py-4">
            <form onSubmit={handleSubmit}>
              <div
                className="
                  flex items-center gap-3
                  h-12 px-4
                  bg-[#111827] border border-[#1e293b]
                  rounded-xl
                  focus-within:border-blue-500
                  transition-colors
                "
              >
                <input
                  type="text"
                  value={inputValue}
                  onChange={(e) => setInputValue(e.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder="Follow-up question..."
                  disabled={isAsking}
                  className="
                    flex-1 bg-transparent border-0
                    text-white placeholder:text-[#64748b]
                    focus:outline-none text-sm
                    disabled:opacity-50
                  "
                />
                <button
                  type="submit"
                  disabled={!inputValue.trim() || isAsking}
                  className="
                    w-8 h-8 rounded-full
                    bg-gradient-to-r from-blue-500 to-purple-500
                    flex items-center justify-center
                    hover:shadow-lg hover:shadow-purple-500/25
                    disabled:opacity-50 disabled:cursor-not-allowed
                    transition-all
                  "
                >
                  <ArrowRight className="w-4 h-4 text-white" />
                </button>
              </div>
            </form>

            {/* Footer */}
            <p className="text-center text-[10px] text-[#64748b] mt-3">
              Coverage: PLTR · SNOW · DDOG · MDB · CRWD | SEC Filings + Real-Time Data
            </p>
          </div>
        </div>
      )}
        </div>
      </SignedIn>
    </>
  );
};

export default Index;

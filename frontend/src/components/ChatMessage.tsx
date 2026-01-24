import { useState } from "react";
import { FileText, User, Bot, ChevronDown, ChevronUp } from "lucide-react";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";

interface SourceDetail {
  citation_id: number;
  filename: string;
  page: number | null;
  chunk_index: number | null;
  text_preview: string;
}

interface ChatMessageProps {
  role: "user" | "assistant";
  content: string;
  sources?: string[];
  sourceDetails?: SourceDetail[];
  isLoading?: boolean;
}

const CitationBadge = ({
  citationId,
  sourceDetail
}: {
  citationId: number;
  sourceDetail?: SourceDetail;
}) => {
  if (!sourceDetail) {
    return (
      <span className="inline-flex items-center justify-center min-w-[1.5rem] h-5 px-1.5 mx-0.5 text-xs font-medium bg-primary/20 text-primary rounded-full">
        [{citationId}]
      </span>
    );
  }

  return (
    <TooltipProvider delayDuration={200}>
      <Tooltip>
        <TooltipTrigger asChild>
          <button className="inline-flex items-center justify-center min-w-[1.5rem] h-5 px-1.5 mx-0.5 text-xs font-medium bg-primary/20 text-primary hover:bg-primary/30 rounded-full cursor-pointer transition-colors">
            [{citationId}]
          </button>
        </TooltipTrigger>
        <TooltipContent side="top" className="max-w-2xl w-[500px] max-h-96 overflow-y-auto p-4">
          <div className="space-y-2">
            <div className="flex items-center gap-2 text-xs font-medium text-primary sticky top-0 bg-popover pb-2 border-b border-border mb-2">
              <FileText className="w-3 h-3 flex-shrink-0" />
              <span className="truncate">{sourceDetail.filename}</span>
              {sourceDetail.page && (
                <span className="text-muted-foreground flex-shrink-0">| Page {sourceDetail.page}</span>
              )}
            </div>
            <p className="text-sm text-muted-foreground leading-relaxed break-words">
              {sourceDetail.text_preview}
            </p>
          </div>
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
  );
};

const renderContentWithCitations = (
  content: string,
  sourceDetails?: SourceDetail[]
) => {
  // Match citation patterns like [1], [2], [10], etc.
  const citationRegex = /\[(\d+)\]/g;
  const parts: (string | JSX.Element)[] = [];
  let lastIndex = 0;
  let match;

  while ((match = citationRegex.exec(content)) !== null) {
    // Add text before the citation
    if (match.index > lastIndex) {
      parts.push(content.slice(lastIndex, match.index));
    }

    const citationId = parseInt(match[1], 10);
    const sourceDetail = sourceDetails?.find(s => s.citation_id === citationId);

    parts.push(
      <CitationBadge
        key={`citation-${match.index}`}
        citationId={citationId}
        sourceDetail={sourceDetail}
      />
    );

    lastIndex = match.index + match[0].length;
  }

  // Add remaining text after last citation
  if (lastIndex < content.length) {
    parts.push(content.slice(lastIndex));
  }

  return parts.length > 0 ? parts : content;
};

const ChatMessage = ({ role, content, sources, sourceDetails, isLoading }: ChatMessageProps) => {
  const isUser = role === "user";
  const [sourcesExpanded, setSourcesExpanded] = useState(false);

  return (
    <div className={`flex gap-3 animate-fade-in ${isUser ? "flex-row-reverse" : ""}`}>
      <div
        className={`flex-shrink-0 w-8 h-8 rounded-lg flex items-center justify-center ${
          isUser ? "bg-primary" : "glass"
        }`}
      >
        {isUser ? (
          <User className="w-4 h-4 text-primary-foreground" />
        ) : (
          <Bot className="w-4 h-4 text-primary" />
        )}
      </div>

      <div className={`flex flex-col gap-2 max-w-[80%] ${isUser ? "items-end" : "items-start"}`}>
        <div
          className={`px-4 py-3 rounded-2xl ${
            isUser
              ? "bg-primary text-primary-foreground rounded-tr-sm"
              : "glass rounded-tl-sm"
          }`}
        >
          {isLoading ? (
            <div className="flex items-center gap-2">
              <div className="flex gap-1">
                <span className="w-2 h-2 bg-muted-foreground rounded-full animate-pulse" style={{ animationDelay: "0ms" }} />
                <span className="w-2 h-2 bg-muted-foreground rounded-full animate-pulse" style={{ animationDelay: "150ms" }} />
                <span className="w-2 h-2 bg-muted-foreground rounded-full animate-pulse" style={{ animationDelay: "300ms" }} />
              </div>
              <span className="text-sm text-muted-foreground">Analyzing...</span>
            </div>
          ) : (
            <p className="text-sm leading-relaxed whitespace-pre-wrap">
              {renderContentWithCitations(content, sourceDetails)}
            </p>
          )}
        </div>

        {sourceDetails && sourceDetails.length > 0 && (
          <div className="w-full">
            <button
              onClick={() => setSourcesExpanded(!sourcesExpanded)}
              className="flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground transition-colors"
            >
              <FileText className="w-3 h-3" />
              <span>{sourceDetails.length} sources referenced</span>
              {sourcesExpanded ? (
                <ChevronUp className="w-3 h-3" />
              ) : (
                <ChevronDown className="w-3 h-3" />
              )}
            </button>

            {sourcesExpanded && (
              <div className="mt-2 space-y-2 animate-fade-in">
                {sourceDetails.map((source) => (
                  <div
                    key={source.citation_id}
                    className="glass rounded-lg p-3 text-xs"
                  >
                    <div className="flex items-center gap-2 mb-1.5">
                      <span className="inline-flex items-center justify-center min-w-[1.5rem] h-5 px-1.5 font-medium bg-primary/20 text-primary rounded-full">
                        [{source.citation_id}]
                      </span>
                      <span className="font-medium truncate">{source.filename}</span>
                      {source.page && (
                        <span className="text-muted-foreground">Page {source.page}</span>
                      )}
                    </div>
                    <p className="text-muted-foreground leading-relaxed">
                      {source.text_preview}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};

export default ChatMessage;

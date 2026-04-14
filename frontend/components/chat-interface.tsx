"use client";

import { useState, useRef, useEffect } from "react";
import { Send, Loader2, User, Bot } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { usePolicyPilotStore } from "@/store/usePolicyPilotStore";
import { sendChatMessage } from "@/lib/api";
import type { ChatMessage } from "@/lib/types";
import { v4 as uuidv4 } from "uuid";

export function ChatInterface() {
  const {
    chatHistory,
    followUpQuestions,
    chatLoading,
    addChatMessage,
    setFollowUpQuestions,
    setChatLoading,
    setActiveDrawerCitation,
  } = usePolicyPilotStore();

  const [input, setInput] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [chatHistory]);

  async function handleSend(message: string) {
    if (!message.trim() || chatLoading) return;
    setInput("");
    setChatLoading(true);

    // Add user message immediately
    const userMsg: ChatMessage = {
      message_id: uuidv4(),
      role: "user",
      content: message,
      citations: [],
      timestamp: new Date().toISOString(),
    };
    addChatMessage(userMsg);

    try {
      const { message: assistantMsg, follow_up_questions } =
        await sendChatMessage(message);
      addChatMessage(assistantMsg);
      setFollowUpQuestions(follow_up_questions);
    } catch {
      const errMsg: ChatMessage = {
        message_id: uuidv4(),
        role: "assistant",
        content:
          "Sorry, I encountered an error. Please try again.",
        citations: [],
        timestamp: new Date().toISOString(),
      };
      addChatMessage(errMsg);
    } finally {
      setChatLoading(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <h2 className="font-semibold">Ask a follow-up question</h2>

      {/* Message history */}
      {chatHistory.length > 0 && (
        <div className="flex flex-col gap-3 rounded-lg border bg-muted/20 p-4 max-h-[400px] overflow-y-auto">
          {chatHistory.map((msg) => (
            <div
              key={msg.message_id}
              className={`flex gap-2.5 ${
                msg.role === "user" ? "flex-row-reverse" : ""
              }`}
            >
              {/* Avatar */}
              <div
                className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full border ${
                  msg.role === "user"
                    ? "bg-primary/10 border-primary/30"
                    : "bg-secondary border-border"
                }`}
              >
                {msg.role === "user" ? (
                  <User className="h-3.5 w-3.5 text-primary" />
                ) : (
                  <Bot className="h-3.5 w-3.5 text-muted-foreground" />
                )}
              </div>

              {/* Bubble */}
              <div
                className={`max-w-[80%] rounded-lg px-3 py-2 text-sm leading-relaxed ${
                  msg.role === "user"
                    ? "bg-primary text-primary-foreground"
                    : "bg-background border border-border"
                }`}
              >
                <p className="whitespace-pre-wrap">{msg.content}</p>
                {/* Citations */}
                {msg.citations.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1">
                    {msg.citations.map((c, i) => (
                      <button
                        key={i}
                        onClick={() => setActiveDrawerCitation(c)}
                        className="rounded border border-border bg-secondary/50 px-1.5 py-0.5 text-[10px] text-muted-foreground hover:border-primary/50 hover:text-foreground transition-colors"
                      >
                        {c.section_title} · p.{c.page_number}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}

          {/* Typing indicator */}
          {chatLoading && (
            <div className="flex gap-2.5">
              <div className="flex h-7 w-7 items-center justify-center rounded-full border bg-secondary">
                <Bot className="h-3.5 w-3.5 text-muted-foreground" />
              </div>
              <div className="flex items-center gap-1 rounded-lg border bg-background px-3 py-2">
                <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-muted-foreground [animation-delay:-0.3s]" />
                <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-muted-foreground [animation-delay:-0.15s]" />
                <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-muted-foreground" />
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>
      )}

      {/* Follow-up question chips */}
      {followUpQuestions.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {followUpQuestions.map((q) => (
            <button
              key={q}
              onClick={() => handleSend(q)}
              disabled={chatLoading}
              className="rounded-full border border-border bg-secondary/50 px-3 py-1.5 text-xs text-muted-foreground transition-colors hover:border-primary/50 hover:text-foreground disabled:opacity-50"
            >
              {q}
            </button>
          ))}
        </div>
      )}

      {/* Input */}
      <div className="flex gap-2">
        <Textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="e.g. Which plan has the best emergency coverage?"
          className="min-h-[60px] resize-none"
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              handleSend(input);
            }
          }}
        />
        <Button
          size="icon"
          onClick={() => handleSend(input)}
          disabled={!input.trim() || chatLoading}
          className="h-[60px] w-[60px] shrink-0"
        >
          {chatLoading ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <Send className="h-4 w-4" />
          )}
        </Button>
      </div>
    </div>
  );
}

"use client";

import { useCallback, useRef } from "react";
import type { ComparisonCell, SSEEvent } from "@/lib/types";

import { getStoredSessionId } from "@/lib/api";

const BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

interface UseSSEOptions {
  onCell: (cell: ComparisonCell) => void;
  onNarrative: (narrative: string) => void;
  onDone: () => void;
  onError: (message: string) => void;
}

export function useSSE(options: UseSSEOptions) {
  const abortRef = useRef<AbortController | null>(null);

  const start = useCallback(async () => {
    // Cancel any in-progress stream
    abortRef.current?.abort();
    abortRef.current = new AbortController();

    try {
      const sessionId = getStoredSessionId();
      const response = await fetch(
        `${BASE_URL}/api/comparison/generate`,
        {
          method: "POST",
          credentials: "include",
          signal: abortRef.current.signal,
          headers: {
            Accept: "text/event-stream",
            ...(sessionId ? { "X-Session-ID": sessionId } : {}),
          },
        }
      );

      if (!response.ok) {
        const err = await response.json().catch(() => ({}));
        options.onError(err.detail ?? "Failed to start comparison.");
        return;
      }

      const reader = response.body?.getReader();
      if (!reader) {
        options.onError("No response body from server.");
        return;
      }

      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? ""; // last incomplete line stays in buffer

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          const jsonStr = line.slice(6).trim();
          if (!jsonStr) continue;

          try {
            const event: SSEEvent = JSON.parse(jsonStr);
            if (event.type === "cell") options.onCell(event.cell);
            else if (event.type === "narrative") options.onNarrative(event.narrative);
            else if (event.type === "done") options.onDone();
            else if (event.type === "error") options.onError(event.message);
          } catch {
            // malformed JSON line — skip
          }
        }
      }
    } catch (err: unknown) {
      if (err instanceof Error && err.name === "AbortError") return;
      options.onError("Connection to server lost. Please try again.");
    }
  }, [options]);

  const stop = useCallback(() => {
    abortRef.current?.abort();
  }, []);

  return { start, stop };
}

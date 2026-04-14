"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { ComparisonTable } from "@/components/comparison-table";
import { ChatInterface } from "@/components/chat-interface";
import { CitationDrawer } from "@/components/citation-drawer";
import { useSSE } from "@/hooks/useSSE";
import { usePolicyPilotStore } from "@/store/usePolicyPilotStore";

export default function DashboardPage() {
  const router = useRouter();
  const {
    criteria,
    documents,
    comparisonCells,
    comparisonGenerating,
    narrative,
    addCell,
    setNarrative,
    setComparisonGenerating,
    clearComparison,
    setFollowUpQuestions,
  } = usePolicyPilotStore();

  const { start, stop } = useSSE({
    onCell: addCell,
    onNarrative: (n) => {
      setNarrative(n);
    },
    onDone: () => {
      setComparisonGenerating(false);
    },
    onError: (msg) => {
      console.error("SSE error:", msg);
      setComparisonGenerating(false);
    },
  });

  // Auto-start comparison on mount if we have criteria + docs but no cells yet
  useEffect(() => {
    if (!criteria || documents.length === 0) {
      router.push("/");
      return;
    }
    if (comparisonCells.length === 0 && !comparisonGenerating) {
      setComparisonGenerating(true);
      start();
    }
    return () => stop();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function handleRegenerate() {
    clearComparison();
    setFollowUpQuestions([]);
    setComparisonGenerating(true);
    start();
  }

  if (!criteria) return null;

  return (
    <div className="flex flex-col gap-10">
      {/* Header */}
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">Plan Comparison</h1>
          <p className="mt-1 text-muted-foreground">
            Comparing{" "}
            <span className="font-medium text-foreground">
              {criteria.criteria.length} criteria
            </span>{" "}
            across{" "}
            <span className="font-medium text-foreground">
              {Array.from(new Set(documents.flatMap((d) => d.plan_names))).length} plans
            </span>
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={handleRegenerate}
          disabled={comparisonGenerating}
          className="shrink-0 gap-1.5"
        >
          {comparisonGenerating ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : null}
          Regenerate
        </Button>
      </div>

      {/* Comparison table */}
      <ComparisonTable />

      {/* Narrative */}
      {narrative && (
        <>
          <Separator />
          <div className="flex flex-col gap-3">
            <h2 className="font-semibold">AI Recommendation</h2>
            <div className="rounded-lg border bg-muted/20 p-5">
              <p className="text-sm leading-relaxed whitespace-pre-wrap">
                {narrative}
              </p>
            </div>
          </div>
        </>
      )}

      {/* Chat */}
      <Separator />
      <ChatInterface />

      {/* Citation drawer */}
      <CitationDrawer />
    </div>
  );
}

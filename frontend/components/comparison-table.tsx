"use client";

import { Skeleton } from "@/components/ui/skeleton";
import { CoverageBadge } from "@/components/coverage-badge";
import { usePolicyPilotStore } from "@/store/usePolicyPilotStore";
import type { ComparisonCell, Criterion } from "@/lib/types";

const PRIORITY_BADGE: Record<string, string> = {
  high: "bg-red-500/15 text-red-500 border-red-500/30",
  medium: "bg-yellow-500/15 text-yellow-500 border-yellow-500/30",
  low: "bg-green-500/15 text-green-500 border-green-500/30",
};

export function ComparisonTable() {
  const {
    criteria,
    comparisonCells,
    comparisonGenerating,
    documents,
    setActiveDrawerCitation,
  } = usePolicyPilotStore();

  if (!criteria) return null;

  // Collect unique plan names in stable order
  const planNames = Array.from(
    new Set(documents.flatMap((d) => d.plan_names))
  );

  // Index cells for O(1) lookup
  const cellIndex = new Map<string, ComparisonCell>();
  comparisonCells.forEach((c) =>
    cellIndex.set(`${c.criterion_id}__${c.plan_name}`, c)
  );

  const totalExpected = criteria.criteria.length * planNames.length;
  const totalReceived = comparisonCells.length;
  const isComplete = !comparisonGenerating && totalReceived >= totalExpected;

  return (
    <div className="flex flex-col gap-3">
      {/* Progress indicator */}
      {comparisonGenerating && (
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-primary" />
          Analyzing plans… {totalReceived} of {totalExpected} cells complete
        </div>
      )}

      {/* Table */}
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b bg-muted/40">
              <th className="px-4 py-3 text-left font-medium text-muted-foreground w-[220px]">
                Criterion
              </th>
              {planNames.map((plan) => (
                <th
                  key={plan}
                  className="px-4 py-3 text-left font-medium text-muted-foreground min-w-[180px]"
                >
                  <span className="block truncate max-w-[200px]" title={plan}>
                    {plan}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {criteria.criteria.map((criterion, i) => (
              <tr
                key={criterion.criterion_id}
                className={i % 2 === 0 ? "bg-background" : "bg-muted/20"}
              >
                {/* Criterion label + priority */}
                <td className="px-4 py-3 align-top">
                  <div className="flex flex-col gap-1">
                    <span className="font-medium leading-snug">
                      {criterion.label}
                    </span>
                    <span
                      className={`inline-flex w-fit items-center rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                        PRIORITY_BADGE[criterion.priority]
                      }`}
                    >
                      {criterion.priority.toUpperCase()}
                    </span>
                  </div>
                </td>

                {/* Cells */}
                {planNames.map((plan) => {
                  const cell = cellIndex.get(
                    `${criterion.criterion_id}__${plan}`
                  );
                  return (
                    <td
                      key={plan}
                      className="px-4 py-3 align-top"
                    >
                      {!cell ? (
                        // Still loading this cell
                        <div className="flex flex-col gap-1.5">
                          <Skeleton className="h-5 w-20 rounded-full" />
                          <Skeleton className="h-3 w-32" />
                        </div>
                      ) : (
                        <div className="flex flex-col gap-1.5">
                          <CoverageBadge status={cell.status} />
                          <p className="text-xs text-muted-foreground leading-snug line-clamp-2">
                            {cell.summary}
                          </p>
                          {cell.citation && (
                            <button
                              onClick={() =>
                                setActiveDrawerCitation(cell.citation!)
                              }
                              className="mt-0.5 w-fit rounded border border-border bg-secondary/50 px-2 py-0.5 text-[10px] text-muted-foreground transition-colors hover:border-primary/50 hover:text-foreground"
                            >
                              {cell.citation.section_title} · p.
                              {cell.citation.page_number}
                            </button>
                          )}
                        </div>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

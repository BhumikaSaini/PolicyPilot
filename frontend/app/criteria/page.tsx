"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import {
  ChevronRight,
  Loader2,
  Plus,
  Trash2,
  Sparkles,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { Input } from "@/components/ui/input";
import { extractCriteria, confirmCriteria } from "@/lib/api";
import { usePolicyPilotStore } from "@/store/usePolicyPilotStore";
import type { Priority } from "@/lib/types";
import { v4 as uuidv4 } from "uuid";

const EXAMPLE_QUERIES = [
  "I need low monthly costs and therapist coverage",
  "I travel for work and take specialty medication monthly",
  "I want low deductibles and access to out-of-network specialists",
];

const PRIORITY_COLORS: Record<Priority, string> = {
  high: "bg-red-500/15 text-red-500 border-red-500/30",
  medium: "bg-yellow-500/15 text-yellow-500 border-yellow-500/30",
  low: "bg-green-500/15 text-green-500 border-green-500/30",
};

export default function CriteriaPage() {
  const router = useRouter();
  const criteria = usePolicyPilotStore((s) => s.criteria);
  const setCriteria = usePolicyPilotStore((s) => s.setCriteria);
  const updateCriterion = usePolicyPilotStore((s) => s.updateCriterion);
  const addCriterion = usePolicyPilotStore((s) => s.addCriterion);
  const removeCriterion = usePolicyPilotStore((s) => s.removeCriterion);

  const [userInput, setUserInput] = useState("");
  const [extracting, setExtracting] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Extract criteria
  async function handleExtract() {
    if (!userInput.trim()) return;
    setExtracting(true);
    setError(null);
    try {
      const result = await extractCriteria(userInput);
      setCriteria(result);
    } catch {
      setError("Failed to extract criteria. Please try again.");
    } finally {
      setExtracting(false);
    }
  }

  // Confirm criteria
  async function handleConfirm() {
    if (!criteria) return;
    setConfirming(true);
    setError(null);
    try {
      await confirmCriteria(criteria);
      router.push("/dashboard");
    } catch {
      setError("Failed to confirm criteria. Please try again.");
    } finally {
      setConfirming(false);
    }
  }

  // Add blank criterion
  function handleAddCriterion() {
    addCriterion({
      criterion_id: uuidv4(),
      label: "New Criterion",
      standard_term: "",
      user_description: "",
      plain_english: "",
      priority: "medium",
    });
  }

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-10">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold">What matters to you?</h1>
        <p className="mt-1 text-muted-foreground">
          Describe your health insurance needs in plain English. We'll extract
          the right criteria to compare your plans against.
        </p>
      </div>

      {/* Input section */}
      <div className="flex flex-col gap-3">
        <Textarea
          value={userInput}
          onChange={(e) => setUserInput(e.target.value)}
          placeholder="e.g. I need low monthly costs, mental health coverage, and access to out-of-network specialists"
          className="min-h-[100px] resize-none"
        />

        {/* Example chips */}
        <div className="flex flex-wrap gap-2">
          <span className="text-xs text-muted-foreground self-center">
            Try an example:
          </span>
          {EXAMPLE_QUERIES.map((q) => (
            <button
              key={q}
              onClick={() => setUserInput(q)}
              className="rounded-full border border-border bg-secondary/50 px-3 py-1 text-xs text-muted-foreground transition-colors hover:border-primary/50 hover:text-foreground"
            >
              {q}
            </button>
          ))}
        </div>

        <Button
          onClick={handleExtract}
          disabled={!userInput.trim() || extracting}
          className="self-start gap-2"
        >
          {extracting ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" />
              Analyzing your needs…
            </>
          ) : (
            <>
              <Sparkles className="h-4 w-4" />
              Extract Criteria
            </>
          )}
        </Button>
      </div>

      {/* Error */}
      {error && (
        <p className="rounded-md border border-destructive/50 bg-destructive/10 px-4 py-2 text-sm text-destructive">
          {error}
        </p>
      )}

      {/* Criteria table */}
      {criteria && criteria.criteria.length > 0 && (
        <div className="flex flex-col gap-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-semibold">Review your criteria</h2>
              <p className="text-sm text-muted-foreground">
                Edit labels, adjust priorities, add or remove criteria as needed.
              </p>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={handleAddCriterion}
              className="gap-1.5"
            >
              <Plus className="h-3.5 w-3.5" />
              Add Row
            </Button>
          </div>

          <div className="rounded-lg border">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-[200px]">Criterion</TableHead>
                  <TableHead>
                    <div className="flex items-center gap-1.5">
                      Standard Term
                      <Tooltip>
                        <TooltipTrigger asChild>
                          <span className="cursor-help rounded-full border border-border px-1.5 py-0.5 text-[10px] text-muted-foreground">
                            ?
                          </span>
                        </TooltipTrigger>
                        <TooltipContent side="top" className="max-w-[220px]">
                          We've mapped your words to official insurance
                          terminology used in policy documents.
                        </TooltipContent>
                      </Tooltip>
                    </div>
                  </TableHead>
                  <TableHead className="w-[130px]">Priority</TableHead>
                  <TableHead className="w-[50px]" />
                </TableRow>
              </TableHeader>
              <TableBody>
                {criteria.criteria.map((c) => (
                  <TableRow key={c.criterion_id}>
                    {/* Label */}
                    <TableCell>
                      <div className="flex flex-col gap-1">
                        <Input
                          value={c.label}
                          onChange={(e) =>
                            updateCriterion(c.criterion_id, {
                              label: e.target.value,
                            })
                          }
                          className="h-7 text-sm"
                        />
                        <Tooltip>
                          <TooltipTrigger asChild>
                            <p className="cursor-help truncate text-xs text-muted-foreground">
                              {c.plain_english}
                            </p>
                          </TooltipTrigger>
                          <TooltipContent
                            side="bottom"
                            className="max-w-[260px]"
                          >
                            {c.plain_english}
                          </TooltipContent>
                        </Tooltip>
                      </div>
                    </TableCell>

                    {/* Standard term */}
                    <TableCell>
                      <p className="text-sm text-muted-foreground">
                        {c.standard_term}
                      </p>
                    </TableCell>

                    {/* Priority */}
                    <TableCell>
                      <Select
                        value={c.priority}
                        onValueChange={(val) =>
                          updateCriterion(c.criterion_id, {
                            priority: val as Priority,
                          })
                        }
                      >
                        <SelectTrigger className="h-7 w-[110px]">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          {(["high", "medium", "low"] as Priority[]).map(
                            (p) => (
                              <SelectItem key={p} value={p}>
                                <Badge
                                  variant="outline"
                                  className={`text-xs ${PRIORITY_COLORS[p]}`}
                                >
                                  {p.charAt(0).toUpperCase() + p.slice(1)}
                                </Badge>
                              </SelectItem>
                            )
                          )}
                        </SelectContent>
                      </Select>
                    </TableCell>

                    {/* Delete */}
                    <TableCell>
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-7 w-7 text-muted-foreground hover:text-destructive"
                        onClick={() => removeCriterion(c.criterion_id)}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>

          {/* Confirm */}
          <Button
            onClick={handleConfirm}
            disabled={confirming || criteria.criteria.length === 0}
            className="self-end gap-2"
            size="lg"
          >
            {confirming ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Confirming…
              </>
            ) : (
              <>
                Generate Comparison
                <ChevronRight className="h-4 w-4" />
              </>
            )}
          </Button>
        </div>
      )}
    </div>
  );
}

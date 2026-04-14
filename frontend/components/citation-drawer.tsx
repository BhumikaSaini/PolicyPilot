"use client";

import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Badge } from "@/components/ui/badge";
import { BookOpen, FileText } from "lucide-react";
import { usePolicyPilotStore } from "@/store/usePolicyPilotStore";

export function CitationDrawer() {
  const { activeDrawerCitation, setActiveDrawerCitation } =
    usePolicyPilotStore();

  return (
    <Sheet
      open={!!activeDrawerCitation}
      onOpenChange={(open) => {
        if (!open) setActiveDrawerCitation(null);
      }}
    >
      <SheetContent side="right" className="w-full sm:max-w-md">
        {activeDrawerCitation && (
          <>
            <SheetHeader className="gap-1">
              <SheetTitle className="flex items-center gap-2 text-base">
                <BookOpen className="h-4 w-4 text-primary" />
                Source Reference
              </SheetTitle>
            </SheetHeader>

            <div className="mt-6 flex flex-col gap-5">
              {/* Plan + location */}
              <div className="flex flex-col gap-2">
                <div className="flex items-center gap-2">
                  <FileText className="h-4 w-4 shrink-0 text-muted-foreground" />
                  <span className="text-sm font-medium">
                    {activeDrawerCitation.plan_name}
                  </span>
                </div>
                <div className="flex flex-wrap gap-2 pl-6">
                  <Badge variant="secondary" className="text-xs">
                    {activeDrawerCitation.section_title}
                  </Badge>
                  <Badge variant="outline" className="text-xs">
                    Page {activeDrawerCitation.page_number}
                  </Badge>
                </div>
              </div>

              {/* Excerpt */}
              <div className="rounded-lg border bg-muted/40 p-4">
                <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground mb-2">
                  Excerpt
                </p>
                <p className="text-sm leading-relaxed">
                  "{activeDrawerCitation.excerpt}"
                </p>
              </div>

              <p className="text-xs text-muted-foreground">
                This excerpt was retrieved directly from the policy document.
                Review the full document to confirm coverage details before
                making a decision.
              </p>
            </div>
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}

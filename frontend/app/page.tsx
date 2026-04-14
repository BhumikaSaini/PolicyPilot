"use client";

import { useState, useCallback, useRef, useEffect } from "react";
import { useRouter } from "next/navigation";
import {
  Upload,
  FileText,
  Sparkles,
  X,
  Loader2,
  ChevronRight,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { uploadDocuments, loadSampleDocuments, pollDocumentStatus, getSession } from "@/lib/api";
import { usePolicyPilotStore } from "@/store/usePolicyPilotStore";
import type { PolicyDocument } from "@/lib/types";

const SAMPLE_DESCRIPTIONS = [""];

export default function LandingPage() {
  const router = useRouter();
  const { documents, addDocuments, updateDocument, removeDocument } = usePolicyPilotStore();
  
  useEffect(() => {
    getSession().catch(() => {});
  }, []);

  const [loadingSamples, setLoadingSamples] = useState(false);
  const [uploadingFiles, setUploadingFiles] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);

  // File upload
  const onDrop = useCallback(
    async (acceptedFiles: File[]) => {
      if (!acceptedFiles.length) return;
      setUploadingFiles(true);
      try {
        const initial = await uploadDocuments(acceptedFiles);
        addDocuments(initial);

        // Poll each document until ready
        await Promise.all(
          initial.map(async (doc) => {
            let attempts = 0;
            while (attempts < 30) {
              await new Promise((r) => setTimeout(r, 2000));
              const status = await pollDocumentStatus(doc.doc_id);
              updateDocument(doc.doc_id, {
                status: status.status,
                plan_names: status.plan_names,
              });
              if (status.status !== "processing") break;
              attempts++;
            }
          })
        );
      } catch (err) {
        console.error("Upload failed:", err);
      } finally {
        setUploadingFiles(false);
      }
    },
    [addDocuments, updateDocument]
  );

  // Load samples
  async function handleLoadSamples() {
    setLoadingSamples(true);
    try {
      const { documents: sampleDocs } = await loadSampleDocuments();
      // Replace current docs with samples (deduplicated)
      const existing = new Set(documents.map((d) => d.doc_id));
      const newDocs = sampleDocs.filter((d: PolicyDocument) => !existing.has(d.doc_id));
      addDocuments(newDocs);
    } catch (err) {
      console.error("Failed to load samples:", err);
    } finally {
      setLoadingSamples(false);
    }
  }

  const readyDocs = documents.filter((d) => d.status === "ready");
  const canProceed = readyDocs.length > 0;

  return (
    <div className="flex flex-col items-center gap-12 py-8">
      {/* Hero */}
      <div className="text-center">
        <h1 className="text-4xl font-bold tracking-tight sm:text-5xl">
          Find the plan that{" "}
          <span className="text-primary">actually fits</span>
        </h1>
        <p className="mt-4 max-w-xl text-lg text-muted-foreground">
          Upload your insurance PDFs, describe what matters to you, and get a
          cited comparison — no jargon, no guesswork.
        </p>
      </div>

      {/* Action cards */}
      <div className="grid w-full max-w-3xl gap-4 sm:grid-cols-2">
        {/* Upload card */}
        <Card className="group relative overflow-hidden border-dashed border-2 transition-colors hover:border-primary/50">
          <CardContent className="p-0">
            <div
              className="flex cursor-pointer flex-col items-center gap-3 p-8 text-center transition-colors hover:bg-primary/5"
              onClick={() => fileInputRef.current?.click()}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                const files = Array.from(e.dataTransfer.files).filter(
                  (f) => f.type === "application/pdf"
                );
                if (files.length) onDrop(files);
              }}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf"
                multiple
                className="hidden"
                onChange={(e) => {
                  const files = Array.from(e.target.files ?? []);
                  if (files.length) onDrop(files);
                }}
              />
              {uploadingFiles ? (
                <Loader2 className="h-8 w-8 animate-spin text-primary" />
              ) : (
                <Upload className="h-8 w-8 text-muted-foreground group-hover:text-primary transition-colors" />
              )}
              <div>
                <p className="font-medium">Upload Your Plans</p>
                <p className="mt-1 text-sm text-muted-foreground">
                  Drag & drop or click — PDF only, up to 50 MB each
                </p>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Sample card */}
        <Card className="group cursor-pointer border transition-colors hover:border-primary/50"
          onClick={handleLoadSamples}>
          <CardContent className="flex flex-col items-center gap-3 p-8 text-center">
            {loadingSamples ? (
              <Loader2 className="h-8 w-8 animate-spin text-primary" />
            ) : (
              <Sparkles className="h-8 w-8 text-muted-foreground group-hover:text-primary transition-colors" />
            )}
            <div>
              <p className="font-medium">Try Sample Plans</p>
              <p className="mt-1 text-sm text-muted-foreground">
                Explore with pre-loaded insurance documents
              </p>
            </div>
            <div className="flex flex-col gap-1 w-full mt-1">
              {SAMPLE_DESCRIPTIONS.map((d) => (
                <p key={d} className="text-xs text-muted-foreground">
                  · {d}
                </p>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Loaded documents list */}
      {documents.length > 0 && (
        <div className="w-full max-w-3xl">
          <p className="mb-3 text-sm font-medium text-muted-foreground">
            Loaded documents
          </p>
          <div className="flex flex-col gap-2">
            {documents.map((doc) => (
              <div
                key={doc.doc_id}
                className="flex items-center justify-between rounded-lg border bg-card px-4 py-3"
              >
                <div className="flex items-center gap-3">
                  <FileText className="h-4 w-4 shrink-0 text-muted-foreground" />
                  <div>
                    <p className="text-sm font-medium leading-none">
                      {doc.filename}
                    </p>
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {doc.status === "processing" ? (
                        <Badge variant="secondary" className="gap-1 text-xs">
                          <Loader2 className="h-3 w-3 animate-spin" />
                          Processing…
                        </Badge>
                      ) : doc.status === "failed" ? (
                        <Badge variant="destructive" className="text-xs">
                          Failed
                        </Badge>
                      ) : (
                        doc.plan_names.map((name) => (
                          <Badge key={name} variant="secondary" className="text-xs">
                            {name}
                          </Badge>
                        ))
                      )}
                    </div>
                  </div>
                </div>
                <Button
                  variant="ghost"
                  size="icon"
                  className="h-7 w-7 shrink-0 text-muted-foreground hover:text-destructive"
                  onClick={() => removeDocument(doc.doc_id)}
                >
                  <X className="h-4 w-4" />
                </Button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Proceed button */}
      {canProceed && (
        <Button
          size="lg"
          className="gap-2"
          onClick={() => router.push("/criteria")}
        >
          Describe Your Needs
          <ChevronRight className="h-4 w-4" />
        </Button>
      )}
    </div>
  );
}

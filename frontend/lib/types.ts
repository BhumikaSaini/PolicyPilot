// TypeScript types mirroring the backend Pydantic models exactly.
// If a backend model changes, we update the corresponding type here.

export type DocumentStatus = "processing" | "ready" | "failed";

export interface PolicyDocument {
  doc_id: string;
  filename: string;
  plan_names: string[];
  page_count: number;
  status: DocumentStatus;
  is_sample: boolean;
  uploaded_at: string;
}

export interface DocumentStatusResponse {
  doc_id: string;
  status: DocumentStatus;
  plan_names: string[];
}

export type Priority = "high" | "medium" | "low";

export interface Criterion {
  criterion_id: string;
  label: string;
  standard_term: string;
  user_description: string;
  plain_english: string;
  priority: Priority;
}

export interface CriteriaList {
  criteria: Criterion[];
}

export type CoverageStatus = "covered" | "partial" | "not_covered" | "unknown";

export interface Citation {
  doc_id: string;
  plan_name: string;
  section_title: string;
  page_number: number;
  excerpt: string;
}

export interface ComparisonCell {
  criterion_id: string;
  plan_name: string;
  status: CoverageStatus;
  summary: string;
  confidence: number;
  citation: Citation | null;
}

export interface ComparisonTable {
  plan_names: string[];
  cells: ComparisonCell[];
  narrative: string;
  generated_at: string;
}

export type MessageRole = "user" | "assistant";

export interface ChatMessage {
  message_id: string;
  role: MessageRole;
  content: string;
  citations: Citation[];
  timestamp: string;
}

export interface SessionState {
  session_id: string;
  documents: PolicyDocument[];
  criteria: CriteriaList | null;
  comparison_table: ComparisonTable | null;
  chat_history: ChatMessage[];
  follow_up_questions: string[];
  created_at: string;
  updated_at: string;
}

// SSE event types from POST /api/comparison/generate
export type SSEEvent =
  | { type: "cell"; cell: ComparisonCell }
  | { type: "narrative"; narrative: string }
  | { type: "done" }
  | { type: "error"; message: string };

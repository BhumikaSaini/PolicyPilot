import axios from "axios";
import type {
  CriteriaList,
  PolicyDocument,
  DocumentStatusResponse,
  SessionState,
  ChatMessage,
} from "./types";

const BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "";

export const api = axios.create({
  baseURL: BASE_URL,
  withCredentials: true,
});

// Attach session ID header on every request if available
api.interceptors.request.use((config) => {
  const sessionId = getStoredSessionId();
  if (sessionId) {
    config.headers["X-Session-ID"] = sessionId;
  }
  return config;
});

// Session ID storage (localStorage so it survives page navigation)
export function getStoredSessionId(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("pp_session_id");
}

export function storeSessionId(id: string): void {
  if (typeof window === "undefined") return;
  localStorage.setItem("pp_session_id", id);
}

export function clearStoredSessionId(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem("pp_session_id");
}

// Documents

export async function uploadDocuments(files: File[]): Promise<PolicyDocument[]> {
  const form = new FormData();
  files.forEach((f) => form.append("files", f));
  const { data } = await api.post("/api/documents/upload", form);
  return data;
}

export async function loadSampleDocuments(): Promise<{
  loaded: number;
  documents: PolicyDocument[];
}> {
  const { data } = await api.post("/api/documents/samples/load");
  return data;
}

export async function getSampleDocuments(): Promise<PolicyDocument[]> {
  const { data } = await api.get("/api/documents/samples");
  return data;
}

export async function pollDocumentStatus(
  docId: string
): Promise<DocumentStatusResponse> {
  const { data } = await api.get(`/api/documents/${docId}/status`);
  return data;
}

export async function updatePlanNames(
  docId: string,
  planNames: string[]
): Promise<void> {
  await api.patch(`/api/documents/${docId}/plan-names`, {
    plan_names: planNames,
  });
}

export async function deleteDocument(docId: string): Promise<void> {
  await api.delete(`/api/documents/${docId}`);
}

// Criteria

export async function extractCriteria(userInput: string): Promise<CriteriaList> {
  const { data } = await api.post("/api/criteria/extract", {
    user_input: userInput,
  });
  return data;
}

export async function confirmCriteria(criteria: CriteriaList): Promise<void> {
  await api.post("/api/criteria/confirm", { criteria });
}

// Chat

export async function sendChatMessage(message: string): Promise<{
  message: ChatMessage;
  follow_up_questions: string[];
}> {
  const { data } = await api.post("/api/chat", { message });
  return data;
}

export async function regenerateFollowUpQuestions(): Promise<{
  questions: string[];
}> {
  const { data } = await api.post("/api/chat/followup-questions");
  return data;
}

// Session

export async function getSession(): Promise<SessionState> {
  const { data } = await api.get("/api/session");
  if (data?.session_id) storeSessionId(data.session_id);
  return data;
}

export async function resetSession(): Promise<void> {
  await api.delete("/api/session");
  clearStoredSessionId();
}

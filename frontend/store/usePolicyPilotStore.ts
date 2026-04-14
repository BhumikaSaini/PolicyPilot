import { create } from "zustand";
import type {
  PolicyDocument,
  Criterion,
  CriteriaList,
  ComparisonCell,
  ComparisonTable,
  ChatMessage,
  Citation,
} from "@/lib/types";

interface PolicyPilotStore {
  // Documents
  documents: PolicyDocument[];
  setDocuments: (docs: PolicyDocument[]) => void;
  addDocuments: (docs: PolicyDocument[]) => void;
  updateDocument: (docId: string, updates: Partial<PolicyDocument>) => void;
  removeDocument: (docId: string) => void;

  // Criteria
  criteria: CriteriaList | null;
  setCriteria: (criteria: CriteriaList) => void;
  updateCriterion: (criterionId: string, updates: Partial<Criterion>) => void;
  addCriterion: (criterion: Criterion) => void;
  removeCriterion: (criterionId: string) => void;

  // Comparison
  comparisonCells: ComparisonCell[];
  narrative: string;
  comparisonGenerating: boolean;
  addCell: (cell: ComparisonCell) => void;
  setNarrative: (narrative: string) => void;
  setComparisonGenerating: (val: boolean) => void;
  clearComparison: () => void;

  // Chat
  chatHistory: ChatMessage[];
  followUpQuestions: string[];
  chatLoading: boolean;
  addChatMessage: (msg: ChatMessage) => void;
  setFollowUpQuestions: (questions: string[]) => void;
  setChatLoading: (val: boolean) => void;

  // UI state
  activeDrawerCitation: Citation | null;
  setActiveDrawerCitation: (citation: Citation | null) => void;

  // Session
  sessionId: string | null;
  setSessionId: (id: string) => void;
  resetStore: () => void;
}

const initialState = {
  documents: [],
  criteria: null,
  comparisonCells: [],
  narrative: "",
  comparisonGenerating: false,
  chatHistory: [],
  followUpQuestions: [],
  chatLoading: false,
  activeDrawerCitation: null,
  sessionId: null,
};

export const usePolicyPilotStore = create<PolicyPilotStore>((set) => ({
  ...initialState,

  // Documents
  setDocuments: (docs) => set({ documents: docs }),
  addDocuments: (docs) =>
    set((s) => ({ documents: [...s.documents, ...docs] })),
  updateDocument: (docId, updates) =>
    set((s) => ({
      documents: s.documents.map((d) =>
        d.doc_id === docId ? { ...d, ...updates } : d
      ),
    })),
  removeDocument: (docId) =>
    set((s) => ({
      documents: s.documents.filter((d) => d.doc_id !== docId),
    })),

  // Criteria
  setCriteria: (criteria) => set({ criteria }),
  updateCriterion: (criterionId, updates) =>
    set((s) => ({
      criteria: s.criteria
        ? {
            criteria: s.criteria.criteria.map((c) =>
              c.criterion_id === criterionId ? { ...c, ...updates } : c
            ),
          }
        : null,
    })),
  addCriterion: (criterion) =>
    set((s) => ({
      criteria: {
        criteria: [...(s.criteria?.criteria ?? []), criterion],
      },
    })),
  removeCriterion: (criterionId) =>
    set((s) => ({
      criteria: s.criteria
        ? {
            criteria: s.criteria.criteria.filter(
              (c) => c.criterion_id !== criterionId
            ),
          }
        : null,
    })),

  // Comparison
  addCell: (cell) =>
    set((s) => ({ comparisonCells: [...s.comparisonCells, cell] })),
  setNarrative: (narrative) => set({ narrative }),
  setComparisonGenerating: (val) => set({ comparisonGenerating: val }),
  clearComparison: () =>
    set({ comparisonCells: [], narrative: "", comparisonGenerating: false }),

  // Chat
  addChatMessage: (msg) =>
    set((s) => ({ chatHistory: [...s.chatHistory, msg] })),
  setFollowUpQuestions: (questions) => set({ followUpQuestions: questions }),
  setChatLoading: (val) => set({ chatLoading: val }),

  // UI
  setActiveDrawerCitation: (citation) =>
    set({ activeDrawerCitation: citation }),

  // Session
  setSessionId: (id) => set({ sessionId: id }),
  resetStore: () => set(initialState),
}));

/**
 * Zustand store for Onboarding Metro.
 *
 * view: 'upload' | 'processing' | 'map'
 *   - 'upload'     — Upload screen
 *   - 'processing' — Processing screen
 *   - 'map'        — Map view (admin review or new-hire route)
 */

import { create } from 'zustand'
import type { MapData, Owner, Role } from '../types/map'
import { useProgressStore } from './progressStore'
import type { EvalSummary } from '../components/EvalCard'

/** Status of a single document in the parse step. */
export interface ParseDocStatus {
  filename: string
  status: 'waiting' | 'parsing' | 'parsed' | 'cached' | 'error'
  pages: number | null
  seconds: number | null
  cached: boolean
}

/** Status of a single document in the extract step. */
export interface ExtractDocStatus {
  filename: string
  status: 'waiting' | 'extracting' | 'done' | 'unusable'
  stations: number | null
  needsReview: number | null
  skippedAfterDay14?: number | null
  seconds: number | null
}

export interface ProcessingState {
  /** Overall step: 1 = parse, 2 = extract, 3 = build, 4 = done */
  step: 1 | 2 | 3 | 4
  parseStartedAt: number | null
  extractStartedAt: number | null
  buildStartedAt: number | null
  parseDocs: ParseDocStatus[]
  extractDocs: ExtractDocStatus[]
  /** Provider string from the extract `start` event, e.g. "ollama" */
  provider: string | null
  /** Model string from the extract `start` event, e.g. "granite3.3:8b" */
  model: string | null
  /** Index of the doc currently being actively worked on (-1 = none) */
  activeParseIndex: number
  activeExtractIndex: number
  error: string | null
}

/** What the AI did in the last run, counted from the real pipeline events. */
export interface AiStats {
  documents: number
  pages: number
  tasksExtracted: number
  flaggedAtExtraction: number
  outOfScope: number
  groupsAfterMerge: number | null
  nearDuplicates: number | null
  linked: number | null
  conflictCandidates: number | null
  conflictsConfirmed: number | null
  absorbed: number
  stations: number
  model: string | null
}

export interface MapStore {
  aiStats: AiStats | null
  setAiStats: (stats: AiStats | null) => void
  reviewer: 'All' | Owner
  setReviewer: (r: 'All' | Owner) => void
  /** The document set the pipeline will read (sample or uploaded). */
  documents: DocInfo[]
  docSet: 'sample' | 'uploaded'
  setDocuments: (documents: DocInfo[], docSet: 'sample' | 'uploaded') => void
  view: 'upload' | 'processing' | 'map'
  mode: 'admin' | 'newhire'
  mapData: MapData | null
  isSampleData: boolean
  sampleReason: string | null
  dropped: string[]
  evalSummary: EvalSummary | null
  publishedAt: string | null
  processing: ProcessingState
  role: Role
  setRole: (role: Role) => void
  startProcessing: () => void
  setParseDocStatus: (update: Partial<ParseDocStatus> & { filename: string }) => void
  setActiveParseIndex: (i: number) => void
  moveToExtract: () => void
  setExtractDocStatus: (update: Partial<ExtractDocStatus> & { filename: string }) => void
  setActiveExtractIndex: (i: number) => void
  moveToBuild: () => void
  setDone: (
    mapData: MapData,
    isSample: boolean,
    reason: string | null,
    dropped?: string[],
    evalSummary?: EvalSummary | null,
  ) => void
  setProviderInfo: (provider: string, model: string) => void
  setError: (msg: string) => void
  setMode: (mode: 'admin' | 'newhire') => void
  resolveConflict: (stationId: string, choice: 'a' | 'b' | 'ask_hr') => void
  approveStation: (stationId: string) => void
  renameStation: (stationId: string, name: string) => void
  setOwner: (stationId: string, owner: Owner) => void
  markPublished: (at: string) => void
  startOver: () => void
}

export interface DocInfo {
  filename: string
  pages: number | null
}

/** The sample documents, used until GET /api/documents answers (same order as the backend). */
export const DOCUMENTS: DocInfo[] = [
  // Same order as the backend processes them (sorted by file name).
  { filename: 'Benefits_Overview.pdf', pages: 4 },
  { filename: 'Employee_Handbook.pdf', pages: 4 },
  { filename: 'IT_Setup_Guide.pdf', pages: 4 },
  { filename: 'Security_Policy.pdf', pages: 4 },
  { filename: 'Team_Directory.pdf', pages: 4 },
]

function makeInitialProcessing(docs: DocInfo[] = DOCUMENTS): ProcessingState {
  return {
    step: 1,
    parseStartedAt: null,
    extractStartedAt: null,
    buildStartedAt: null,
    parseDocs: docs.map((d) => ({
      filename: d.filename,
      status: 'waiting',
      pages: null,
      seconds: null,
      cached: false,
    })),
    extractDocs: docs.map((d) => ({
      filename: d.filename,
      status: 'waiting',
      stations: null,
      needsReview: null,
      seconds: null,
    })),
    provider: null,
    model: null,
    activeParseIndex: -1,
    activeExtractIndex: -1,
    error: null,
  }
}

const ROLE_KEY = 'onboarding-metro-role'
function readPersistedRole(): Role {
  try {
    const v = localStorage.getItem(ROLE_KEY)
    if (v === 'Engineer' || v === 'Sales' || v === 'Designer' || v === 'All') return v
  } catch {
    // ignore
  }
  return 'All'
}

export const useMapStore = create<MapStore>((set, get) => ({
  aiStats: null,
  setAiStats: (aiStats) => set({ aiStats }),
  reviewer: 'All',
  setReviewer: (reviewer) => set({ reviewer }),
  documents: DOCUMENTS,
  docSet: 'sample',
  setDocuments: (documents, docSet) =>
    set({ documents, docSet, processing: makeInitialProcessing(documents) }),
  view: 'upload',
  mode: 'admin',
  mapData: null,
  isSampleData: false,
  sampleReason: null,
  dropped: [],
  evalSummary: null,
  publishedAt: null,
  processing: makeInitialProcessing(),
  role: readPersistedRole(),

  setRole: (role) => {
    try {
      localStorage.setItem(ROLE_KEY, role)
    } catch {
      // ignore
    }
    set({ role })
  },

  startProcessing: () =>
    set({
      view: 'processing',
      processing: {
        ...makeInitialProcessing(get().documents),
        step: 1,
        parseStartedAt: Date.now(),
      },
    }),

  setParseDocStatus: (update) =>
    set((state) => ({
      processing: {
        ...state.processing,
        parseDocs: state.processing.parseDocs.map((d) =>
          d.filename === update.filename ? { ...d, ...update } : d,
        ),
      },
    })),

  setActiveParseIndex: (i) =>
    set((state) => ({
      processing: { ...state.processing, activeParseIndex: i },
    })),

  moveToExtract: () =>
    set((state) => ({
      processing: {
        ...state.processing,
        step: 2,
        activeParseIndex: -1,
        extractStartedAt: Date.now(),
      },
    })),

  setExtractDocStatus: (update) =>
    set((state) => ({
      processing: {
        ...state.processing,
        extractDocs: state.processing.extractDocs.map((d) =>
          d.filename === update.filename ? { ...d, ...update } : d,
        ),
      },
    })),

  setActiveExtractIndex: (i) =>
    set((state) => ({
      processing: { ...state.processing, activeExtractIndex: i },
    })),

  moveToBuild: () =>
    set((state) => ({
      processing: {
        ...state.processing,
        step: 3,
        activeExtractIndex: -1,
        buildStartedAt: Date.now(),
      },
    })),

  setProviderInfo: (provider, model) =>
    set((state) => ({
      processing: { ...state.processing, provider, model },
    })),

  setDone: (mapData, isSample, reason, dropped = [], evalSummary = null) =>
    set({
      mapData,
      isSampleData: isSample,
      sampleReason: reason ?? null,
      dropped,
      evalSummary,
      publishedAt: null,
      mode: 'admin',
      view: 'map',
      reviewer: 'All',
    }),

  setError: (msg) =>
    set((state) => ({
      processing: { ...state.processing, error: msg },
    })),

  setMode: (mode) => set({ mode }),

  resolveConflict: (stationId, choice) =>
    set((state) => {
      if (!state.mapData) return {}
      return {
        mapData: {
          ...state.mapData,
          stations: state.mapData.stations.map((s) =>
            s.id === stationId && s.conflict
              ? { ...s, conflict: { ...s.conflict, resolution: choice } }
              : s,
          ),
        },
      }
    }),

  approveStation: (stationId) =>
    set((state) => {
      if (!state.mapData) return {}
      return {
        mapData: {
          ...state.mapData,
          stations: state.mapData.stations.map((s) =>
            s.id === stationId ? { ...s, status: 'ok', review_reason: null } : s,
          ),
        },
      }
    }),

  renameStation: (stationId, name) => {
    const trimmed = name.trim().slice(0, 60)
    if (!trimmed) return
    set((state) => {
      if (!state.mapData) return {}
      return {
        mapData: {
          ...state.mapData,
          stations: state.mapData.stations.map((s) =>
            s.id === stationId ? { ...s, name: trimmed } : s,
          ),
        },
      }
    })
  },

  setOwner: (stationId, owner) =>
    set((state) => {
      if (!state.mapData) return {}
      return {
        mapData: {
          ...state.mapData,
          stations: state.mapData.stations.map((s) => (s.id === stationId ? { ...s, owner } : s)),
        },
      }
    }),

  markPublished: (at) => set({ publishedAt: at }),

  startOver: () => {
    useProgressStore.getState().reset()
    set({
      view: 'upload',
      mode: 'admin',
      mapData: null,
      isSampleData: false,
      sampleReason: null,
      dropped: [],
      evalSummary: null,
      publishedAt: null,
      aiStats: null,
      processing: makeInitialProcessing(get().documents),
      reviewer: 'All',
    })
  },
}))

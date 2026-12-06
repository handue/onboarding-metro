/**
 * TypeScript types mirroring map.schema.json exactly.
 * This file is the single source of frontend type truth for map data.
 * Keep in sync with backend/schemas/map.schema.json.
 */

/** The id of one of the three metro lines. */
export type LineId = 'tools' | 'people' | 'policies'

/** The owner role for a station, assigned by IBM Granite. */
export type Owner = 'HR' | 'Manager' | 'Buddy' | 'IT'

/** The role tag a station can carry. */
export type Role = 'Engineer' | 'Sales' | 'Designer' | 'All'

/** The review/conflict status of a station. */
export type StationStatus = 'ok' | 'needs_review' | 'conflict'

/** One of the three metro lines shown on the map. */
export interface MapLine {
  id: LineId
  name: string
  /** Hex color in #RRGGBB format. */
  color: string
}

/**
 * A source citation extracted from a PDF.
 * `match` is the text-similarity score (0–100) computed by quote matching;
 * null means not yet computed.
 */
export interface MapSource {
  /** PDF filename ending in ".pdf". */
  doc: string
  /** 1-based page number. */
  page: number
  /** Verbatim quoted text from the document. */
  quote: string
  /** Text-similarity score 0–100, or null if not yet computed. */
  match: number | null
}

/** One side of a conflict (a single citation). */
export interface ConflictSide {
  doc: string
  page: number
  quote: string
}

/**
 * A detected conflict between two source citations for the same topic.
 * `resolution` is null until the Admin resolves it.
 */
export interface MapConflict {
  summary: string
  a: ConflictSide
  b: ConflictSide
  resolution: null | 'a' | 'b' | 'ask_hr'
}

/** A single station on the metro map. */
export interface MapStation {
  id: string
  /** Display name, 1–60 characters. */
  name: string
  /** Primary line this station belongs to. Must be present in `lines`. */
  line: LineId
  /**
   * All lines this station belongs to (1–3, unique).
   * More than one entry means an interchange station.
   * Must contain `line`.
   */
  lines: LineId[]
  /** Onboarding day, 1–14. */
  day: number
  /** Normalized topic slug, e.g. "2fa_setup". */
  topic_key: string
  /** Short sign for the map (1-3 words); the full `name` is shown in the panel. */
  label?: string | null
  /** Role tags — at least one, at most four, unique. */
  roles: Role[]
  /** Task descriptions — 1 to 5 items. */
  tasks: string[]
  /** Source citations — 1 to 4 items. */
  sources: MapSource[]
  status: StationStatus
  /** Why this station needs review; null when status is "ok" or "conflict". */
  review_reason: string | null
  /** Conflict data; non-null if and only if status is "conflict". */
  conflict: MapConflict | null
  /** Owner assigned by IBM Granite; falls back to line default when absent. */
  owner?: Owner | null
}

/** Provenance metadata attached to a map. */
export interface MapMeta {
  provider: 'watsonx' | 'ollama' | 'sample'
  model: string
  /** ISO 8601 timestamp of generation. */
  generated_at: string
  /** True when this map is the pre-extracted sample fallback. */
  sample: boolean
  /** What the AI did in the run that produced this map (absent on older maps). */
  ai_stats?: MapAiStats | null
}

/** Counts from the pipeline run, saved with the map. */
export interface MapAiStats {
  documents: number | null
  pages: number | null
  tasks_extracted: number | null
  flagged_at_extraction: number | null
  out_of_scope: number | null
  groups_after_merge: number | null
  near_duplicates: number | null
  conflict_candidates: number | null
  conflicts_confirmed: number | null
  absorbed: number | null
  stations: number | null
}

/** The complete onboarding metro map — shown, published, and evaluated. */
export interface MapData {
  version: 1
  title: string
  /** Exactly 3 lines: tools, people, policies. */
  lines: MapLine[]
  /** 1–20 stations. */
  stations: MapStation[]
  meta: MapMeta
}

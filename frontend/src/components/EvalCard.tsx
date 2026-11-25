/**
 * EvalCard — Admin extraction quality card.
 * Shown inside ReviewDock under the summary line.
 */

import { useEffect, useState } from 'react'
import { useMapStore } from '../store/mapStore'

export interface EvalSummary {
  provider: string
  model: string
  map_generated_at: string
  evaluated_at: string
  ai_stations: number
  gt_stations: number
  matched: number
  /** Ground-truth tasks that appear anywhere on the map (also inside another station). */
  covered?: number
  coverage?: number
  precision: number
  recall: number
  line_accuracy: number
  day_exact: number
  conflicts_flagged: number
  conflicts_correct: number
  conflict_recall: number | null
  conflict_precision: number | null
  sources_total: number
  sources_verified: number
  flagged_for_review: number
}

interface Props {
  evalSummary: EvalSummary | null
  isSampleData: boolean
}

export default function EvalCard({ evalSummary, isSampleData }: Props) {
  const [fetched, setFetched] = useState<EvalSummary | null | 'not-found'>(null)
  // Uploaded company documents have no answer key, so they are never scored.
  const uploaded = useMapStore((s) => s.docSet) === 'uploaded'

  useEffect(() => {
    // Only fetch when no evalSummary provided, not sample data, and the sample documents were used
    if (evalSummary !== null) return
    if (isSampleData || uploaded) return
    let cancelled = false
    fetch('/api/eval-summary')
      .then(async (res) => {
        if (res.status === 404) {
          if (!cancelled) setFetched('not-found')
          return
        }
        const data = (await res.json()) as EvalSummary
        if (!cancelled) setFetched(data)
      })
      .catch(() => {
        if (!cancelled) setFetched('not-found')
      })
    return () => {
      cancelled = true
    }
  }, [evalSummary, isSampleData, uploaded])

  const summary: EvalSummary | null = evalSummary ?? (fetched !== 'not-found' ? fetched : null)

  const cardStyle: React.CSSProperties = {
    border: '1.5px solid var(--color-rule-tan)',
    borderRadius: 'var(--rounded-lg)',
    padding: '14px 16px',
    display: 'flex',
    flexDirection: 'column',
    gap: 12,
  }

  const titleStyle: React.CSSProperties = {
    fontFamily: 'var(--font-family)',
    fontSize: 'var(--font-size-title)',
    fontWeight: 700,
    color: 'var(--color-ink)',
    margin: 0,
  }

  const mutedStyle: React.CSSProperties = {
    fontFamily: 'var(--font-family)',
    fontSize: 'var(--font-size-caption)',
    color: 'var(--color-ink-secondary)',
    margin: 0,
  }

  if (evalSummary === null && uploaded) {
    return (
      <div style={cardStyle}>
        <h3 style={titleStyle}>Extraction quality</h3>
        <p style={mutedStyle}>
          Accuracy is measured on the sample documents, which have a hand-written answer key. Your
          own documents are not scored; check the flagged stations and sources instead.
        </p>
      </div>
    )
  }

  if (evalSummary === null && isSampleData) {
    return (
      <div style={cardStyle}>
        <h3 style={titleStyle}>Extraction quality</h3>
        <p style={mutedStyle}>Quality is measured on AI output only; sample data is not scored.</p>
      </div>
    )
  }

  if (evalSummary === null && fetched === 'not-found') {
    return (
      <div style={cardStyle}>
        <h3 style={titleStyle}>Extraction quality</h3>
        <p style={mutedStyle}>No evaluation yet.</p>
      </div>
    )
  }

  if (!summary) {
    // Still loading
    return (
      <div style={cardStyle}>
        <h3 style={titleStyle}>Extraction quality</h3>
        <p style={mutedStyle}>Loading…</p>
      </div>
    )
  }

  const conflictsCaught =
    summary.conflicts_correct !== undefined
      ? summary.conflicts_correct
      : summary.conflict_recall !== null
        ? Math.round(summary.conflict_recall * 3)
        : 0

  const evaluatedAt = (() => {
    try {
      return new Date(summary.evaluated_at).toLocaleString()
    } catch {
      return summary.evaluated_at
    }
  })()

  return (
    <div style={cardStyle}>
      <h3 style={titleStyle}>Extraction quality</h3>

      {/* Three big numbers */}
      {/* Same row height and the same gap for every metric; labels share one line height. */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'max-content 1fr',
          gridAutoRows: 'minmax(44px, auto)',
          columnGap: 12,
          rowGap: 10,
          alignItems: 'center',
        }}
      >
        <MetricRow
          value={`${summary.covered ?? summary.matched} of ${summary.gt_stations}`}
          label={
            summary.covered != null
              ? `expected tasks on the map (${summary.matched} as their own station)`
              : 'expected tasks found'
          }
        />
        <MetricRow value={`${conflictsCaught} of 3`} label="planted conflicts caught" />
        <MetricRow
          value={`${summary.sources_verified} of ${summary.sources_total}`}
          label="quotes verified"
        />
      </div>

      {/* Footnote */}
      <p style={mutedStyle}>
        Measured against a hand-written answer key for the 5 sample documents · {summary.model} ·{' '}
        {evaluatedAt}
      </p>
    </div>
  )
}

function MetricRow({ value, label }: { value: string; label: string }) {
  return (
    <>
      <span
        style={{
          fontFamily: 'var(--font-family)',
          fontSize: 'var(--font-size-display, 1.5rem)',
          fontWeight: 700,
          fontVariantNumeric: 'tabular-nums',
          color: 'var(--color-ink)',
          lineHeight: 1,
          whiteSpace: 'nowrap', // "17 of 18" always stays on one line
        }}
      >
        {value}
      </span>
      <span
        style={{
          fontFamily: 'var(--font-family)',
          fontSize: 'var(--font-size-caption)',
          lineHeight: 1.35,
          color: 'var(--color-ink-secondary)',
        }}
      >
        {label}
      </span>
    </>
  )
}

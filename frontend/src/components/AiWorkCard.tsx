/**
 * AiWorkCard — what the AI did in this run, counted from the real pipeline events.
 * Shown in ReviewDock so the admin sees the work behind the route before publishing.
 */

import { useMapStore, type AiStats } from '../store/mapStore'
import type { MapData } from '../types/map'

/** Counts saved with the map, so a reopened or published map still shows them. */
function fromMap(map: MapData | null): AiStats | null {
  const a = map?.meta?.ai_stats
  if (!map || map.meta.sample || !a) return null
  return {
    documents: a.documents ?? 0,
    pages: a.pages ?? 0,
    tasksExtracted: a.tasks_extracted ?? 0,
    flaggedAtExtraction: a.flagged_at_extraction ?? 0,
    outOfScope: a.out_of_scope ?? 0,
    groupsAfterMerge: a.groups_after_merge,
    nearDuplicates: a.near_duplicates,
    linked: null,
    conflictCandidates: a.conflict_candidates,
    conflictsConfirmed: a.conflicts_confirmed,
    absorbed: a.absorbed ?? 0,
    stations: a.stations ?? map.stations.length,
    model: map.meta.model,
  }
}

interface Step {
  value: string
  title: string
  detail: string
}

export default function AiWorkCard() {
  const live = useMapStore((st) => st.aiStats)
  const mapData = useMapStore((st) => st.mapData)
  const s = live ?? fromMap(mapData)
  if (!s) return null

  const merged = s.groupsAfterMerge != null ? s.tasksExtracted - s.groupsAfterMerge : null
  const steps: Step[] = [
    {
      value: `${s.documents}`,
      title: s.documents === 1 ? 'document read' : 'documents read',
      detail: `${s.pages} pages parsed with Docling, layout and tables kept`,
    },
    {
      value: `${s.tasksExtracted}`,
      title: 'tasks extracted',
      detail: `Granite read each document and cited the page and quote for every task${
        s.outOfScope > 0 ? `; ${s.outOfScope} beyond day 14 left out` : ''
      }`,
    },
  ]
  if (merged != null) {
    steps.push({
      value: `${merged + (s.nearDuplicates ?? 0)}`,
      title: 'duplicate tasks merged',
      detail:
        'The same task written in different documents became one station, keeping every source',
    })
  }
  if (s.conflictCandidates != null) {
    steps.push({
      value: `${s.conflictsConfirmed ?? 0} of ${s.conflictCandidates}`,
      title: 'conflicts confirmed',
      detail:
        'Rules picked tasks whose documents give different days or rules; Granite read both quotes and confirmed the real conflicts',
    })
  }
  // Same count as the "N to check" summary line, so the two never disagree.
  const toCheck = mapData
    ? mapData.stations.filter((st) => st.status === 'needs_review').length
    : s.flaggedAtExtraction
  steps.push({
    value: `${toCheck}`,
    title: toCheck === 1 ? 'station flagged for you' : 'stations flagged for you',
    detail: `Quotes that do not appear on the cited page, or unclear days, wait for your check (${s.flaggedAtExtraction} tasks were flagged while reading)`,
  })
  if (s.absorbed > 0) {
    steps.push({
      value: `${s.absorbed}`,
      title: 'small tasks folded in',
      detail: `Kept inside related stations so nothing is dropped from the ${s.stations}-station route`,
    })
  }

  return (
    <section
      aria-labelledby="ai-work-title"
      style={{
        border: '1.5px solid var(--color-rule-tan)',
        borderRadius: 'var(--rounded-lg)',
        padding: '14px 16px',
        display: 'flex',
        flexDirection: 'column',
        gap: 12,
      }}
    >
      <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between' }}>
        <h3
          id="ai-work-title"
          style={{
            fontFamily: 'var(--font-family)',
            fontSize: 'var(--font-size-title)',
            fontWeight: 700,
            color: 'var(--color-ink)',
            margin: 0,
          }}
        >
          What the AI did
        </h3>
        {s.model && (
          <span
            style={{
              fontFamily: 'var(--font-family)',
              fontSize: 'var(--font-size-caption)',
              color: 'var(--color-ink-secondary)',
            }}
          >
            {s.model}
          </span>
        )}
      </div>

      <ol
        style={{
          listStyle: 'none',
          margin: 0,
          padding: 0,
          display: 'grid',
          gridTemplateColumns: 'max-content 1fr',
          columnGap: 12,
          rowGap: 10,
        }}
      >
        {steps.map((step) => (
          <li key={step.title} style={{ display: 'contents' }}>
            <span
              style={{
                fontFamily: 'var(--font-family)',
                fontSize: 'var(--font-size-title)',
                fontWeight: 700,
                fontVariantNumeric: 'tabular-nums',
                color: 'var(--color-ink)',
                lineHeight: 1.35,
                whiteSpace: 'nowrap',
                textAlign: 'right',
              }}
            >
              {step.value}
            </span>
            <span
              style={{
                fontFamily: 'var(--font-family)',
                fontSize: 'var(--font-size-caption)',
                lineHeight: 1.35,
                color: 'var(--color-ink-secondary)',
              }}
            >
              <strong style={{ color: 'var(--color-ink)', fontWeight: 600 }}>{step.title}</strong>
              {' · '}
              {step.detail}
            </span>
          </li>
        ))}
      </ol>

      <p
        style={{
          fontFamily: 'var(--font-family)',
          fontSize: 'var(--font-size-caption)',
          color: 'var(--color-ink-secondary)',
          margin: 0,
        }}
      >
        The AI proposes; you confirm. Nothing reaches new hires until you publish.
      </p>
    </section>
  )
}

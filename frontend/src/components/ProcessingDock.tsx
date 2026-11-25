/**
 * ProcessingDock — right-hand dock shown while the pipeline runs.
 *
 * Shows:
 * - Display title + lede
 * - Three pipeline steps (Parse → Extract → Build) with status dots
 * - Per-document table: one row per doc, two cells (parse status, extract status)
 * - Provider/model info from the extract `start` event
 * - Running elapsed-time counter per active step (real time, no fake progress)
 * - Inline error with "Try again" if SSE fails
 * - aria-live region for status announcements
 */

import { useEffect, useRef, useState, type CSSProperties } from 'react'
import { useMapStore } from '../store/mapStore'
import { usePipeline } from '../hooks/usePipeline'

/** Elapsed-time counter that ticks once per second while startedAt is non-null. */
function ElapsedTimer({ startedAt }: { startedAt: number | null }) {
  // Re-render every second by counting intervals from startedAt.
  // We set up the interval only when startedAt is defined to satisfy the
  // lint rule that discourages unconditional setState inside effects.
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    if (startedAt === null) return
    const id = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(id)
  }, [startedAt])

  if (startedAt === null) return null

  const elapsed = Math.floor((now - startedAt) / 1000)

  return (
    <span
      style={{
        fontFamily: 'var(--font-family)',
        fontSize: 'var(--font-size-caption)',
        fontWeight: 600,
        color: 'var(--color-ink-secondary)',
        fontVariantNumeric: 'tabular-nums',
      }}
    >
      {elapsed}s
    </span>
  )
}

type ParseStatus = 'waiting' | 'parsing' | 'parsed' | 'cached' | 'error'
type ExtractStatus = 'waiting' | 'extracting' | 'done' | 'unusable'

function parseStatusText(s: {
  status: ParseStatus
  pages: number | null
  seconds: number | null
  cached: boolean
}): string {
  switch (s.status) {
    case 'waiting':
      return 'Waiting…'
    case 'parsing':
      return 'Parsing…'
    case 'parsed': {
      const parts = ['Parsed']
      if (s.pages != null) parts.push(`${s.pages} pages`)
      if (s.seconds != null) parts.push(`${s.seconds}s`)
      return parts.join(' · ')
    }
    case 'cached':
      return 'Loaded from cache'
    case 'error':
      return 'Failed'
  }
}

function extractStatusText(s: {
  status: ExtractStatus
  stations: number | null
  needsReview: number | null
  skippedAfterDay14?: number | null
  seconds: number | null
}): string {
  switch (s.status) {
    case 'waiting':
      return 'Waiting…'
    case 'extracting':
      return 'Extracting…'
    case 'done': {
      const parts: string[] = []
      if (s.stations != null) parts.push(`${s.stations} stations`)
      if (s.needsReview != null && s.needsReview > 0) parts.push(`${s.needsReview} to review`)
      if (s.skippedAfterDay14 != null && s.skippedAfterDay14 > 0)
        parts.push(`${s.skippedAfterDay14} out of scope`)
      if (s.seconds != null) parts.push(`${s.seconds}s`)
      return parts.length > 0 ? parts.join(' · ') : 'Done'
    }
    case 'unusable':
      return 'Unusable'
  }
}

export default function ProcessingDock() {
  const view = useMapStore((s) => s.view)
  const processing = useMapStore((s) => s.processing)
  const DOCUMENTS = useMapStore((s) => s.documents)
  const { startPipeline, loadSampleData } = usePipeline()

  // aria-live announcements
  const [announcement, setAnnouncement] = useState('')
  const prevParseStatuses = useRef<string[]>([])
  const prevExtractStatuses = useRef<string[]>([])

  // Announce when a document completes
  useEffect(() => {
    processing.parseDocs.forEach((doc, i) => {
      const prev = prevParseStatuses.current[i]
      if (
        prev !== doc.status &&
        (doc.status === 'parsed' || doc.status === 'cached' || doc.status === 'error')
      ) {
        const msg =
          doc.status === 'cached'
            ? `${doc.filename}: loaded from cache.`
            : doc.status === 'error'
              ? `${doc.filename}: parse failed.`
              : `${doc.filename}: parsed${doc.pages != null ? `, ${doc.pages} pages` : ''}.`
        setAnnouncement(msg)
      }
      prevParseStatuses.current[i] = doc.status
    })
  }, [processing.parseDocs])

  useEffect(() => {
    processing.extractDocs.forEach((doc, i) => {
      const prev = prevExtractStatuses.current[i]
      if (prev !== doc.status && (doc.status === 'done' || doc.status === 'unusable')) {
        const msg =
          doc.status === 'unusable'
            ? `${doc.filename}: extraction unusable.`
            : `${doc.filename}: ${doc.stations ?? 0} stations extracted.`
        setAnnouncement(msg)
      }
      prevExtractStatuses.current[i] = doc.status
    })
  }, [processing.extractDocs])

  if (view !== 'processing') return null

  const { step, provider, model, error } = processing

  const totalCount = DOCUMENTS.length
  const parsedCount = processing.parseDocs.filter((d) =>
    ['parsed', 'cached', 'error'].includes(d.status),
  ).length
  const extractedCount = processing.extractDocs.filter((d) =>
    ['done', 'unusable'].includes(d.status),
  ).length
  const stationsFound = processing.extractDocs.reduce((n, d) => n + (d.stations ?? 0), 0)
  const pagesRead = processing.parseDocs.reduce((n, d) => n + (d.pages ?? 0), 0)

  // Overall progress from real events only: parsing 15%, extraction 70%, building 15%.
  const buildPart = step >= 4 ? 1 : step === 3 ? 0.5 : 0
  const overall = Math.round(
    100 *
      (0.15 * (parsedCount / totalCount) + 0.7 * (extractedCount / totalCount) + 0.15 * buildPart),
  )

  const stageState = (n: 1 | 2 | 3) => (step > n ? 'is-done' : step === n ? 'is-active' : '')

  const activeParse = processing.parseDocs[processing.activeParseIndex]
  const activeExtract = processing.extractDocs[processing.activeExtractIndex]

  const parseDetail =
    step > 1
      ? `${parsedCount} documents, ${pagesRead} pages read`
      : step === 1
        ? activeParse
          ? `Reading ${activeParse.filename}`
          : `Parsing ${parsedCount} of ${totalCount}…`
        : 'Waiting to start'
  const extractDetail =
    step > 2
      ? `${stationsFound} tasks found in ${extractedCount} documents`
      : step === 2
        ? activeExtract
          ? `Reading ${activeExtract.filename} · ${extractedCount} of ${totalCount} done · ${stationsFound} tasks so far`
          : `Extracting ${extractedCount} of ${totalCount}…`
        : 'Waiting to start'
  const buildDetail =
    step >= 4
      ? 'Route ready'
      : step === 3
        ? 'Linking the same task across documents and checking for conflicts'
        : 'Waiting to start'

  return (
    <div
      className="rise"
      style={{
        background: 'var(--color-board-cream)',
        border: '2px solid var(--color-ink)',
        borderRadius: 'var(--rounded-xl)',
        padding: 30,
        boxShadow: 'var(--shadow-board-ambient)',
      }}
    >
      <div
        aria-live="polite"
        aria-atomic="true"
        className="sr-only"
        style={{
          position: 'absolute',
          width: 1,
          height: 1,
          overflow: 'hidden',
          clip: 'rect(0,0,0,0)',
        }}
      >
        {announcement}
      </div>

      <div>
        <h2 className="display">Building your route.</h2>
        <p className="lede">
          Docling reads the PDFs in seconds. Granite then reads each document; this takes a few
          minutes on a laptop.
        </p>
        {(provider || model) && (
          <p style={{ margin: '8px 0 0', fontSize: 13, fontWeight: 700, color: 'var(--ink-2)' }}>
            {provider && model
              ? `Model: ${model} via ${provider.charAt(0).toUpperCase() + provider.slice(1)}`
              : provider
                ? `Provider: ${provider}`
                : `Model: ${model}`}
          </p>
        )}
      </div>

      <ol className="stages">
        <li
          className={`stage-item ${stageState(1)}`}
          style={{ '--c': 'var(--tools)' } as CSSProperties}
        >
          <span className="stage-dot" aria-hidden="true" />
          <div>
            <p className="stage-name">Parse documents</p>
            <p className="stage-detail">
              Docling · {parseDetail}
              {step === 1 && (
                <>
                  {' · '}
                  <ElapsedTimer startedAt={processing.parseStartedAt} />
                </>
              )}
            </p>
            {step >= 1 && (
              <ul className="stage-docs" aria-label="Parsing status per document">
                {DOCUMENTS.map((doc, idx) => {
                  const d = processing.parseDocs[idx]
                  return (
                    <li
                      key={doc.filename}
                      className={
                        step === 1 && processing.activeParseIndex === idx ? 'is-active' : ''
                      }
                    >
                      <span className="doc-name" title={doc.filename}>
                        {doc.filename.replace('.pdf', '')}
                      </span>
                      <span>{parseStatusText(d)}</span>
                    </li>
                  )
                })}
              </ul>
            )}
          </div>
        </li>
        <li
          className={`stage-item ${stageState(2)}`}
          style={{ '--c': 'var(--people)' } as CSSProperties}
        >
          <span className="stage-dot" aria-hidden="true" />
          <div>
            <p className="stage-name">Extract tasks</p>
            <p className="stage-detail">
              Granite · {extractDetail}
              {step === 2 && (
                <>
                  {' · '}
                  <ElapsedTimer startedAt={processing.extractStartedAt} />
                </>
              )}
            </p>
            {step >= 2 && (
              <ul className="stage-docs" aria-label="Extraction status per document">
                {DOCUMENTS.map((doc, idx) => {
                  const d = processing.extractDocs[idx]
                  return (
                    <li
                      key={doc.filename}
                      className={
                        step === 2 && processing.activeExtractIndex === idx ? 'is-active' : ''
                      }
                    >
                      <span className="doc-name" title={doc.filename}>
                        {doc.filename.replace('.pdf', '')}
                      </span>
                      <span>{extractStatusText(d)}</span>
                    </li>
                  )
                })}
              </ul>
            )}
          </div>
        </li>
        <li
          className={`stage-item ${stageState(3)}`}
          style={{ '--c': 'var(--policies)' } as CSSProperties}
        >
          <span className="stage-dot" aria-hidden="true" />
          <div>
            <p className="stage-name">Build map</p>
            <p className="stage-detail">
              {buildDetail}
              {step === 3 && (
                <>
                  {' · '}
                  <ElapsedTimer startedAt={processing.buildStartedAt} />
                </>
              )}
            </p>
          </div>
        </li>
      </ol>

      <div className="proc-progress">
        <div className="proc-progress-text">
          <span>Overall</span>
          <span className="num">{overall}%</span>
        </div>
        <div
          className="bar bar-lg"
          role="progressbar"
          aria-label="Overall processing progress"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={overall}
        >
          <div className="bar-fill" style={{ width: `${overall}%` }} />
        </div>
      </div>

      {error && (
        <div role="alert" className="note-box" style={{ marginTop: 20, display: 'grid', gap: 10 }}>
          <p style={{ margin: 0 }}>{error}</p>
          <div style={{ display: 'flex', gap: 8 }}>
            <button type="button" className="btn btn-primary" onClick={startPipeline}>
              Try again
            </button>
            <button type="button" className="btn btn-secondary" onClick={loadSampleData}>
              Use sample data
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

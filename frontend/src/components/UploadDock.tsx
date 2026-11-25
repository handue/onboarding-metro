/**
 * UploadDock — right-hand dock shown on the Upload screen.
 *
 * Shows:
 * - Display-size title and lede describing what happens
 * - The active document set (samples or uploads) with page counts, from GET /api/documents
 * - Full-width primary "Generate the map" button
 */

import { useEffect, useState } from 'react'
import { useMapStore, type DocInfo } from '../store/mapStore'
import { usePipeline } from '../hooks/usePipeline'
import type { MapData } from '../types/map'
import type { EvalSummary } from './EvalCard'

interface LastResult {
  map: MapData
  eval: EvalSummary | null
}

/** PDF file icon glyph as an inline SVG */
function PdfGlyph() {
  return (
    <svg width="28" height="34" viewBox="0 0 28 34" aria-hidden="true" style={{ flexShrink: 0 }}>
      <rect
        x="1"
        y="1"
        width="26"
        height="32"
        rx="3"
        fill="var(--color-board-cream)"
        stroke="var(--color-rule-tan)"
        strokeWidth="1.5"
      />
      <rect x="5" y="8" width="14" height="2" rx="1" fill="var(--color-ink-secondary)" />
      <rect x="5" y="13" width="18" height="2" rx="1" fill="var(--color-ink-secondary)" />
      <rect x="5" y="18" width="12" height="2" rx="1" fill="var(--color-ink-secondary)" />
      <text
        x="14"
        y="30"
        textAnchor="middle"
        fontSize="7"
        fontWeight="800"
        fontFamily="var(--font-family)"
        fill="var(--color-line-people)"
      >
        PDF
      </text>
    </svg>
  )
}

export default function UploadDock() {
  const { startPipeline, isStarting } = usePipeline()
  const view = useMapStore((s) => s.view)
  const DOCUMENTS = useMapStore((s) => s.documents)
  const docSet = useMapStore((s) => s.docSet)
  const setDocuments = useMapStore((s) => s.setDocuments)
  const [lastResult, setLastResult] = useState<LastResult | null>(null)
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState<string | null>(null)

  // The document set the backend will read (sample or the company's own uploads).
  useEffect(() => {
    fetch('/api/documents')
      .then((res) => (res.ok ? res.json() : null))
      .then((data: { set?: 'sample' | 'uploaded'; documents?: DocInfo[] } | null) => {
        if (data?.documents?.length) setDocuments(data.documents, data.set ?? 'sample')
      })
      .catch(() => {})
  }, [setDocuments])

  async function sendDocuments(url: string, body?: FormData) {
    setUploading(true)
    setUploadError(null)
    try {
      const res = await fetch(url, { method: 'POST', body })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) throw new Error(data?.detail ?? `Upload failed (HTTP ${res.status})`)
      setDocuments(data.documents, data.set)
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Upload failed')
    } finally {
      setUploading(false)
    }
  }

  function onFilesChosen(e: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files ?? [])
    e.target.value = ''
    if (!files.length) return
    const form = new FormData()
    files.forEach((f) => form.append('files', f))
    void sendDocuments('/api/documents', form)
  }

  // The last real AI result, if any, can be reopened without waiting for a new run.
  useEffect(() => {
    let cancelled = false
    fetch('/api/last-map')
      .then((res) => (res.ok ? (res.json() as Promise<LastResult>) : null))
      .then((data) => {
        if (!cancelled && data && !data.map.meta?.sample) setLastResult(data)
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [])

  const openLastResult = () => {
    if (!lastResult) return
    useMapStore.getState().setDone(lastResult.map, false, null, [], lastResult.eval)
  }

  const totalPages = DOCUMENTS.reduce((sum, d) => sum + (d.pages ?? 0), 0)

  // Only render on the upload view
  if (view !== 'upload') return null

  return (
    <div
      className="rise"
      style={{
        background: 'var(--color-board-cream)',
        border: '2px solid var(--color-ink)',
        borderRadius: 'var(--rounded-xl)',
        padding: 30,
        boxShadow: 'var(--shadow-board-ambient)',
        display: 'flex',
        flexDirection: 'column',
        gap: 'var(--spacing-lg)',
        height: '100%',
      }}
    >
      {/* Title + lede */}
      <div>
        <h1
          style={{
            fontFamily: 'var(--font-family)',
            fontSize: 'var(--font-size-display)',
            fontWeight: 'var(--font-weight-display)',
            lineHeight: 'var(--line-height-display)',
            letterSpacing: 'var(--letter-spacing-display)',
            color: 'var(--color-ink)',
            marginBottom: 12,
          }}
        >
          Turn your onboarding PDFs into a route.
        </h1>
        <p
          style={{
            fontFamily: 'var(--font-family)',
            fontSize: 'var(--font-size-lede)',
            fontWeight: 'var(--font-weight-lede)',
            lineHeight: 'var(--line-height-lede)',
            color: 'var(--color-ink-secondary)',
            maxWidth: '36ch',
          }}
        >
          {docSet === 'uploaded'
            ? 'Your onboarding documents are ready. We read them, pull out the tasks, and lay them out as stations on three lines.'
            : 'Northwind Labs sent five documents for your first two weeks. We read them, pull out the tasks, and lay them out as stations on three lines.'}
        </p>
      </div>

      {/* Document list */}
      <div>
        <div
          style={{
            fontFamily: 'var(--font-family)',
            fontSize: 'var(--font-size-label)',
            fontWeight: 'var(--font-weight-label)',
            color: 'var(--color-ink)',
            marginBottom: 'var(--spacing-sm)',
          }}
        >
          {docSet === 'uploaded' ? 'Your documents' : 'Sample documents'}
        </div>

        <ul style={{ listStyle: 'none' }}>
          {DOCUMENTS.map((doc, idx) => (
            <li
              key={doc.filename}
              style={{
                display: 'grid',
                gridTemplateColumns: '28px 1fr',
                gap: 10,
                alignItems: 'center',
                padding: '12px 2px',
                borderTop: idx === 0 ? 'none' : '1.5px solid var(--color-rule-tan)',
              }}
            >
              <PdfGlyph />
              <div>
                <div
                  style={{
                    fontFamily: 'var(--font-family)',
                    fontSize: 14.5,
                    fontWeight: 700,
                    color: 'var(--color-ink)',
                    lineHeight: 1.3,
                  }}
                >
                  {doc.filename}
                </div>
                <div
                  style={{
                    fontFamily: 'var(--font-family)',
                    fontSize: 'var(--font-size-caption)',
                    fontWeight: 'var(--font-weight-caption)',
                    color: 'var(--color-ink-secondary)',
                    fontVariantNumeric: 'tabular-nums',
                    marginTop: 2,
                  }}
                >
                  {doc.pages != null ? `${doc.pages} pages` : 'PDF'}
                </div>
              </div>
            </li>
          ))}
        </ul>

        <div
          style={{
            fontFamily: 'var(--font-family)',
            fontSize: 'var(--font-size-label)',
            fontWeight: 'var(--font-weight-label)',
            color: 'var(--color-ink)',
            marginTop: 'var(--spacing-md)',
            fontVariantNumeric: 'tabular-nums',
          }}
        >
          {DOCUMENTS.length} documents · {totalPages} pages
        </div>

        {/* Use your own documents (HR), or go back to the samples */}
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, marginTop: 14 }}>
          <label
            className="btn btn-secondary"
            style={{ minHeight: 44, fontSize: 15, position: 'relative' }}
          >
            {uploading ? 'Uploading…' : 'Upload your PDFs'}
            <input
              type="file"
              accept="application/pdf,.pdf"
              multiple
              disabled={uploading || isStarting}
              onChange={onFilesChosen}
              style={{ position: 'absolute', width: 1, height: 1, opacity: 0 }}
            />
          </label>
          {docSet === 'uploaded' && (
            <button
              type="button"
              className="btn btn-secondary"
              style={{ minHeight: 44, fontSize: 15 }}
              disabled={uploading || isStarting}
              onClick={() => void sendDocuments('/api/documents/reset')}
            >
              Use sample documents
            </button>
          )}
        </div>
        <p style={{ margin: '8px 0 0', fontSize: 13.5, color: 'var(--color-ink-secondary)' }}>
          Up to 10 PDFs, 15 MB each. Accuracy scores are shown for the sample documents only.
        </p>
        {uploadError && (
          <p role="alert" style={{ margin: '8px 0 0', fontSize: 14, fontWeight: 700 }}>
            {uploadError}
          </p>
        )}
      </div>

      {/* Spacer pushes button to bottom */}
      <div style={{ flex: 1 }} />

      {/* Generate button */}
      <button
        onClick={startPipeline}
        disabled={isStarting}
        style={{
          width: '100%',
          height: 52,
          background: isStarting ? 'var(--color-disabled-fill)' : 'var(--color-ink)',
          color: isStarting ? 'var(--color-disabled-text)' : 'var(--color-ink-on-dark)',
          border: `2px solid ${isStarting ? 'var(--color-todo-stroke)' : 'var(--color-ink)'}`,
          borderRadius: 'var(--rounded-lg)',
          fontFamily: 'var(--font-family)',
          fontSize: 'var(--font-size-button)',
          fontWeight: 'var(--font-weight-button)',
          cursor: isStarting ? 'not-allowed' : 'pointer',
          boxShadow: isStarting ? 'none' : 'var(--shadow-primary-lift)',
          transition: `background var(--duration-color) var(--ease-out)`,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          gap: 8,
        }}
      >
        Generate the map →
      </button>

      {lastResult && (
        <button
          type="button"
          onClick={openLastResult}
          disabled={isStarting}
          style={{
            marginTop: 10,
            width: '100%',
            height: 44,
            background: 'transparent',
            color: 'var(--color-ink)',
            border: '2px solid transparent',
            borderRadius: 'var(--rounded-lg)',
            fontFamily: 'var(--font-family)',
            fontSize: 15,
            fontWeight: 700,
            cursor: 'pointer',
          }}
        >
          Open the last generated map
          {lastResult.map.meta?.generated_at
            ? ` (${new Date(lastResult.map.meta.generated_at).toLocaleString()})`
            : ''}
        </button>
      )}
    </div>
  )
}

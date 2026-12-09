/**
 * InsightsCard — "Where new hires get stuck" section for the HR review dock.
 * Loads GET /api/insights, shows stuck steps filtered by reviewer, and can
 * summarize with IBM Granite via POST /api/insights/summary.
 */

import { useEffect, useId, useState } from 'react'
import { useMapStore } from '../store/mapStore'
import { IS_DEMO, demoUrl } from '../lib/demo'
import { OWNER_LABEL } from '../lib/owners'
import type { Owner } from '../types/map'

interface StuckStep {
  id: string
  name: string
  owner: Owner
  day: number
  late: number
  done: number
  quote: string
  doc: string
  page: number
}

interface Insights {
  hires: number
  stuck: StuckStep[]
  owners: Record<string, number>
  summary?: string | null
  summary_note?: string
}

export default function InsightsCard() {
  const reviewer = useMapStore((s) => s.reviewer)

  const [insights, setInsights] = useState<Insights | null>(null)
  const [loadError, setLoadError] = useState(false)
  const [loading, setLoading] = useState(false)
  const [summarizing, setSummarizing] = useState(false)
  const [summary, setSummary] = useState<string | null | undefined>(undefined)
  const [summaryNote, setSummaryNote] = useState<string | null>(null)
  const [downloading, setDownloading] = useState(false)
  const [downloadError, setDownloadError] = useState(false)

  const headingId = useId()

  async function loadInsights() {
    setLoading(true)
    setLoadError(false)
    try {
      const url = IS_DEMO ? demoUrl('insights.json') : '/api/insights'
      const res = await fetch(url)
      if (!res.ok) {
        if (res.status === 404) {
          setInsights({ hires: 0, stuck: [], owners: {} })
        } else {
          setLoadError(true)
        }
        return
      }
      const data = (await res.json()) as Insights
      setInsights(data)
      // In demo mode insights.json may already carry a summary
      if (IS_DEMO && data.summary !== undefined) {
        setSummary(data.summary ?? null)
        setSummaryNote(data.summary_note ?? null)
      }
    } catch {
      setLoadError(true)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadInsights()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function handleSummarize() {
    if (!insights) return
    if (IS_DEMO) {
      setSummary(insights.summary ?? null)
      setSummaryNote(insights.summary_note ?? null)
      return
    }
    setSummarizing(true)
    try {
      const res = await fetch('/api/insights/summary', { method: 'POST' })
      if (res.ok) {
        const data = (await res.json()) as Insights & {
          summary: string | null
          summary_note: string
        }
        setSummary(data.summary)
        setSummaryNote(data.summary_note)
      }
    } catch {
      // silent — the section stays without a summary
    } finally {
      setSummarizing(false)
    }
  }

  async function handleDownloadPdf() {
    setDownloading(true)
    setDownloadError(false)
    try {
      const res = await fetch('/api/insights/report', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ summary: summary ?? null, summary_note: summaryNote }),
      })
      if (!res.ok) {
        setDownloadError(true)
        return
      }
      const disposition = res.headers.get('Content-Disposition') ?? ''
      const match = disposition.match(/filename="([^"]+)"/)
      const filename = match ? match[1] : 'onboarding-report.pdf'
      const url = URL.createObjectURL(await res.blob())
      const a = document.createElement('a')
      a.href = url
      a.download = filename
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      // Revoke a moment later: revoking right after click() can cancel the download in Safari.
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch {
      setDownloadError(true)
    } finally {
      setDownloading(false)
    }
  }

  const visibleRows =
    insights && reviewer !== 'All'
      ? insights.stuck.filter((s) => s.owner === reviewer)
      : (insights?.stuck ?? [])

  return (
    <section
      aria-labelledby={headingId}
      style={{
        border: '1.5px solid var(--color-muted-border)',
        borderRadius: 'var(--rounded-lg)',
        padding: 16,
        display: 'flex',
        flexDirection: 'column',
        gap: 10,
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <h3
          id={headingId}
          style={{
            fontFamily: 'var(--font-family)',
            fontSize: 'var(--font-size-title)',
            fontWeight: 700,
            color: 'var(--color-ink)',
            margin: 0,
          }}
        >
          Where new hires get stuck
        </h3>
        <button
          type="button"
          onClick={() => void loadInsights()}
          disabled={loading}
          style={{
            background: 'transparent',
            border: 'none',
            fontFamily: 'var(--font-family)',
            fontSize: 'var(--font-size-caption)',
            color: 'var(--color-ink-secondary)',
            cursor: loading ? 'default' : 'pointer',
            padding: 0,
          }}
        >
          Refresh
        </button>
      </div>

      {loadError && (
        <p
          role="alert"
          style={{
            fontFamily: 'var(--font-family)',
            fontSize: 'var(--font-size-caption)',
            color: 'var(--color-ink-secondary)',
            margin: 0,
          }}
        >
          Could not load progress.
        </p>
      )}

      {insights && (
        <>
          <p
            style={{
              fontFamily: 'var(--font-family)',
              fontSize: 'var(--font-size-caption)',
              color: 'var(--color-ink-secondary)',
              margin: 0,
            }}
          >
            {insights.hires === 0
              ? 'No progress yet. It appears here as new hires follow the route.'
              : `From the progress of ${insights.hires} new ${insights.hires === 1 ? 'hire' : 'hires'}.`}
          </p>

          {insights.hires > 0 && (
            <>
              {visibleRows.length === 0 ? (
                <p
                  style={{
                    fontFamily: 'var(--font-family)',
                    fontSize: 'var(--font-size-caption)',
                    color: 'var(--color-ink-secondary)',
                    margin: 0,
                  }}
                >
                  Nothing late in your steps.
                </p>
              ) : (
                <ul
                  style={{
                    margin: 0,
                    paddingLeft: 18,
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 6,
                  }}
                >
                  {visibleRows.map((step) => (
                    <li
                      key={step.id}
                      style={{
                        fontFamily: 'var(--font-family)',
                        fontSize: 'var(--font-size-caption)',
                        color: 'var(--color-ink)',
                      }}
                    >
                      <strong>{step.name}</strong>
                      {` — Late for ${step.late} of ${insights.hires} · Owner: ${OWNER_LABEL[step.owner]} · Day ${step.day}`}
                    </li>
                  ))}
                </ul>
              )}

              <button
                type="button"
                onClick={() => void handleSummarize()}
                disabled={summarizing}
                style={{
                  alignSelf: 'flex-start',
                  background: 'transparent',
                  border: '1.5px solid var(--color-ink)',
                  borderRadius: 'var(--rounded-sm)',
                  fontFamily: 'var(--font-family)',
                  fontSize: 'var(--font-size-caption)',
                  fontWeight: 700,
                  color: 'var(--color-ink)',
                  cursor: summarizing ? 'default' : 'pointer',
                  padding: '4px 14px',
                }}
              >
                {summarizing ? 'Granite is reading the progress…' : 'Summarize with IBM Granite'}
              </button>

              {summary !== undefined && (
                <>
                  {summary !== null && (
                    <blockquote className="insight-summary">{summary}</blockquote>
                  )}
                  {summaryNote && (
                    <p
                      style={{
                        fontFamily: 'var(--font-family)',
                        fontSize: 'var(--font-size-caption)',
                        color: 'var(--color-ink-secondary)',
                        margin: 0,
                      }}
                    >
                      {summaryNote}
                    </p>
                  )}

                  {!IS_DEMO && (
                    <>
                      <button
                        type="button"
                        disabled={downloading}
                        onClick={() => void handleDownloadPdf()}
                        style={{
                          alignSelf: 'flex-start',
                          background: 'transparent',
                          border: '1.5px solid var(--color-ink)',
                          borderRadius: 'var(--rounded-sm)',
                          fontFamily: 'var(--font-family)',
                          fontSize: 'var(--font-size-caption)',
                          fontWeight: 700,
                          color: 'var(--color-ink)',
                          cursor: downloading ? 'default' : 'pointer',
                          padding: '4px 14px',
                        }}
                      >
                        {downloading ? 'Preparing the PDF…' : 'Download PDF report'}
                      </button>
                      {downloadError && (
                        <p
                          role="alert"
                          style={{
                            fontFamily: 'var(--font-family)',
                            fontSize: 'var(--font-size-caption)',
                            color: 'var(--color-ink-secondary)',
                            margin: 0,
                          }}
                        >
                          Could not make the PDF. Try again.
                        </p>
                      )}
                    </>
                  )}

                  {IS_DEMO && (
                    <>
                      <a
                        href={demoUrl('sample-report.pdf')}
                        download="onboarding-report-sample.pdf"
                        style={{
                          alignSelf: 'flex-start',
                          background: 'transparent',
                          border: '1.5px solid var(--color-ink)',
                          borderRadius: 'var(--rounded-sm)',
                          fontFamily: 'var(--font-family)',
                          fontSize: 'var(--font-size-caption)',
                          fontWeight: 700,
                          color: 'var(--color-ink)',
                          textDecoration: 'none',
                          padding: '4px 14px',
                        }}
                      >
                        Download sample PDF report
                      </a>
                      <p
                        style={{
                          fontFamily: 'var(--font-family)',
                          fontSize: 'var(--font-size-caption)',
                          color: 'var(--color-ink-secondary)',
                          margin: 0,
                        }}
                      >
                        View-only demo: this report was saved from the same test run. The full app
                        builds a new one from live progress.
                      </p>
                    </>
                  )}
                </>
              )}
            </>
          )}
        </>
      )}
    </section>
  )
}

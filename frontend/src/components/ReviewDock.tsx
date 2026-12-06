/**
 * ReviewDock — Admin review panel.
 *
 * Shows summary counts, conflict cards (with resolution radios),
 * needs-review stations (with rename + approve), dropped stations,
 * and the Publish map button.
 */

import { originalHref } from '../lib/docLinks'
import { IS_DEMO } from '../lib/demo'
import { useRef, useState } from 'react'
import { useMapStore } from '../store/mapStore'
import EvalCard from './EvalCard'
import AiWorkCard from './AiWorkCard'
import InsightsCard from './InsightsCard'
import { OWNERS, OWNER_LABEL, ownerOf } from '../lib/owners'
import type { Owner } from '../types/map'

function SampleBanner({ reason }: { reason: string | null }) {
  return (
    <div
      role="status"
      style={{
        background: 'var(--color-ground-butter)',
        border: '2px solid var(--color-ink)',
        borderRadius: 'var(--rounded-sm)',
        padding: '10px 14px',
        display: 'flex',
        gap: 8,
        alignItems: 'flex-start',
      }}
    >
      <span
        style={{
          fontFamily: 'var(--font-family)',
          fontSize: 'var(--font-size-micro)',
          fontWeight: 700,
          background: 'var(--color-ink)',
          color: 'var(--color-ink-on-dark)',
          borderRadius: 'var(--rounded-pill)',
          padding: '2px 10px',
          flexShrink: 0,
          whiteSpace: 'nowrap',
        }}
      >
        Sample data
      </span>
      {reason && (
        <span
          style={{
            fontFamily: 'var(--font-family)',
            fontSize: 'var(--font-size-caption)',
            fontWeight: 600,
            color: 'var(--color-ink-secondary)',
          }}
        >
          {reason}
        </span>
      )}
    </div>
  )
}

export default function ReviewDock() {
  const mapData = useMapStore((s) => s.mapData)
  const isSampleData = useMapStore((s) => s.isSampleData)
  const sampleReason = useMapStore((s) => s.sampleReason)
  const dropped = useMapStore((s) => s.dropped)
  const evalSummary = useMapStore((s) => s.evalSummary)
  const publishedAt = useMapStore((s) => s.publishedAt)
  const resolveConflict = useMapStore((s) => s.resolveConflict)
  const approveStation = useMapStore((s) => s.approveStation)
  const renameStation = useMapStore((s) => s.renameStation)
  const markPublished = useMapStore((s) => s.markPublished)
  const setMode = useMapStore((s) => s.setMode)
  const reviewer = useMapStore((s) => s.reviewer)
  const setReviewer = useMapStore((s) => s.setReviewer)
  const setOwner = useMapStore((s) => s.setOwner)

  const [publishing, setPublishing] = useState(false)
  const [publishError, setPublishError] = useState<string | null>(null)
  const liveRef = useRef<HTMLDivElement>(null)

  if (!mapData) return null

  const allConflictStations = mapData.stations.filter((s) => s.status === 'conflict')
  const allReviewStations = mapData.stations.filter((s) => s.status === 'needs_review')
  const conflictStations =
    reviewer === 'All'
      ? allConflictStations
      : allConflictStations.filter((s) => ownerOf(s) === reviewer)
  const reviewStations =
    reviewer === 'All'
      ? allReviewStations
      : allReviewStations.filter((s) => ownerOf(s) === reviewer)
  const unresolvedCount = allConflictStations.filter(
    (s) => !s.conflict?.resolution || s.conflict.resolution === null,
  ).length

  async function handlePublish() {
    if (!mapData) return
    setPublishing(true)
    setPublishError(null)
    try {
      if (IS_DEMO) {
        markPublished(new Date().toISOString())
        setMode('newhire')
        if (liveRef.current) liveRef.current.textContent = 'Map published'
      } else {
        const res = await fetch('/api/publish', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(mapData),
        })
        if (res.ok) {
          const data = (await res.json()) as { published: boolean; published_at: string }
          markPublished(data.published_at)
          setMode('newhire')
          if (liveRef.current) liveRef.current.textContent = 'Map published'
        } else {
          const err = (await res.json()) as {
            detail?: { path: string; message: string }[] | string
          }
          if (Array.isArray(err.detail)) {
            setPublishError(err.detail.map((d) => d.message).join('; '))
          } else if (typeof err.detail === 'string') {
            setPublishError(err.detail)
          } else {
            setPublishError(`Error ${res.status}`)
          }
        }
      }
    } catch (e) {
      setPublishError(e instanceof Error ? e.message : 'Network error')
    } finally {
      setPublishing(false)
    }
  }

  return (
    <div className="rise" style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      {/* Aria-live for publish announcement */}
      <div
        ref={liveRef}
        aria-live="polite"
        style={{ position: 'absolute', left: -9999, width: 1, height: 1 }}
      />

      {/* Sample data banner */}
      {isSampleData && <SampleBanner reason={sampleReason} />}

      {/* Title */}
      <div>
        <h2
          style={{
            fontFamily: 'var(--font-family)',
            fontSize: 'var(--font-size-display)',
            fontWeight: 'var(--font-weight-display)',
            color: 'var(--color-ink)',
            margin: '0 0 6px',
          }}
        >
          Review the route
        </h2>
        <p
          style={{
            fontFamily: 'var(--font-family)',
            fontSize: 'var(--font-size-body)',
            color: 'var(--color-ink-secondary)',
            margin: 0,
          }}
        >
          The AI proposed this route from your documents. Check what it flagged, then publish.
        </p>
      </div>

      {/* Share link + InsightsCard — shown after publishing */}
      {publishedAt && (
        <>
          {!IS_DEMO && (
            <p
              style={{
                fontFamily: 'var(--font-family)',
                fontSize: 'var(--font-size-caption)',
                color: 'var(--color-ink-secondary)',
                margin: 0,
              }}
            >
              New hires open <code>{`${location.origin}${location.pathname}?newhire`}</code>
            </p>
          )}
          <InsightsCard />
        </>
      )}

      {/* Reviewing-as control */}
      <fieldset className="reviewer">
        <legend>Reviewing as</legend>
        {(['All', ...OWNERS] as ('All' | Owner)[]).map((v) => (
          <label key={v}>
            <input
              type="radio"
              name="reviewer"
              value={v}
              checked={reviewer === v}
              onChange={() => setReviewer(v)}
            />
            {v === 'All' ? 'All' : OWNER_LABEL[v]}
          </label>
        ))}
      </fieldset>
      {reviewer !== 'All' && (
        <p
          style={{
            fontFamily: 'var(--font-family)',
            fontSize: 'var(--font-size-caption)',
            color: 'var(--color-ink-secondary)',
            margin: 0,
          }}
        >
          {mapData.stations.filter((s) => ownerOf(s) === reviewer).length} of{' '}
          {mapData.stations.length} steps are yours. The others are dimmed on the map.
        </p>
      )}

      {/* Summary counts */}
      <p
        style={{
          fontFamily: 'var(--font-family)',
          fontSize: 'var(--font-size-body)',
          fontVariantNumeric: 'tabular-nums',
          color: 'var(--color-ink)',
          margin: 0,
        }}
      >
        {mapData.stations.length} stations · {allConflictStations.length} conflicts ·{' '}
        {allReviewStations.length} to check
      </p>

      {/* What the AI did in this run */}
      <AiWorkCard />

      {/* Extraction quality card */}
      <EvalCard evalSummary={evalSummary} isSampleData={isSampleData} />

      {/* Conflicts section */}
      {conflictStations.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <h3
            style={{
              fontFamily: 'var(--font-family)',
              fontSize: 'var(--font-size-title)',
              fontWeight: 700,
              color: 'var(--color-ink)',
              margin: 0,
            }}
          >
            Conflicts
          </h3>
          {conflictStations.map((station) => {
            const conflict = station.conflict!
            const resolved = conflict.resolution !== null
            return (
              <div
                key={station.id}
                style={{
                  border: '1.5px solid var(--color-muted-border)',
                  borderRadius: 'var(--rounded-lg)',
                  padding: '14px 16px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 10,
                }}
              >
                {/* Card header */}
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <span
                    style={{
                      fontFamily: 'var(--font-family)',
                      fontSize: 'var(--font-size-body)',
                      fontWeight: 700,
                      color: 'var(--color-ink)',
                    }}
                  >
                    {station.name}
                  </span>
                  {resolved && (
                    <span
                      style={{
                        background: 'var(--color-ink)',
                        color: 'var(--color-ink-on-dark)',
                        fontSize: 'var(--font-size-micro)',
                        fontWeight: 700,
                        padding: '2px 8px',
                        borderRadius: 'var(--rounded-pill)',
                        whiteSpace: 'nowrap',
                      }}
                    >
                      Resolved
                    </span>
                  )}
                </div>

                {/* AI summary */}
                <p
                  style={{
                    fontFamily: 'var(--font-family)',
                    fontSize: 'var(--font-size-caption)',
                    color: 'var(--color-ink-secondary)',
                    margin: 0,
                  }}
                >
                  {conflict.summary}
                </p>

                {/* Side-by-side A / B columns */}
                {/* minmax(0, 1fr): a long word (a URL or file name) must wrap, not widen its side */}
                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1fr)',
                    gap: 10,
                    overflowWrap: 'anywhere',
                  }}
                >
                  {(['a', 'b'] as const).map((side) => {
                    const src = conflict[side]
                    return (
                      <div
                        key={side}
                        style={{
                          border: '1px solid var(--color-rule-tan)',
                          borderRadius: 'var(--rounded-sm)',
                          padding: '8px 10px',
                          display: 'flex',
                          flexDirection: 'column',
                          gap: 4,
                        }}
                      >
                        <span
                          style={{
                            fontFamily: 'var(--font-family)',
                            fontSize: 'var(--font-size-micro)',
                            fontWeight: 700,
                            color: 'var(--color-ink)',
                          }}
                        >
                          {side.toUpperCase()}
                        </span>
                        <span
                          style={{
                            fontFamily: 'var(--font-family)',
                            fontSize: 'var(--font-size-caption)',
                            color: 'var(--color-ink)',
                          }}
                        >
                          {src.doc}
                        </span>
                        <span
                          style={{
                            fontFamily: 'var(--font-family)',
                            fontSize: 'var(--font-size-caption)',
                            color: 'var(--color-ink-secondary)',
                            fontVariantNumeric: 'tabular-nums',
                          }}
                        >
                          page {src.page} ·{' '}
                          <a
                            className="source-link"
                            href={originalHref(src.doc, src.page)}
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            View original
                          </a>
                        </span>
                        <span
                          style={{
                            fontFamily: 'var(--font-family)',
                            fontSize: 'var(--font-size-caption)',
                            color: 'var(--color-ink-secondary)',
                          }}
                        >
                          &ldquo;{src.quote}&rdquo;
                        </span>
                      </div>
                    )
                  })}
                </div>

                {/* Resolution radio group */}
                <fieldset style={{ border: 'none', padding: 0, margin: 0 }}>
                  <legend
                    style={{
                      fontFamily: 'var(--font-family)',
                      fontSize: 'var(--font-size-caption)',
                      fontWeight: 700,
                      color: 'var(--color-ink)',
                      marginBottom: 6,
                    }}
                  >
                    {station.name}
                  </legend>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                    {(
                      [
                        { value: 'a', label: `Use A (${conflict.a.doc})` },
                        { value: 'b', label: `Use B (${conflict.b.doc})` },
                        { value: 'ask_hr', label: 'Ask HR' },
                      ] as { value: 'a' | 'b' | 'ask_hr'; label: string }[]
                    ).map(({ value, label }) => (
                      <label
                        key={value}
                        style={{
                          fontFamily: 'var(--font-family)',
                          fontSize: 'var(--font-size-caption)',
                          color: 'var(--color-ink)',
                          display: 'flex',
                          alignItems: 'center',
                          gap: 6,
                          cursor: 'pointer',
                        }}
                      >
                        <input
                          type="radio"
                          name={`conflict-${station.id}`}
                          value={value}
                          checked={conflict.resolution === value}
                          onChange={() => resolveConflict(station.id, value)}
                          style={{ accentColor: 'var(--color-ink)' }}
                        />
                        {label}
                      </label>
                    ))}
                  </div>
                </fieldset>
              </div>
            )
          })}
        </div>
      )}

      {/* To-check section */}
      {reviewStations.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <h3
            style={{
              fontFamily: 'var(--font-family)',
              fontSize: 'var(--font-size-title)',
              fontWeight: 700,
              color: 'var(--color-ink)',
              margin: 0,
            }}
          >
            To check
          </h3>
          {reviewStations.map((station) => {
            const firstSrc = station.sources[0] ?? null
            return (
              <div
                key={station.id}
                style={{
                  border: '1.5px solid var(--color-muted-border)',
                  borderRadius: 'var(--rounded-lg)',
                  padding: '14px 16px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 8,
                }}
              >
                {/* Rename input */}
                <input
                  type="text"
                  defaultValue={station.name}
                  maxLength={60}
                  aria-label={`Rename station ${station.name}`}
                  onBlur={(e) => {
                    const val = e.currentTarget.value.trim()
                    if (val) renameStation(station.id, val)
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.currentTarget.blur()
                    }
                  }}
                  style={{
                    fontFamily: 'var(--font-family)',
                    fontSize: 'var(--font-size-body)',
                    fontWeight: 700,
                    color: 'var(--color-ink)',
                    border: '1px solid var(--color-rule-tan)',
                    borderRadius: 'var(--rounded-sm)',
                    padding: '4px 8px',
                    background: 'var(--color-paper-white)',
                    width: '100%',
                    boxSizing: 'border-box',
                  }}
                />

                {/* Review reason */}
                {station.review_reason && (
                  <p
                    style={{
                      fontFamily: 'var(--font-family)',
                      fontSize: 'var(--font-size-caption)',
                      color: 'var(--color-ink-secondary)',
                      margin: 0,
                    }}
                  >
                    {station.review_reason}
                  </p>
                )}

                {/* First source */}
                {firstSrc && (
                  <div>
                    <div
                      style={{
                        fontFamily: 'var(--font-family)',
                        fontSize: 'var(--font-size-caption)',
                        color: 'var(--color-ink)',
                        fontVariantNumeric: 'tabular-nums',
                      }}
                    >
                      {firstSrc.doc} · page {firstSrc.page} ·{' '}
                      <a
                        className="source-link"
                        href={originalHref(firstSrc.doc, firstSrc.page)}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        View original
                      </a>
                      {firstSrc.match !== null ? ` · ${firstSrc.match}%` : ''}
                    </div>
                    <div
                      style={{
                        fontFamily: 'var(--font-family)',
                        fontSize: 'var(--font-size-caption)',
                        color: 'var(--color-ink-secondary)',
                      }}
                    >
                      &ldquo;{firstSrc.quote}&rdquo;
                    </div>
                  </div>
                )}

                {/* Approve button */}
                <button
                  onClick={() => approveStation(station.id)}
                  style={{
                    alignSelf: 'flex-start',
                    background: 'transparent',
                    color: 'var(--color-ink)',
                    border: '1.5px solid var(--color-ink)',
                    borderRadius: 'var(--rounded-sm)',
                    padding: '4px 14px',
                    fontFamily: 'var(--font-family)',
                    fontSize: 'var(--font-size-caption)',
                    fontWeight: 700,
                    cursor: 'pointer',
                  }}
                >
                  Looks right
                </button>
              </div>
            )
          })}
        </div>
      )}

      {/* Who owns each step */}
      <details className="owners">
        <summary>Who owns each step</summary>
        <p
          style={{
            fontFamily: 'var(--font-family)',
            fontSize: 'var(--font-size-caption)',
            color: 'var(--color-ink-secondary)',
            margin: '6px 0 0',
          }}
        >
          {mapData.stations.some((s) => s.owner)
            ? 'IBM Granite suggested an owner for each step from the documents. Change any of them.'
            : 'Owners follow each line until the AI assigns them.'}
        </p>
        {mapData.stations
          .filter((s) => reviewer === 'All' || ownerOf(s) === reviewer)
          .map((s) => (
            <div key={s.id} className="owners-row">
              <span
                style={{
                  fontFamily: 'var(--font-family)',
                  fontSize: 'var(--font-size-caption)',
                  color: 'var(--color-ink)',
                }}
              >
                {s.name}
              </span>
              <select
                aria-label={`Owner of ${s.name}`}
                value={ownerOf(s)}
                onChange={(e) => setOwner(s.id, e.currentTarget.value as Owner)}
                style={{ font: 'inherit' }}
              >
                {OWNERS.map((o) => (
                  <option key={o} value={o}>
                    {OWNER_LABEL[o]}
                  </option>
                ))}
              </select>
            </div>
          ))}
      </details>

      {/* Dropped stations */}
      {dropped.length > 0 && (
        <details>
          <summary
            style={{
              fontFamily: 'var(--font-family)',
              fontSize: 'var(--font-size-caption)',
              color: 'var(--color-ink-secondary)',
              cursor: 'pointer',
            }}
          >
            {dropped.length} more task{dropped.length !== 1 ? 's' : ''} were found but not placed on
            the map (20-station limit)
          </summary>
          <ul
            style={{
              fontFamily: 'var(--font-family)',
              fontSize: 'var(--font-size-caption)',
              color: 'var(--color-ink-secondary)',
              margin: '6px 0 0',
              paddingLeft: 20,
            }}
          >
            {dropped.map((name, i) => (
              <li key={i}>{name}</li>
            ))}
          </ul>
        </details>
      )}

      {/* Unresolved warning */}
      {unresolvedCount > 0 && (
        <p
          style={{
            fontFamily: 'var(--font-family)',
            fontSize: 'var(--font-size-caption)',
            color: 'var(--color-ink-secondary)',
            margin: 0,
          }}
        >
          {unresolvedCount} conflict{unresolvedCount !== 1 ? 's' : ''} unresolved. New hires will
          see &ldquo;Confirm with HR&rdquo; on them.
        </p>
      )}

      {/* Publish error */}
      {publishError && (
        <p
          role="alert"
          style={{
            fontFamily: 'var(--font-family)',
            fontSize: 'var(--font-size-caption)',
            color: 'var(--color-ink)',
            margin: 0,
          }}
        >
          {publishError}
        </p>
      )}

      {/* Publish button */}
      <button
        onClick={handlePublish}
        disabled={publishing}
        style={{
          height: 52,
          width: '100%',
          borderRadius: 'var(--rounded-lg)',
          border: 'none',
          background: publishing ? 'var(--color-disabled-fill)' : 'var(--color-ink)',
          color: publishing ? 'var(--color-disabled-text)' : 'var(--color-ink-on-dark)',
          fontFamily: 'var(--font-family)',
          fontSize: 'var(--font-size-body)',
          fontWeight: 700,
          cursor: publishing ? 'default' : 'pointer',
        }}
      >
        {publishing ? 'Publishing…' : 'Publish map'}
      </button>
    </div>
  )
}

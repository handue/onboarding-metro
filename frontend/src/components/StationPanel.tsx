/**
 * StationPanel — the timetable board for one station (new-hire view).
 * Title, state badge, line chips, stop number, next stop, HR notes, task checklist,
 * the source documents with their measured match, and the completion action.
 */

import { useEffect, useRef, useState, type CSSProperties } from 'react'
import type { MapStation } from '../types/map'
import { originalHref } from '../lib/docLinks'
import { OWNER_LABEL, ownerOf } from '../lib/owners'

const LINE_LABELS: Record<string, string> = {
  tools: 'Tools',
  people: 'People',
  policies: 'Policies',
}

export interface StationPanelProps {
  station: MapStation
  stopIndex: number
  stopCount: number
  isDone: boolean
  isCurrent: boolean
  checked: boolean[]
  onToggle: (i: number) => void
  onComplete: () => void
  /** Name of the stop after this one on the route (current station only). */
  nextName?: string | null
  /** Name of the current station, shown when this station is still locked. */
  currentName?: string | null
  onGoToCurrent?: () => void
  /** This line's next stop, waiting for its day to open. */
  opensOnDay?: number | null
  /** Past its day and not done. */
  isLate?: boolean
  /** The stop named in currentName is itself waiting for this day to open. */
  blockerOpensDay?: number | null
  /** Text of the button that runs onGoToCurrent. */
  goToLabel?: string
}

function PdfIcon() {
  return (
    <svg viewBox="0 0 13 16" aria-hidden="true" focusable="false">
      <path
        d="M1.5 1h6.5l3.5 3.5V15h-10z M8 1v3.5h3.5"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export default function StationPanel({
  station,
  stopIndex,
  stopCount,
  isDone,
  isCurrent,
  checked,
  onToggle,
  onComplete,
  nextName = null,
  currentName = null,
  onGoToCurrent,
  opensOnDay = null,
  isLate = false,
  blockerOpensDay = null,
  goToLabel = 'Go to current station',
}: StationPanelProps) {
  const titleRef = useRef<HTMLHeadingElement>(null)
  const [announcement, setAnnouncement] = useState('')

  useEffect(() => {
    titleRef.current?.focus({ preventScroll: true })
  }, [station.id])

  const total = station.tasks.length
  const count = checked.filter(Boolean).length
  const allChecked = total > 0 && count === total
  const locked = !isDone && !isCurrent
  const status = isDone ? 'done' : isCurrent ? 'current' : 'todo'
  const statusLabel =
    opensOnDay !== null && !isDone
      ? `Opens Day ${opensOnDay}`
      : { done: 'Complete', current: 'Up next', todo: 'Not started' }[status]

  function handleComplete() {
    onComplete()
    setAnnouncement(
      nextName ? `${station.name} complete. Up next: ${nextName}.` : `${station.name} complete.`,
    )
  }

  const conflict = station.status === 'conflict' ? station.conflict : null
  const res = conflict?.resolution ?? null
  const chosen = conflict ? (res === 'a' ? conflict.a : res === 'b' ? conflict.b : null) : null

  return (
    <div className="rise" key={station.id}>
      <div className="panel-head">
        <h2 ref={titleRef} className="panel-title" tabIndex={-1}>
          {station.name}
        </h2>
        <div className="panel-meta">
          <span className={`badge badge-${status}`}>{statusLabel}</span>
          {isLate && <span className="badge badge-late">Late · due Day {station.day}</span>}
          <span className="badge badge-owner">Owner: {OWNER_LABEL[ownerOf(station)]}</span>
          <ul className="chips" aria-label="Lines serving this station">
            {station.lines.map((l) => (
              <li key={l} className="chip" style={{ '--c': `var(--${l})` } as CSSProperties}>
                {LINE_LABELS[l] ?? l}
              </li>
            ))}
          </ul>
          <span>
            Stop <span className="num">{stopIndex}</span> of{' '}
            <span className="num">{stopCount}</span>
          </span>
        </div>
        {isCurrent && (
          <p className="next-stop">
            {nextName ? (
              <>
                After this: <strong>{nextName}</strong>
              </>
            ) : (
              'This is the last stop on your route.'
            )}
          </p>
        )}
        {station.lines.length > 1 && (
          <p className="xfer-note">
            Interchange between {station.lines.map((l) => LINE_LABELS[l] ?? l).join(' and ')}: the
            same task appears in more than one document.
          </p>
        )}
        {station.status === 'needs_review' && station.review_reason && (
          <p className="note-box">
            <strong>Needs review:</strong> {station.review_reason}
          </p>
        )}
        {conflict && (
          <div className="note-box">
            <p style={{ margin: 0 }}>
              {chosen ? (
                <span className="badge badge-done">
                  HR confirmed: {chosen.doc} p.{chosen.page}
                </span>
              ) : (
                <span className="badge badge-current">Confirm with HR</span>
              )}
            </p>
            {chosen ? (
              <p style={{ margin: '8px 0 0' }}>&ldquo;{chosen.quote}&rdquo;</p>
            ) : (
              <>
                <p style={{ margin: '8px 0 0' }}>{conflict.summary}</p>
                <p style={{ margin: '6px 0 0', color: 'var(--ink-2)' }}>
                  {conflict.a.doc} p.{conflict.a.page}: &ldquo;{conflict.a.quote}&rdquo;
                </p>
                <p style={{ margin: '4px 0 0', color: 'var(--ink-2)' }}>
                  {conflict.b.doc} p.{conflict.b.page}: &ldquo;{conflict.b.quote}&rdquo;
                </p>
              </>
            )}
          </div>
        )}
      </div>

      <fieldset className="tasks-set">
        <legend>Tasks for this station</legend>
        <ul className="tasks">
          {station.tasks.map((task, i) => {
            const id = `task-${station.id}-${i}`
            return (
              <li key={id} className={`task${checked[i] || isDone ? ' is-checked' : ''}`}>
                <input
                  type="checkbox"
                  id={id}
                  checked={isDone || Boolean(checked[i])}
                  disabled={isDone || locked}
                  onChange={() => onToggle(i)}
                />
                <label htmlFor={id}>{task}</label>
              </li>
            )
          })}
        </ul>
      </fieldset>

      <p className="sources-title">Where this comes from</p>
      <ul className="sources">
        {station.sources.map((src, i) => (
          <li key={`${src.doc}-${src.page}-${i}`} className="source">
            <PdfIcon />
            <span>
              <span className="source-file">{src.doc}</span>{' '}
              <span className="source-meta">
                p. <span className="num">{src.page}</span> ·{' '}
                {src.match === null ? (
                  'match not computed'
                ) : (
                  <>
                    <span className="num">{Math.round(src.match)}</span>% match
                  </>
                )}
              </span>{' '}
              ·{' '}
              <a
                className="source-link"
                href={originalHref(src.doc, src.page)}
                target="_blank"
                rel="noopener noreferrer"
              >
                View original
              </a>
            </span>
            <span className="source-quote" title={src.quote}>
              &ldquo;{src.quote}&rdquo;
            </span>
          </li>
        ))}
      </ul>

      <div className="panel-foot">
        {isCurrent && (
          <>
            <button
              type="button"
              className="btn btn-primary btn-wide"
              disabled={!allChecked}
              aria-describedby={`hint-${station.id}`}
              onClick={handleComplete}
            >
              Mark station complete
            </button>
            <p className="hint" id={`hint-${station.id}`} role="status">
              {allChecked ? (
                'All tasks are checked. You can finish this station.'
              ) : (
                <>
                  Check all tasks to continue. <span className="num">{count}</span> of{' '}
                  <span className="num">{total}</span> checked.
                </>
              )}
            </p>
          </>
        )}
        {isDone && (
          <p className="status-note is-done">
            <svg aria-hidden="true" viewBox="0 0 20 20">
              <path
                d="M4 10.5l4 4 8-9"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.4"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            Station complete
          </p>
        )}
        {locked && (
          <>
            <p className="status-note">
              {opensOnDay !== null ? (
                <span>
                  Opens on <strong>Day {opensOnDay}</strong>, or sooner once every earlier stop is
                  done.
                </span>
              ) : currentName && blockerOpensDay !== null ? (
                <span>
                  Comes after <strong>{currentName}</strong>, which opens on{' '}
                  <strong>Day {blockerOpensDay}</strong>.
                </span>
              ) : currentName ? (
                <span>
                  Finish <strong>{currentName}</strong> first to unlock this station.
                </span>
              ) : (
                'Finish the earlier stops on this line first.'
              )}
            </p>
            {onGoToCurrent && (
              <button type="button" className="btn btn-secondary btn-wide" onClick={onGoToCurrent}>
                {goToLabel}
              </button>
            )}
          </>
        )}
      </div>

      <div aria-live="polite" className="sr-only" style={{ position: 'absolute', left: -9999 }}>
        {announcement}
      </div>
    </div>
  )
}

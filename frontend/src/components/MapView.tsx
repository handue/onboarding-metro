/**
 * MapView — the map screen: board, review dock and new-hire panel.
 *
 * Renders:
 * - Three solid rails on the board (Tools, People, Policies)
 * - "Sample data" banner in the dock when isSampleData is true
 * - StationPanel for the selected station in the dock
 */

import { useEffect, useMemo, useRef, useState } from 'react'
import { useMapStore } from '../store/mapStore'
import { useAskStore } from '../store/askStore'
import { useProgressStore } from '../store/progressStore'
import MapBoard from './MapBoard'
import StationPanel from './StationPanel'
import ReviewDock from './ReviewDock'
import AskPanel from './AskPanel'
import TrainBuddy from './TrainBuddy'
import RolePicker from './RolePicker'
import { computeLayout } from '../layout/computeLayout'
import { LINE_ORDER, computeMetroLayout, placedLines } from '../layout/metroLayout'
import { calendarDay, isLate, isValidISO, openDay, todayISO } from '../lib/schedule'
import { buildIcs, downloadIcs, utcStamp } from '../lib/calendar'
import type { LineId, MapStation, Role } from '../types/map'
import { ownerOf } from '../lib/owners'
import { IS_DEMO } from '../lib/demo'
import { buildReport, sendProgress } from '../lib/progressSync'

const BUBBLE_MS = 8000

const NO_CURRENT: Partial<Record<LineId, string>> = {}

/** Pure helper: returns ids of stations on the given role's route */
export function onRouteIds(stations: MapStation[], role: Role): Set<string> {
  if (role === 'All') return new Set(stations.map((s) => s.id))
  return new Set(
    stations.filter((s) => s.roles.includes(role) || s.roles.includes('All')).map((s) => s.id),
  )
}

/** Whether a station is a stop on a line. Defaults to its data; the map passes what is drawn. */
export type OnLine = (s: MapStation, line: LineId) => boolean
const byData: OnLine = (s, line) => s.lines.includes(line)

/**
 * One next stop per line: the first not-done station on each line, in route (day) order.
 * Each line has its own train, so the three lines run in parallel.
 */
export function currentByLine(
  routeOrder: MapStation[],
  done: ReadonlySet<string>,
  onLine: OnLine = byData,
): Partial<Record<LineId, string>> {
  const out: Partial<Record<LineId, string>> = {}
  for (const line of LINE_ORDER) {
    const st = routeOrder.find((s) => onLine(s, line) && !done.has(s.id))
    if (st) out[line] = st.id
  }
  return out
}

/** Of the lines' next stops, the one that comes first in route order (earliest day). */
export function mostUrgent(
  routeOrder: MapStation[],
  current: Partial<Record<LineId, string>>,
): string | null {
  const ids = new Set(Object.values(current))
  return routeOrder.find((s) => ids.has(s.id))?.id ?? null
}

/**
 * The line the panel follows for a station: a line whose next stop it is (its own line first),
 * else its own line if drawn there, else the first line it is drawn on.
 */
export function panelLine(
  s: MapStation,
  current: Partial<Record<LineId, string>>,
  onLine: OnLine = byData,
): LineId {
  const nextOn = LINE_ORDER.filter((l) => current[l] === s.id)
  if (nextOn.includes(s.line)) return s.line
  if (nextOn.length) return nextOn[0]
  if (onLine(s, s.line)) return s.line
  return LINE_ORDER.find((l) => onLine(s, l)) ?? s.line
}

/**
 * Each line's next stop, and which of them are open: a stop opens when its day is reached
 * (the earliest unfinished day, or today's onboarding day if that is later).
 */
export function nextStops(
  routeOrder: MapStation[],
  done: ReadonlySet<string>,
  calDay: number,
  onLine: OnLine = byData,
): { all: Partial<Record<LineId, string>>; open: Partial<Record<LineId, string>>; day: number } {
  const all = currentByLine(routeOrder, done, onLine)
  const day = openDay(routeOrder, done, calDay)
  const dayOf = new Map(routeOrder.map((s) => [s.id, s.day]))
  const open: Partial<Record<LineId, string>> = {}
  for (const l of LINE_ORDER) {
    const id = all[l]
    if (id && (dayOf.get(id) ?? Infinity) <= day) open[l] = id
  }
  return { all, open, day }
}

export default function MapView() {
  const view = useMapStore((s) => s.view)
  const mode = useMapStore((s) => s.mode)
  const mapData = useMapStore((s) => s.mapData)
  const isSampleData = useMapStore((s) => s.isSampleData)
  const sampleReason = useMapStore((s) => s.sampleReason)
  const publishedAt = useMapStore((s) => s.publishedAt)
  const role = useMapStore((s) => s.role)
  const setRole = useMapStore((s) => s.setRole)

  const done = useProgressStore((s) => s.done)
  const checked = useProgressStore((s) => s.checked)
  const syncMap = useProgressStore((s) => s.syncMap)
  const toggleTask = useProgressStore((s) => s.toggleTask)
  const completeStation = useProgressStore((s) => s.completeStation)
  const startDate = useProgressStore((s) => s.startDate)
  const setStartDate = useProgressStore((s) => s.setStartDate)
  const hireId = useProgressStore((s) => s.hireId)
  const hireName = useProgressStore((s) => s.hireName)
  const setHireName = useProgressStore((s) => s.setHireName)

  // The onboarding calendar: a first visit starts today.
  // Today's date, kept fresh at midnight and when the tab comes back (a laptop waking up).
  const [today, setToday] = useState(todayISO)
  useEffect(() => {
    const refresh = () => setToday(todayISO())
    const now = new Date()
    const midnight = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1, 0, 0, 5)
    const timer = setTimeout(refresh, midnight.getTime() - now.getTime())
    document.addEventListener('visibilitychange', refresh)
    window.addEventListener('focus', refresh)
    return () => {
      clearTimeout(timer)
      document.removeEventListener('visibilitychange', refresh)
      window.removeEventListener('focus', refresh)
    }
  }, [today])
  useEffect(() => {
    if (mode === 'newhire' && !startDate) setStartDate(today)
  }, [mode, startDate, setStartDate, today])
  const start = startDate && isValidISO(startDate) ? startDate : today
  const calDay = useMemo(() => calendarDay(start, today), [start, today])

  // The date field keeps its own draft while typing; only a complete, plausible date is saved.
  const [draftDate, setDraftDate] = useState(start)
  useEffect(() => setDraftDate(start), [start])

  // Sync map key when mapData changes
  useEffect(() => {
    if (mapData) syncMap(mapData)
  }, [mapData, syncMap])

  // All stations sorted by layout column
  const allRouteOrder = useMemo(() => {
    if (!mapData) return []
    const layout = computeLayout(mapData, { width: 1000, height: 680 })
    const colMap = new Map(layout.stations.map((s) => [s.id, s.column]))
    return [...mapData.stations].sort((a, b) => (colMap.get(a.id) ?? 0) - (colMap.get(b.id) ?? 0))
  }, [mapData])

  // On-route set for new-hire role filter
  const onRouteSet = useMemo(() => {
    if (!mapData || mode !== 'newhire') return null
    return onRouteIds(mapData.stations, role)
  }, [mapData, mode, role])

  // routeOrder: in newhire mode, only on-route stations
  const routeOrder = useMemo(() => {
    if (onRouteSet === null) return allRouteOrder
    return allRouteOrder.filter((s) => onRouteSet.has(s.id))
  }, [allRouteOrder, onRouteSet])

  // dimmedIds: stations off route (newhire mode only); or off-owner stations in admin mode
  const reviewer = useMapStore((s) => s.reviewer)
  const dimmedIds = useMemo(() => {
    if (!mapData) return undefined
    if (mode === 'newhire' && onRouteSet !== null) {
      return new Set(mapData.stations.filter((s) => !onRouteSet.has(s.id)).map((s) => s.id))
    }
    if (mode === 'admin' && reviewer !== 'All') {
      return new Set(mapData.stations.filter((s) => ownerOf(s) !== reviewer).map((s) => s.id))
    }
    return undefined
  }, [mapData, mode, onRouteSet, reviewer])

  const doneSet = useMemo(() => new Set(done), [done])

  // A station is a stop on the lines it is drawn on (an interchange off a crossing sits on one).
  const onLine = useMemo<OnLine>(() => {
    if (!mapData) return byData
    const placed = placedLines(computeMetroLayout(mapData.stations))
    return (s, line) => placed.get(s.id)?.includes(line) ?? s.lines.includes(line)
  }, [mapData])

  // One next stop (and train) per line. A stop whose day has not opened waits; the panel opens
  // on the most urgent open stop. Stops past their day and not done are late.
  const stops = useMemo(
    () => nextStops(routeOrder, doneSet, calDay, onLine),
    [routeOrder, doneSet, calDay, onLine],
  )
  const currentIds = stops.open
  const currentId = useMemo(() => mostUrgent(routeOrder, currentIds), [routeOrder, currentIds])
  const currentSet = useMemo(() => new Set(Object.values(currentIds)), [currentIds])
  const waitingIds = useMemo(
    () => new Set(Object.values(stops.all).filter((id) => id && !currentSet.has(id)) as string[]),
    [stops, currentSet],
  )
  const lateIds = useMemo(
    () => new Set(routeOrder.filter((s) => isLate(s, doneSet, calDay)).map((s) => s.id)),
    [routeOrder, doneSet, calDay],
  )

  // Progress sync effect: debounced 800ms, only when published and name is set
  useEffect(() => {
    if (IS_DEMO || !publishedAt || !hireName.trim()) return
    const timer = setTimeout(() => {
      void sendProgress(
        buildReport({
          hireId,
          name: hireName,
          role,
          start,
          calDay,
          routeIds: routeOrder.map((s) => s.id),
          done,
          late: lateIds,
        }),
      )
    }, 800)
    return () => clearTimeout(timer)
  }, [hireName, role, start, calDay, done, lateIds, publishedAt, routeOrder, hireId])

  const [selectedId, setSelectedId] = useState<string | null>(null)

  // Select current station on load and after a completion changes currentId
  useEffect(() => {
    if (currentId !== null) setSelectedId(currentId)
  }, [currentId])

  // After "Mark station complete", follow that line's train to its next stop.
  const followLine = useRef<LineId | null>(null)

  // Switching between Admin and New hire starts the dock at its top, so the role picker (or the
  // review summary) is in view instead of wherever the other view was scrolled to.
  const dockRef = useRef<HTMLElement | null>(null)
  const [askOpenFor, setAskOpenFor] = useState<typeof mode | null>(null)
  const [askMode, setAskMode] = useState(mode)
  if (askMode !== mode) {
    setAskMode(mode)
    setAskOpenFor(null)
  }
  const askOpen = askOpenFor === mode
  const askButtonRef = useRef<HTMLButtonElement | null>(null)
  useEffect(() => {
    if (dockRef.current) dockRef.current.scrollTop = 0
  }, [mode])

  useEffect(() => {
    useAskStore.getState().clear()
  }, [mapData])

  function openAsk() {
    setAskOpenFor(mode)
    setBubbleUp(false)
    if (dockRef.current) dockRef.current.scrollTop = 0
  }

  // The train pulls in and its speech bubble shows once when the dock first opens (CSS),
  // tucks away after BUBBLE_MS and stays away. Hover or keyboard focus on the
  // train brings it back (CSS). A page reload shows it once more.
  const [bubbleUp, setBubbleUp] = useState(true)
  const showAskButton = Boolean(mapData) && mode === 'newhire' && !askOpen
  useEffect(() => {
    if (!showAskButton || !bubbleUp) return
    const timer = window.setTimeout(() => setBubbleUp(false), BUBBLE_MS)
    return () => window.clearTimeout(timer)
  }, [showAskButton, bubbleUp])

  function closeAsk() {
    setAskOpenFor(null)
    requestAnimationFrame(() => {
      askButtonRef.current?.focus()
    })
  }

  useEffect(() => {
    const line = followLine.current
    if (!line) return
    followLine.current = null
    const next = currentIds[line] ?? currentId
    if (next) setSelectedId(next)
  }, [currentIds, currentId])

  // If selected station goes off-route after a role change, switch to current
  useEffect(() => {
    if (mode !== 'newhire' || !onRouteSet) return
    if (selectedId !== null && !onRouteSet.has(selectedId)) {
      setSelectedId(currentId)
    }
  }, [onRouteSet, selectedId, currentId, mode])

  const selectedStation = useMemo(
    () => routeOrder.find((s) => s.id === selectedId) ?? null,
    [routeOrder, selectedId],
  )

  const allDone = routeOrder.length > 0 && routeOrder.every((s) => doneSet.has(s.id))

  // Progress for new-hire bar
  const doneOnRoute = useMemo(
    () => routeOrder.filter((s) => doneSet.has(s.id)).length,
    [routeOrder, doneSet],
  )
  const progressPct =
    routeOrder.length > 0 ? Math.round((doneOnRoute / routeOrder.length) * 100) : 0

  if (view !== 'map') return null

  return (
    <>
      {/* Board area */}
      <div
        className="app-board"
        style={{
          background: 'var(--color-board-cream)',
          border: '2px solid var(--color-ink)',
          borderRadius: 'var(--rounded-xl)',
          padding: '20px 24px',
          boxShadow: 'var(--shadow-board-ambient)',
        }}
      >
        {mapData && (
          <MapBoard
            map={mapData}
            doneIds={doneSet}
            currentIds={mode === 'newhire' ? stops.all : NO_CURRENT}
            selectedId={selectedId}
            onSelect={setSelectedId}
            dimmedIds={dimmedIds}
            waitingIds={mode === 'newhire' ? waitingIds : undefined}
            lateIds={mode === 'newhire' ? lateIds : undefined}
          />
        )}
      </div>

      {/* Dock */}
      <aside
        aria-label="Map dock"
        ref={dockRef}
        className="app-dock"
        style={{
          background: 'var(--color-board-cream)',
          border: '2px solid var(--color-ink)',
          borderRadius: 'var(--rounded-xl)',
          padding: 30,
          boxShadow: 'var(--shadow-board-ambient)',
          gap: 'var(--spacing-lg)',
        }}
      >
        {mode === 'admin' ? (
          /* ---- Admin: ReviewDock ---- */
          <ReviewDock />
        ) : askOpen ? (
          <AskPanel onClose={closeAsk} />
        ) : (
          /* ---- New hire: existing dock contents ---- */
          <>
            {/* Name field */}
            <label className="name-field">
              Your name
              <input
                className="start-input"
                value={hireName}
                maxLength={60}
                onChange={(e) => setHireName(e.target.value)}
              />
            </label>

            {/* Role picker */}
            <RolePicker value={role} onChange={setRole} />

            {/* Onboarding calendar: start date and today's onboarding day */}
            <div className="start-row">
              <label className="start-label">
                Start date
                <input
                  type="date"
                  className="start-input"
                  value={draftDate}
                  onChange={(e) => {
                    setDraftDate(e.target.value)
                    if (isValidISO(e.target.value)) setStartDate(e.target.value)
                  }}
                  onBlur={() => setDraftDate(start)}
                />
              </label>
              <p className="start-day">
                Today is <strong>Day {calDay}</strong>
                {lateIds.size > 0 && <span className="start-late"> · {lateIds.size} late</span>}
              </p>
            </div>
            <button
              type="button"
              className="cal-btn"
              disabled={routeOrder.length === 0}
              onClick={() => downloadIcs(buildIcs(routeOrder, start, utcStamp()))}
            >
              Add to calendar
            </button>

            {/* Progress bar */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
              <p
                style={{
                  fontFamily: 'var(--font-family)',
                  fontSize: 'var(--font-size-caption)',
                  fontVariantNumeric: 'tabular-nums',
                  color: 'var(--color-ink)',
                  margin: 0,
                }}
              >
                {doneOnRoute} of {routeOrder.length} stations · {progressPct}%
              </p>
              <div
                role="progressbar"
                aria-valuenow={doneOnRoute}
                aria-valuemin={0}
                aria-valuemax={routeOrder.length}
                aria-label="Route progress"
                style={{
                  height: 12,
                  borderRadius: 6,
                  background: 'var(--color-track-tan)',
                  overflow: 'hidden',
                }}
              >
                <div
                  style={{
                    height: '100%',
                    width: `${progressPct}%`,
                    background: 'var(--color-ink)',
                    borderRadius: 6,
                    transition: 'width 0.3s',
                  }}
                />
              </div>
            </div>

            {/* Draft route note */}
            {!publishedAt && (
              <p
                style={{
                  fontFamily: 'var(--font-family)',
                  fontSize: 'var(--font-size-caption)',
                  color: 'var(--color-ink-secondary)',
                  margin: 0,
                }}
              >
                Draft route — HR has not published it yet.
              </p>
            )}

            {/* Sample data banner */}
            {isSampleData && (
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
                    fontWeight: 'var(--font-weight-micro)',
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
                {sampleReason && (
                  <span
                    style={{
                      fontFamily: 'var(--font-family)',
                      fontSize: 'var(--font-size-caption)',
                      fontWeight: 600,
                      color: 'var(--color-ink-secondary)',
                    }}
                  >
                    {sampleReason}
                  </span>
                )}
              </div>
            )}

            {/* Route complete banner */}
            {allDone && (
              <div
                style={{
                  textAlign: 'center',
                  padding: '16px 0',
                  fontFamily: 'var(--font-family)',
                  fontSize: 'var(--font-size-display)',
                  fontWeight: 'var(--font-weight-display)',
                  color: 'var(--color-ink)',
                }}
              >
                Route complete ✓
              </div>
            )}

            {/* Station panel */}
            {selectedStation && mapData && !allDone && (
              <StationPanel
                station={selectedStation}
                stopIndex={routeOrder.findIndex((s) => s.id === selectedStation.id) + 1}
                stopCount={routeOrder.length}
                isDone={doneSet.has(selectedStation.id)}
                isCurrent={currentSet.has(selectedStation.id)}
                opensOnDay={waitingIds.has(selectedStation.id) ? selectedStation.day : null}
                isLate={lateIds.has(selectedStation.id)}
                checked={
                  checked[selectedStation.id] ?? Array(selectedStation.tasks.length).fill(false)
                }
                onToggle={(i) => toggleTask(selectedStation.id, i, selectedStation.tasks.length)}
                onComplete={() => {
                  followLine.current = panelLine(selectedStation, currentIds, onLine)
                  completeStation(selectedStation.id)
                }}
                nextName={(() => {
                  // Where the panel goes after this one: this line's next stop if it is open,
                  // else the most urgent open stop; null only when nothing is left.
                  const line = panelLine(selectedStation, currentIds, onLine)
                  const after = new Set(doneSet).add(selectedStation.id)
                  const { open } = nextStops(routeOrder, after, calDay, onLine)
                  const id = open[line] ?? mostUrgent(routeOrder, open)
                  return routeOrder.find((s) => s.id === id)?.name ?? null
                })()}
                {...(() => {
                  // A waiting stop: point to today's most urgent open stop. A locked stop: name
                  // the stop it comes after on its line (that stop may itself be waiting).
                  if (waitingIds.has(selectedStation.id)) {
                    const id = currentId
                    return {
                      currentName: null,
                      goToLabel: "Go to today's next stop",
                      onGoToCurrent: id ? () => setSelectedId(id) : undefined,
                    }
                  }
                  const line = panelLine(selectedStation, currentIds, onLine)
                  const id = stops.all[line] ?? currentId
                  const st = routeOrder.find((s) => s.id === id)
                  return {
                    currentName: st?.name ?? null,
                    blockerOpensDay: id && waitingIds.has(id) ? (st?.day ?? null) : null,
                    goToLabel: st ? `Go to ${st.label || st.name}` : 'Go to current station',
                    onGoToCurrent: id ? () => setSelectedId(id) : undefined,
                  }
                })()}
              />
            )}

            {/* Fallback when no station is selected and not all done */}
            {!selectedStation && mapData && !allDone && (
              <p
                style={{
                  fontFamily: 'var(--font-family)',
                  fontSize: 'var(--font-size-body)',
                  color: 'var(--color-ink-secondary)',
                }}
              >
                Select a station on the map to see its details.
              </p>
            )}

            {/* Ask the guides bar */}
            {mapData && (
              <div className="ask-bar">
                <div className={bubbleUp ? 'ask-spot' : 'ask-spot is-tucked'}>
                  <button
                    type="button"
                    className="ask-open"
                    ref={askButtonRef}
                    aria-label="Ask the guides"
                    onClick={openAsk}
                  >
                    <span className="ask-label" aria-hidden="true">
                      Ask the guides
                    </span>
                    <TrainBuddy size={64} />
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </aside>
    </>
  )
}

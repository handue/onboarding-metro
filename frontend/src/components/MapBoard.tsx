/**
 * MapBoard — the metro diagram.
 *
 * - Ghost / processing: the three fixed lines as a dotted ghost route; each line draws in as the
 *   real pipeline advances (`draw` fractions come from backend events, never from a timer).
 * - Map: stations placed by `computeMetroLayout`, real buttons with state, labels by compass side,
 *   interchanges at line crossings, a train that rides the line to the next stop on completion.
 */

import { useEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import {
  BOARD_H,
  BOARD_W,
  LINE_NAMES,
  computeMetroLayout,
  trainRoute,
  type LinePath,
  type StationPlacement,
} from '../layout/metroLayout'
import type { LineId, MapData } from '../types/map'
import MapKey from './MapKey'

export interface MapBoardProps {
  map?: MapData | null
  doneIds?: ReadonlySet<string>
  currentId?: string | null
  selectedId?: string | null
  onSelect?: (id: string) => void
  dimmedIds?: ReadonlySet<string>
  /** How much of each line is drawn, 0..1. Defaults to fully drawn when a map is shown. */
  draw?: Partial<Record<LineId, number>>
}

const LINE_COLOR: Record<LineId, string> = {
  tools: 'var(--tools)',
  people: 'var(--people)',
  policies: 'var(--policies)',
}

const EMPTY: ReadonlySet<string> = new Set()

const pct = (v: number, of: number) => `${(v / of) * 100}%`
const clamp = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v))
const easeInOut = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2)
const reducedMotion = () =>
  typeof window !== 'undefined' &&
  typeof window.matchMedia === 'function' &&
  window.matchMedia('(prefers-reduced-motion: reduce)').matches

function buildAriaLabel(
  name: string,
  day: number,
  lineId: string,
  isInterchange: boolean,
  isDone: boolean,
  isCurrent: boolean,
  status: string,
  isOff: boolean,
): string {
  const parts: string[] = [name, `Day ${day}`, `${LINE_NAMES[lineId as LineId] ?? lineId} line`]
  if (isInterchange) parts.push('interchange')
  if (isDone) parts.push('done')
  else if (isCurrent) parts.push('current stop')
  if (status === 'needs_review') parts.push('needs review')
  else if (status === 'conflict') parts.push('conflict')
  let label = parts.join(', ')
  if (isOff) label += ', not on your route'
  return label
}

export default function MapBoard({
  map = null,
  doneIds = EMPTY,
  currentId = null,
  selectedId = null,
  onSelect,
  dimmedIds = EMPTY,
  draw,
}: MapBoardProps) {
  // The layout (line shapes included) is decided from the map's own stations; with no map yet,
  // the board shows soft idle lines that draw in as the pipeline runs.
  const fullLayout = useMemo(() => computeMetroLayout(map?.stations ?? []), [map])
  const layout = map ? fullLayout : null
  const paths = Object.fromEntries(fullLayout.lines.map((l) => [l.lineId, l])) as Record<
    LineId,
    LinePath
  >
  const byId = useMemo(() => new Map(map?.stations.map((s) => [s.id, s]) ?? []), [map])
  const placeById = useMemo(
    () => new Map<string, StationPlacement>(layout?.stations.map((p) => [p.id, p]) ?? []),
    [layout],
  )

  // On a new map the lines draw in first, then the stations pop in along them.
  const [drawnIn, setDrawnIn] = useState(!map)
  useEffect(() => {
    if (!map?.meta?.generated_at) return
    if (reducedMotion()) {
      setDrawnIn(true)
      return
    }
    setDrawnIn(false)
    const raf = requestAnimationFrame(() => requestAnimationFrame(() => setDrawnIn(true)))
    return () => cancelAnimationFrame(raf)
  }, [map?.meta?.generated_at])
  const full = map ? (drawnIn ? 1 : 0) : 0
  const fractions: Record<LineId, number> = {
    tools: draw?.tools ?? full,
    people: draw?.people ?? full,
    policies: draw?.policies ?? full,
  }

  // Lines that carry no station on the current route are drawn quieter.
  const activeLines = useMemo(() => {
    if (!map || dimmedIds.size === 0) return null
    const set = new Set<LineId>()
    for (const s of map.stations)
      if (!dimmedIds.has(s.id)) s.lines.forEach((l) => set.add(l as LineId))
    return set
  }, [map, dimmedIds])

  /* ---------------------------------------------------- entrance animation */
  const mapKey = map?.meta?.generated_at ?? null
  const [entering, setEntering] = useState(false)
  useEffect(() => {
    if (!mapKey) return
    setEntering(true)
    const t = setTimeout(() => setEntering(false), reducedMotion() ? 0 : 2200)
    return () => clearTimeout(t)
  }, [mapKey])

  /* ---------------------------------------------------- stamp + train ride */
  const prevDone = useRef<ReadonlySet<string>>(doneIds)
  const prevCurrent = useRef<string | null>(currentId)
  const [justDone, setJustDone] = useState<string | null>(null)
  const trainRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    const newly = [...doneIds].find((id) => !prevDone.current.has(id)) ?? null
    const from = prevCurrent.current
    prevDone.current = doneIds
    prevCurrent.current = currentId
    if (!newly) return

    setJustDone(newly)
    const stampTimer = setTimeout(() => setJustDone(null), 900)

    const a = from ? placeById.get(from) : undefined
    const b = currentId ? placeById.get(currentId) : undefined
    const train = trainRef.current
    let raf = 0
    if (a && b && train && from === newly) {
      const pts = trainRoute(fullLayout, a, b)
      const total = pts.reduce(
        (sum, p, i) => (i ? sum + Math.hypot(p.x - pts[i - 1].x, p.y - pts[i - 1].y) : 0),
        0,
      )
      const place = (u: number) => {
        const p = pts[Math.min(pts.length - 1, Math.round(u * (pts.length - 1)))]
        train.style.left = pct(p.x, BOARD_W)
        train.style.top = pct(p.y, BOARD_H)
        train.style.setProperty('--rot', `${p.angle}deg`)
      }
      place(0)
      train.classList.add('is-on')
      const duration = reducedMotion() ? 300 : clamp(total / 380, 0.9, 2.6) * 1000
      const t0 = performance.now()
      const frame = (now: number) => {
        const t = clamp((now - t0) / duration, 0, 1)
        place(reducedMotion() ? 1 : easeInOut(t))
        if (t < 1) raf = requestAnimationFrame(frame)
        else train.classList.remove('is-on')
      }
      raf = requestAnimationFrame(frame)
    }
    return () => {
      clearTimeout(stampTimer)
      cancelAnimationFrame(raf)
    }
  }, [doneIds, currentId, placeById, fullLayout])

  return (
    <div style={{ display: 'flex', flexDirection: 'column' }}>
      <div className={`board-canvas${entering ? ' is-entering' : ''}`}>
        <svg
          className="routes"
          viewBox={`0 0 ${BOARD_W} ${BOARD_H}`}
          aria-hidden="true"
          focusable="false"
        >
          {(Object.keys(paths) as LineId[]).map((id) => (
            <path key={`ghost-${id}`} className="route-ghost" d={paths[id].d} />
          ))}
          {(Object.keys(paths) as LineId[]).map((id) => {
            const len = paths[id].length
            const f = clamp(fractions[id], 0, 1)
            return (
              <path
                key={`route-${id}`}
                className={`route${activeLines && !activeLines.has(id) ? ' is-dim' : ''}`}
                d={paths[id].d}
                stroke={LINE_COLOR[id]}
                style={{
                  strokeDasharray: `${len} ${len * 2}`,
                  strokeDashoffset: len * (1 - f),
                  visibility: f <= 0.002 ? 'hidden' : 'visible',
                }}
              />
            )
          })}
        </svg>

        {fullLayout.lines.map((l) => (
          <span
            key={`tag-${l.lineId}`}
            className="line-tag"
            aria-hidden="true"
            style={
              {
                left: pct(l.tag.x, BOARD_W),
                top: pct(l.tag.y, BOARD_H),
                '--c': LINE_COLOR[l.lineId],
              } as CSSProperties
            }
          >
            {LINE_NAMES[l.lineId]}
          </span>
        ))}

        {layout && (
          <div className="stations">
            {layout.stations.map((p, i) => {
              const st = byId.get(p.id)
              if (!st) return null
              const isDone = doneIds.has(p.id)
              const isCurrent = p.id === currentId
              const isOff = dimmedIds.has(p.id)
              const c1 = LINE_COLOR[p.lines[0] ?? p.lineId]
              const c2 = LINE_COLOR[p.lines[1] ?? p.lines[0] ?? p.lineId]
              const cls = [
                'stn',
                `l-${p.side}`,
                p.isInterchange ? 'is-xfer' : '',
                isDone ? 'is-done' : isCurrent ? 'is-current' : 'is-todo',
                p.id === selectedId ? 'is-selected' : '',
                justDone === p.id ? 'just-done' : '',
                isOff ? 'is-off' : '',
              ]
                .filter(Boolean)
                .join(' ')
              const flag =
                st.status === 'conflict' ? '!' : st.status === 'needs_review' ? '?' : null
              return (
                <button
                  key={p.id}
                  type="button"
                  className={cls}
                  style={
                    {
                      left: pct(p.x, BOARD_W),
                      top: pct(p.y, BOARD_H),
                      '--i': i,
                      '--c1': c1,
                      '--c2': c2,
                    } as CSSProperties
                  }
                  aria-label={buildAriaLabel(
                    st.name,
                    st.day,
                    p.lineId,
                    p.isInterchange,
                    isDone,
                    isCurrent,
                    st.status,
                    isOff,
                  )}
                  aria-pressed={p.id === selectedId}
                  aria-disabled={isOff || undefined}
                  disabled={isOff}
                  onClick={() => onSelect?.(p.id)}
                >
                  <span className="stn-dot" aria-hidden="true" />
                  {flag && (
                    <span
                      className="stn-flag"
                      aria-hidden="true"
                      title={st.status === 'conflict' ? 'Possible conflict' : 'Needs review'}
                    >
                      {flag}
                    </span>
                  )}
                  <span className="stn-label" aria-hidden="true">
                    <span className="stn-name" title={st.name}>
                      {st.label || st.name}
                    </span>
                    <span className="stn-here">You are here</span>
                  </span>
                </button>
              )
            })}
          </div>
        )}

        <div className="train" ref={trainRef} aria-hidden="true">
          <span />
          <span />
          <span />
        </div>
      </div>

      {/* Map key: below the diagram so it never covers stations */}
      <MapKey linesOnly={!map} />
    </div>
  )
}

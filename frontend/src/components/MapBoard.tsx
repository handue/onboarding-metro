/**
 * MapBoard — the metro diagram.
 *
 * - Ghost / processing: the three fixed lines as a dotted ghost route; each line draws in as the
 *   real pipeline advances (`draw` fractions come from backend events, never from a timer).
 * - Map: stations placed by `computeMetroLayout`, real buttons with state, labels by compass side,
 *   interchanges at line crossings, and one train per line that waits before that line's next
 *   stop and rides along its own line when a stop is completed.
 */

import { useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import { pickTagSpot, preferFor, type TagSpot } from '../lib/tagPlacement'
import {
  BOARD_H,
  BOARD_W,
  LINE_NAMES,
  LINE_ORDER,
  computeMetroLayout,
  lineRide,
  lineRideInto,
  parkAt,
  type LinePath,
  type StationPlacement,
} from '../layout/metroLayout'
import type { LineId, MapData } from '../types/map'
import MapKey from './MapKey'
import LatePill from './LatePill'

const SIDE_VEC: Record<StationPlacement['side'], [number, number]> = {
  n: [0, -1],
  s: [0, 1],
  e: [1, 0],
  w: [-1, 0],
  ne: [0.7, -0.7],
  se: [0.7, 0.7],
  sw: [-0.7, 0.7],
  nw: [-0.7, -0.7],
}

/**
 * Where the late pill goes on a stop with a parked train. On a level stretch the CSS default
 * (above the train's back end) is clear of the line and the labels. On a curve or slope that
 * spot can land on the track, so the pill moves off the track at a right angle, on the side away
 * from the station's label, and a little towards the train's back. Returns pixel offsets from
 * the station centre, or null to keep the CSS default.
 */
function pillOffset(angleDeg: number, side: StationPlacement['side']): [number, number] | null {
  const a = (angleDeg * Math.PI) / 180
  const t: [number, number] = [Math.cos(a), Math.sin(a)]
  if (Math.abs(t[0]) > 0.85) return null
  const normals: [number, number][] = [
    [-t[1], t[0]],
    [t[1], -t[0]],
  ]
  const [lx, ly] = SIDE_VEC[side]
  const [nx, ny] = normals.reduce((best, n) =>
    n[0] * lx + n[1] * ly < best[0] * lx + best[1] * ly ? n : best,
  )
  return [nx * 24 - t[0] * 8, ny * 24 - t[1] * 8]
}

export interface MapBoardProps {
  map?: MapData | null
  doneIds?: ReadonlySet<string>
  /** Each line's next stop (new-hire view); each line has its own train. */
  currentIds?: Partial<Record<LineId, string>>
  selectedId?: string | null
  onSelect?: (id: string) => void
  dimmedIds?: ReadonlySet<string>
  /** Next stops whose day has not opened yet: the stop is not lit and its train waits. */
  waitingIds?: ReadonlySet<string>
  /** Stations past their day and not done: a red Late pill. */
  lateIds?: ReadonlySet<string>
  /** How much of each line is drawn, 0..1. Defaults to fully drawn when a map is shown. */
  draw?: Partial<Record<LineId, number>>
}

const LINE_COLOR: Record<LineId, string> = {
  tools: 'var(--tools)',
  people: 'var(--people)',
  policies: 'var(--policies)',
}

const EMPTY: ReadonlySet<string> = new Set()
const NO_CURRENT: Partial<Record<LineId, string>> = {}

const pct = (v: number, of: number) => `${(v / of) * 100}%`
const clamp = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v))
const easeInOut = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2)
/** The point a fraction u of the way along a sampled route, by distance travelled and
 * interpolated between samples, so the train glides at an even pace instead of stepping. */
function along(pts: { x: number; y: number; angle: number }[], u: number) {
  if (pts.length < 2) return pts[0]
  const cum = [0]
  for (let i = 1; i < pts.length; i++)
    cum.push(cum[i - 1] + Math.hypot(pts[i].x - pts[i - 1].x, pts[i].y - pts[i - 1].y))
  const target = clamp(u, 0, 1) * cum[cum.length - 1]
  let i = 1
  while (i < pts.length - 1 && cum[i] < target) i++
  const a = pts[i - 1]
  const b = pts[i]
  const seg = cum[i] - cum[i - 1]
  const k = seg > 0 ? (target - cum[i - 1]) / seg : 1
  let turn = b.angle - a.angle
  if (turn > 180) turn -= 360
  if (turn < -180) turn += 360
  return { x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k, angle: a.angle + turn * k }
}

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
  isConflictSettled: boolean,
): string {
  const parts: string[] = [name, `Day ${day}`, `${LINE_NAMES[lineId as LineId] ?? lineId} line`]
  if (isInterchange) parts.push('interchange')
  if (isDone) parts.push('done')
  else if (isCurrent) parts.push('current stop')
  if (status === 'needs_review') parts.push('needs review')
  else if (status === 'conflict')
    parts.push(isConflictSettled ? 'conflict resolved by HR' : 'conflict')
  let label = parts.join(', ')
  if (isOff) label += ', not on your route'
  return label
}

export default function MapBoard({
  map = null,
  doneIds = EMPTY,
  currentIds = NO_CURRENT,
  selectedId = null,
  onSelect,
  dimmedIds = EMPTY,
  waitingIds = EMPTY,
  lateIds = EMPTY,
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

  /* ---------------------------------------------------- stamp + trains */
  const prevDone = useRef<ReadonlySet<string>>(doneIds)
  const prevCurrent = useRef<Partial<Record<LineId, string>>>(currentIds)
  const [justDone, setJustDone] = useState<string | null>(null)
  const stampTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const trainRefs = useRef<Partial<Record<LineId, HTMLDivElement | null>>>({})
  const rides = useRef<Partial<Record<LineId, number>>>({})
  const trainAt = useRef<Partial<Record<LineId, { x: number; y: number; angle: number }>>>({})
  const currentSet = useMemo(() => new Set(Object.values(currentIds)), [currentIds])
  // Latest values for ride callbacks that finish after later renders.
  const latest = useRef({ currentIds, waitingIds })
  useLayoutEffect(() => {
    latest.current = { currentIds, waitingIds }
  })
  // Trains wait until the lines have drawn in and the stations have popped in.
  const showTrains = Boolean(map) && drawnIn && !entering
  const dockedIds = useMemo(() => {
    // Stations a train sits on exactly (not a shared interchange, where trains pull back).
    const seen = new Map<string, number>()
    for (const id of Object.values(currentIds)) if (id) seen.set(id, (seen.get(id) ?? 0) + 1)
    return new Set(showTrains ? [...seen].filter(([, n]) => n === 1).map(([id]) => id) : [])
  }, [currentIds, showTrains])
  const pillStyle = (p: StationPlacement): CSSProperties | undefined => {
    if (!dockedIds.has(p.id)) return undefined
    const at = parkAt(fullLayout, p, p.lineId, 0)
    const off = at ? pillOffset(at.angle, p.side) : null
    if (!off) return undefined
    return {
      right: 'auto',
      bottom: 'auto',
      left: `calc(50% + ${off[0].toFixed(1)}px)`,
      top: `calc(50% + ${off[1].toFixed(1)}px)`,
      translate: '-50% -50%',
    }
  }

  // The train is a fixed 36 px long while the board scales, so the parking distance is set in
  // pixels (half a train + an interchange dot + a little air) and converted to board units.
  const canvasRef = useRef<HTMLDivElement | null>(null)
  const [pxPerUnit, setPxPerUnit] = useState(1)
  // The selected station's "Up next" tag spot, computed after layout.
  const selectedPlace = selectedId ? placeById.get(selectedId) : undefined
  const [tagSpot, setTagSpot] = useState<TagSpot>(() => preferFor(selectedPlace?.side ?? 's')[0])
  useLayoutEffect(() => {
    const el = canvasRef.current
    if (!el) return
    const measure = () => setPxPerUnit(el.clientWidth > 0 ? el.clientWidth / BOARD_W : 1)
    measure()
    if (typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  // Where a train stops: exactly on its station. When two lines' trains wait at the same
  // interchange, each pulls back a little on its own line so both stay visible (never more
  // than ~half the gap back to the previous stop).
  const backFor = useMemo(() => {
    const shared = new Set<string>()
    const seen = new Set<string>()
    for (const id of Object.values(currentIds)) {
      if (!id) continue
      if (seen.has(id)) shared.add(id)
      seen.add(id)
    }
    const want = clamp(26 / pxPerUnit, 18, 60)
    const offsetsOn = new Map<LineId, number[]>()
    for (const l of LINE_ORDER)
      offsetsOn.set(
        l,
        (layout?.stations ?? [])
          .map((p) => p.offsets[l])
          .filter((v): v is number => v !== undefined)
          .sort((x, y) => x - y),
      )
    return (lineId: LineId, place: StationPlacement) => {
      if (!shared.has(place.id)) return 0
      const s = place.offsets[lineId]
      if (s === undefined) return want
      const prev = offsetsOn
        .get(lineId)!
        .filter((v) => v < s - 0.5)
        .pop()
      return prev === undefined ? want : Math.min(want, Math.max(12, (s - prev) * 0.55))
    }
  }, [layout, pxPerUnit, currentIds])

  const putTrain = (lineId: LineId, p: { x: number; y: number; angle: number }) => {
    const train = trainRefs.current[lineId]
    if (!train) return
    trainAt.current[lineId] = p
    train.style.left = pct(p.x, BOARD_W)
    train.style.top = pct(p.y, BOARD_H)
    train.style.setProperty('--rot', `${p.angle}deg`)
  }

  // On completion: stamp the station, and every line whose next stop it was rides on (to its
  // new next stop, or into the station when it was the line's last stop). Each line rides on its
  // own, so a second completion never cuts another line's ride short.
  // Runs before the parking step below, so a riding train never flashes at its destination.
  useLayoutEffect(() => {
    const newly = [...doneIds].find((id) => !prevDone.current.has(id)) ?? null
    const before = prevCurrent.current
    prevDone.current = doneIds
    prevCurrent.current = currentIds
    if (!newly) return

    setJustDone(newly)
    clearTimeout(stampTimer.current)
    stampTimer.current = setTimeout(() => setJustDone(null), 900)
    if (!showTrains) return

    for (const lineId of LINE_ORDER) {
      const fromId = before[lineId]
      const toId = currentIds[lineId]
      if (fromId !== newly) continue
      const a = placeById.get(fromId)
      const b = toId ? placeById.get(toId) : undefined
      if (!a) continue
      const last = !b
      const route = b
        ? lineRide(fullLayout, lineId, a, b, backFor(lineId, a), backFor(lineId, b))
        : lineRideInto(fullLayout, lineId, a, backFor(lineId, a))
      if (route.length < 2) continue
      // A train starts from where it is now (riding, or pulled back at a shared interchange),
      // never with a jump.
      const running = rides.current[lineId]
      const here = trainAt.current[lineId]
      if (running !== undefined) cancelAnimationFrame(running)
      const pts =
        here && Math.hypot(here.x - route[0].x, here.y - route[0].y) > 0.5
          ? [here, ...route]
          : route
      const total = pts.reduce(
        (sum, p, i) => (i ? sum + Math.hypot(p.x - pts[i - 1].x, p.y - pts[i - 1].y) : 0),
        0,
      )
      putTrain(lineId, pts[0])
      trainRefs.current[lineId]?.classList.remove('glide')
      trainRefs.current[lineId]?.classList.add('is-on')
      const duration = reducedMotion() ? 300 : clamp(total / 380, 0.9, 2.6) * 1000
      // Time the ride from its first frame's own timestamp, so the ride never mixes two clocks.
      let t0: number | null = null
      const frame = (now: number) => {
        if (t0 === null) t0 = now
        const t = clamp((now - t0) / duration, 0, 1)
        const u = reducedMotion() ? 1 : easeInOut(t)
        putTrain(lineId, along(pts, u))
        if (t < 1) {
          rides.current[lineId] = requestAnimationFrame(frame)
          return
        }
        delete rides.current[lineId]
        const train = trainRefs.current[lineId]
        // The line is finished: the train fades out at its last station.
        if (last) train?.classList.remove('is-on')
        // Arrived at a stop whose day has not opened: the train waits, dimmed.
        const at = latest.current.currentIds[lineId]
        train?.classList.toggle('is-waiting', at !== undefined && latest.current.waitingIds.has(at))
      }
      rides.current[lineId] = requestAnimationFrame(frame)
    }
  }, [doneIds, currentIds, placeById, fullLayout, backFor, showTrains])

  // Park each line's train just before that line's next stop (unless it is riding).
  useLayoutEffect(() => {
    for (const lineId of LINE_ORDER) {
      const train = trainRefs.current[lineId]
      if (!train || rides.current[lineId] !== undefined) continue
      const id = currentIds[lineId]
      const place = id ? placeById.get(id) : undefined
      const p =
        place && showTrains ? parkAt(fullLayout, place, lineId, backFor(lineId, place)) : null
      if (!p) {
        train.classList.remove('is-on')
        continue
      }
      // A train already on the board glides to a new spot (e.g. pulling back when another line's
      // train arrives at the same interchange) instead of jumping.
      train.classList.toggle('glide', train.classList.contains('is-on'))
      putTrain(lineId, p)
      train.classList.add('is-on')
      train.classList.toggle('is-waiting', id !== undefined && waitingIds.has(id))
    }
  }, [currentIds, placeById, fullLayout, backFor, showTrains, waitingIds])

  // Measure the tag's best placement spot after every layout change.
  useLayoutEffect(() => {
    const canvas = canvasRef.current
    if (!canvas || canvas.clientWidth === 0) return
    if (!selectedId) return
    const place = placeById.get(selectedId)
    if (!place) return
    const tagEl = canvas.querySelector<HTMLElement>('.stn.is-current.is-selected .stn-here')
    const labelEl = canvas.querySelector<HTMLElement>('.stn.is-current.is-selected .stn-label')
    if (!tagEl || !labelEl) return
    const canvasRect = canvas.getBoundingClientRect()
    const labelRect = labelEl.getBoundingClientRect()
    const tagSize = { w: tagEl.offsetWidth, h: tagEl.offsetHeight }
    const toLocal = (r: DOMRect) => ({
      x: r.left - canvasRect.left,
      y: r.top - canvasRect.top,
      w: r.width,
      h: r.height,
    })
    const label = toLocal(labelRect)
    const bounds = { x: 0, y: 0, w: canvasRect.width, h: canvasRect.height }
    // Collect obstacles: all .stn-label, .stn-late, .stn-flag, .stn-dot, .train.is-on
    // excluding the selected label itself and its own children.
    const obstacleEls = [
      ...canvas.querySelectorAll<HTMLElement>('.stn-label, .stn-late, .stn-flag, .stn-dot'),
      ...canvas.querySelectorAll<HTMLElement>('.train.is-on'),
    ]
    const obstacles = obstacleEls
      .filter((el) => el !== labelEl && !labelEl.contains(el))
      .map((el) => toLocal(el.getBoundingClientRect()))
    const spot = pickTagSpot(label, tagSize, obstacles, bounds, preferFor(place.side))
    setTagSpot(spot)
  }, [selectedId, currentIds, doneIds, layout, pxPerUnit, placeById])

  // A new map (or leaving the board) stops every ride.
  useEffect(() => {
    const running = rides.current
    return () => {
      for (const l of LINE_ORDER) {
        if (running[l] !== undefined) cancelAnimationFrame(running[l]!)
        delete running[l]
      }
    }
  }, [fullLayout])
  useEffect(() => () => clearTimeout(stampTimer.current), [])

  return (
    <div style={{ display: 'flex', flexDirection: 'column' }}>
      <div className={`board-canvas${entering ? ' is-entering' : ''}`} ref={canvasRef}>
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

        {/* One train per line; it stops on its station, so it is drawn above the station dots. */}
        {LINE_ORDER.map((lineId) => (
          <div
            key={lineId}
            className={`train train-${lineId}`}
            ref={(el) => {
              trainRefs.current[lineId] = el
            }}
            aria-hidden="true"
          >
            <span />
            <span />
            <span />
          </div>
        ))}

        {layout && (
          <div className="stations">
            {layout.stations.map((p, i) => {
              const st = byId.get(p.id)
              if (!st) return null
              const isDone = doneIds.has(p.id)
              const isWaiting = currentSet.has(p.id) && waitingIds.has(p.id)
              const isCurrent = currentSet.has(p.id) && !isWaiting
              const isLate = lateIds.has(p.id)
              const isOff = dimmedIds.has(p.id)
              const c1 = LINE_COLOR[p.lines[0] ?? p.lineId]
              const c2 = LINE_COLOR[p.lines[1] ?? p.lines[0] ?? p.lineId]
              const cls = [
                'stn',
                `l-${p.side}`,
                p.isInterchange ? 'is-xfer' : '',
                isDone ? 'is-done' : isCurrent ? 'is-current' : 'is-todo',
                isWaiting ? 'is-waiting' : '',
                isLate ? 'is-late' : '',
                dockedIds.has(p.id) ? 'has-train' : '',
                p.id === selectedId ? 'is-selected' : '',
                justDone === p.id ? 'just-done' : '',
                isOff ? 'is-off' : '',
              ]
                .filter(Boolean)
                .join(' ')
              const isConflictSettled =
                st.status === 'conflict' &&
                (st.conflict?.resolution === 'a' || st.conflict?.resolution === 'b')
              const flag =
                st.status === 'conflict' && !isConflictSettled
                  ? '!'
                  : st.status === 'needs_review'
                    ? '?'
                    : null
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
                  aria-label={
                    buildAriaLabel(
                      st.name,
                      st.day,
                      p.lineId,
                      p.isInterchange,
                      isDone,
                      isCurrent,
                      st.status,
                      isOff,
                      isConflictSettled,
                    ) +
                    (isWaiting ? `, opens on Day ${st.day}` : '') +
                    (isLate ? ', late' : '')
                  }
                  aria-pressed={p.id === selectedId}
                  aria-disabled={isOff || undefined}
                  disabled={isOff}
                  onClick={() => onSelect?.(p.id)}
                >
                  <span className="stn-dot" aria-hidden="true" />
                  {isLate && (
                    <span
                      className="stn-late"
                      aria-hidden="true"
                      title={`Late: due by Day ${st.day}`}
                      style={pillStyle(p)}
                    >
                      <LatePill />
                    </span>
                  )}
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
                    <span
                      className="stn-here"
                      data-spot={p.id === selectedId ? tagSpot : undefined}
                    >
                      Up next
                    </span>
                    <span className="stn-day">Day {st.day}</span>
                  </span>
                </button>
              )
            })}
          </div>
        )}
      </div>

      {/* Map key: below the diagram so it never covers stations */}
      <MapKey linesOnly={!map} />
    </div>
  )
}

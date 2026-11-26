/**
 * metroLayout — places a map's stations on the fixed metro diagram.
 *
 * The three lines always have the same shape (the route-map design of the product):
 *   - Policies runs straight across the middle.
 *   - Tools starts top left, bends down and crosses Policies, then drops to the bottom.
 *   - People starts top centre, bends down, crosses Policies, then turns right.
 * The two crossings are the board's interchange points.
 *
 * Only the stations come from the AI map. Each line's stations are spread along that line in
 * route order (day, then input order). A station on two lines whose paths cross is placed on the
 * crossing if the spacing allows; other multi-line stations stay on their primary line and are
 * still drawn as interchanges.
 *
 * Pure: data in, coordinates out. No DOM.
 */

import type { LineId, MapStation } from '../types/map'

export const BOARD_W = 1000
export const BOARD_H = 680

export type LabelSide = 'n' | 's' | 'e' | 'w' | 'ne' | 'se' | 'sw' | 'nw'

export const LINE_ORDER: LineId[] = ['tools', 'people', 'policies']

export const LINE_NAMES: Record<LineId, string> = {
  tools: 'Tools',
  people: 'People',
  policies: 'Policies',
}

/** Polyline corner points per line (before corner rounding). Fixed design. */
export const LINE_POINTS: Record<LineId, [number, number][]> = {
  policies: [
    [70, 310],
    [930, 310],
  ],
  tools: [
    [80, 90],
    [260, 90],
    [400, 230],
    [400, 420],
    [340, 480],
    [340, 600],
  ],
  people: [
    [410, 90],
    [530, 90],
    [600, 160],
    [600, 400],
    [660, 460],
    [820, 460],
  ],
}

/** Points where two lines cross on the board. */
export const CROSSINGS: { lines: [LineId, LineId]; x: number; y: number }[] = [
  { lines: ['tools', 'policies'], x: 400, y: 310 },
  { lines: ['people', 'policies'], x: 600, y: 310 },
]

/** Line-name tags printed on the diagram (so lines never rely on colour alone). */
const LINE_TAGS: Record<LineId, { x: number; y: number }> = {
  tools: { x: 340, y: 645 },
  people: { x: 820, y: 505 },
  policies: { x: 70, y: 352 },
}

const CORNER_RADIUS = 26
const MIN_GAP = 46 // closest two stations may sit along a line
const COMFORT_GAP = 58 // spacing wanted before the line tails are extended

type Pt = [number, number]

export interface PathSample {
  x: number
  y: number
  s: number
}

export interface LinePath {
  lineId: LineId
  d: string
  length: number
  samples: PathSample[]
  tag: { x: number; y: number }
}

export interface StationPlacement {
  id: string
  lineId: LineId
  lines: LineId[]
  x: number
  y: number
  side: LabelSide
  isInterchange: boolean
  atCrossing: boolean
  offsets: Partial<Record<LineId, number>>
  order: number
}

export interface MetroLayout {
  lines: LinePath[]
  stations: StationPlacement[]
}

/* ------------------------------------------------------------------ path geometry */

function buildPath(pts: Pt[], r = CORNER_RADIUS): { d: string; samples: PathSample[] } {
  const pieces: ((t: number) => Pt)[] = []
  let d = `M ${pts[0][0]} ${pts[0][1]}`
  let cursor: Pt = pts[0]
  const line =
    (a: Pt, b: Pt) =>
    (t: number): Pt => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]
  const quad =
    (a: Pt, c: Pt, b: Pt) =>
    (t: number): Pt => {
      const u = 1 - t
      return [
        u * u * a[0] + 2 * u * t * c[0] + t * t * b[0],
        u * u * a[1] + 2 * u * t * c[1] + t * t * b[1],
      ]
    }
  for (let i = 1; i < pts.length - 1; i++) {
    const [px, py] = pts[i - 1]
    const [cx, cy] = pts[i]
    const [nx, ny] = pts[i + 1]
    const inLen = Math.hypot(cx - px, cy - py)
    const outLen = Math.hypot(nx - cx, ny - cy)
    const rr = Math.min(r, inLen / 2, outLen / 2)
    const a: Pt = [cx - ((cx - px) / inLen) * rr, cy - ((cy - py) / inLen) * rr]
    const b: Pt = [cx + ((nx - cx) / outLen) * rr, cy + ((ny - cy) / outLen) * rr]
    d += ` L ${a[0].toFixed(2)} ${a[1].toFixed(2)} Q ${cx} ${cy} ${b[0].toFixed(2)} ${b[1].toFixed(2)}`
    pieces.push(line(cursor, a), quad(a, [cx, cy], b))
    cursor = b
  }
  const last = pts[pts.length - 1]
  d += ` L ${last[0]} ${last[1]}`
  pieces.push(line(cursor, last))

  const samples: PathSample[] = []
  let s = 0
  let prev: Pt | null = null
  for (const piece of pieces) {
    for (let k = 0; k <= 40; k++) {
      const p = piece(k / 40)
      if (prev) s += Math.hypot(p[0] - prev[0], p[1] - prev[1])
      if (!prev || p[0] !== prev[0] || p[1] !== prev[1]) samples.push({ x: p[0], y: p[1], s })
      prev = p
    }
  }
  return { d, samples }
}

/** Point on a sampled path at arc length s. */
export function pointAt(path: LinePath, s: number): { x: number; y: number; angle: number } {
  const clamped = Math.max(0, Math.min(path.length, s))
  const sm = path.samples
  let lo = 0
  let hi = sm.length - 1
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1
    if (sm[mid].s <= clamped) lo = mid
    else hi = mid
  }
  const a = sm[lo]
  const b = sm[hi]
  const t = b.s === a.s ? 0 : (clamped - a.s) / (b.s - a.s)
  return {
    x: a.x + (b.x - a.x) * t,
    y: a.y + (b.y - a.y) * t,
    angle: (Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI,
  }
}

function nearestS(path: LinePath, x: number, y: number): number {
  let best = 0
  let bestD = Infinity
  for (const p of path.samples) {
    const dist = Math.hypot(p.x - x, p.y - y)
    if (dist < bestD) {
      bestD = dist
      best = p.s
    }
  }
  return best
}

/**
 * Extended layout (auxiliary rule): when a line has more stops than fit, its tail grows in the
 * direction it already runs — Tools further down, People further right, Policies a little wider.
 * The shape stays the same design; only the ends get longer.
 */
const EXTENDED_POINTS: Record<LineId, [number, number][]> = {
  policies: [
    [40, 310],
    [960, 310],
  ],
  tools: [...LINE_POINTS.tools.slice(0, -1), [340, 660]],
  people: [...LINE_POINTS.people.slice(0, -1), [965, 460]],
}
const EXTENDED_TAGS: Record<LineId, { x: number; y: number }> = {
  tools: { x: 282, y: 652 },
  people: { x: 905, y: 505 },
  policies: { x: 70, y: 352 },
}

const cachedLines: Partial<Record<'normal' | 'extended', LinePath[]>> = {}

/** The three line paths, in the normal or the extended (longer tails) variant. */
export function linePaths(extended = false): LinePath[] {
  const key = extended ? 'extended' : 'normal'
  const hit = cachedLines[key]
  if (hit) return hit
  const pts = extended ? EXTENDED_POINTS : LINE_POINTS
  const tags = extended ? EXTENDED_TAGS : LINE_TAGS
  const lines = LINE_ORDER.map((id) => {
    const { d, samples } = buildPath(pts[id])
    return { lineId: id, d, samples, length: samples[samples.length - 1].s, tag: tags[id] }
  })
  cachedLines[key] = lines
  return lines
}

/* ------------------------------------------------------------------ station placement */

function sideFor(lineId: LineId, angle: number, x: number, y: number, idx: number): LabelSide {
  const cos = Math.cos((angle * Math.PI) / 180)
  const sin = Math.sin((angle * Math.PI) / 180)
  let side: LabelSide
  if (Math.abs(cos) > 0.85) {
    // Horizontal: alternate above and below; the bottom tail of People labels downwards only.
    side = lineId === 'people' && y > 420 ? 's' : idx % 2 === 0 ? 'n' : 's'
  } else if (Math.abs(sin) > 0.85) {
    // Vertical: label on the side away from the neighbouring line.
    side = lineId === 'tools' && x >= 380 ? 'w' : 'e'
  } else {
    // Diagonal: keep the label off the line and off the next stretch.
    const downRight = cos > 0 && sin > 0
    if (!downRight) side = 'e'
    else if (lineId === 'tools') side = 'sw'
    else side = y > 350 ? 'e' : 'ne'
  }
  // Very near the left edge a centred label would leave the board, so anchor it at the station.
  // (The collision pass also keeps labels on the board; this only sets the designed side.)
  if (x < 60 && (side === 'n' || side === 's')) side = side === 'n' ? 'ne' : 'se'
  return side
}

/** Evenly spread k positions inside [lo, hi]; `pinStart`/`pinEnd` allow sitting on the ends. */
function spread(k: number, lo: number, hi: number, pinStart: boolean, pinEnd: boolean): number[] {
  if (k <= 0) return []
  if (k === 1) {
    if (pinStart && !pinEnd) return [lo]
    if (pinEnd && !pinStart) return [hi]
    return [(lo + hi) / 2]
  }
  if (pinStart && pinEnd) return Array.from({ length: k }, (_, i) => lo + (i * (hi - lo)) / (k - 1))
  if (pinStart) return Array.from({ length: k }, (_, i) => lo + (i * (hi - lo)) / k)
  if (pinEnd) return Array.from({ length: k }, (_, i) => hi - ((k - 1 - i) * (hi - lo)) / k)
  return Array.from({ length: k }, (_, i) => lo + ((i + 1) * (hi - lo)) / (k + 1))
}

/** Route order: by day, then by position in the input list. */
export function routeOrder(stations: MapStation[]): MapStation[] {
  return stations
    .map((s, i) => ({ s, i }))
    .sort((a, b) => a.s.day - b.s.day || a.i - b.i)
    .map(({ s }) => s)
}

export function computeMetroLayout(stations: MapStation[]): MetroLayout {
  if (!stations.length) return { lines: linePaths(), stations: [] }
  let lines = linePaths()
  let paths = Object.fromEntries(lines.map((l) => [l.lineId, l])) as Record<LineId, LinePath>
  const ordered = routeOrder(stations)
  const orderOf = new Map(ordered.map((s, i) => [s.id, i]))

  // 1. Crossing candidates: first station (route order) on both crossing lines.
  const crossingOf = new Map<string, (typeof CROSSINGS)[number]>()
  for (const c of CROSSINGS) {
    const st = ordered.find(
      (s) => !crossingOf.has(s.id) && c.lines.every((l) => s.lines.includes(l)),
    )
    if (st) crossingOf.set(st.id, c)
  }

  // 2. Spread stations along each line around the crossing anchors.
  // minStep: the closest spacing accepted. On the normal lines we ask for comfortable spacing
  // (so labels breathe); if that fails, the extended lines accept the tighter minimum.
  const place = (minStep = MIN_GAP * 0.8): Map<string, Partial<Record<LineId, number>>> | null => {
    const offsets = new Map<string, Partial<Record<LineId, number>>>()
    for (const lineId of LINE_ORDER) {
      const path = paths[lineId]
      const onLine = ordered.filter(
        (s) =>
          s.line === lineId ||
          (crossingOf.has(s.id) && crossingOf.get(s.id)!.lines.includes(lineId)),
      )
      const anchors = onLine
        .filter((s) => crossingOf.has(s.id))
        .map((s) => {
          const c = crossingOf.get(s.id)!
          return { s, at: nearestS(path, c.x, c.y) }
        })
        .sort((a, b) => a.at - b.at)
      for (let i = 1; i < anchors.length; i++) {
        if (orderOf.get(anchors[i].s.id)! < orderOf.get(anchors[i - 1].s.id)!) return null
      }
      const bounds = [
        { at: 0, pinned: false },
        ...anchors.map((a) => ({ at: a.at, pinned: true })),
        { at: path.length, pinned: false },
      ]
      const groups: MapStation[][] = bounds.slice(1).map(() => [])
      for (const s of onLine.filter((x) => !crossingOf.has(x.id))) {
        const rank = orderOf.get(s.id)!
        let g = 0
        while (g < anchors.length && rank > orderOf.get(anchors[g].s.id)!) g++
        groups[g].push(s)
      }
      for (const a of anchors) {
        const o = offsets.get(a.s.id) ?? {}
        o[lineId] = a.at
        offsets.set(a.s.id, o)
      }
      for (let g = 0; g < groups.length; g++) {
        const k = groups[g].length
        if (!k) continue
        const lo = bounds[g].at + (bounds[g].pinned ? MIN_GAP : 0)
        const hi = bounds[g + 1].at - (bounds[g + 1].pinned ? MIN_GAP : 0)
        const step = k > 1 ? (hi - lo) / k : hi - lo
        if (hi < lo || step < minStep) return null
        spread(k, lo, hi, !bounds[g].pinned, !bounds[g + 1].pinned).forEach((pos, i) => {
          const o = offsets.get(groups[g][i].id) ?? {}
          o[lineId] = pos
          offsets.set(groups[g][i].id, o)
        })
      }
    }
    return offsets
  }

  let offsets = place(COMFORT_GAP)
  // Too many stops for the normal lines: use the extended tails (same design, longer ends).
  if (!offsets) {
    lines = linePaths(true)
    paths = Object.fromEntries(lines.map((l) => [l.lineId, l])) as Record<LineId, LinePath>
    offsets = place()
  }
  // Still too tight or out of order: release crossing anchors (latest first) until it fits.
  while (!offsets && crossingOf.size > 0) {
    crossingOf.delete([...crossingOf.keys()].pop()!)
    offsets = place()
  }
  const finalOffsets = offsets ?? new Map<string, Partial<Record<LineId, number>>>()

  // 3. Placements.
  const indexOnLine: Partial<Record<LineId, number>> = {}
  const placements: StationPlacement[] = ordered.map((st) => {
    const o = finalOffsets.get(st.id) ?? {}
    const crossing = crossingOf.get(st.id)
    const p = pointAt(paths[st.line], o[st.line] ?? 0)
    const x = crossing ? crossing.x : p.x
    const y = crossing ? crossing.y : p.y
    const idx = indexOnLine[st.line] ?? 0
    indexOnLine[st.line] = idx + 1
    const ls = st.lines.filter((l): l is LineId => LINE_ORDER.includes(l as LineId))
    return {
      id: st.id,
      lineId: st.line,
      lines: ls.length ? ls : [st.line],
      x,
      y,
      side: crossing
        ? crossing.lines[0] === 'tools'
          ? 'ne'
          : 'sw'
        : sideFor(st.line, p.angle, x, y, idx),
      isInterchange: ls.length > 1,
      atCrossing: Boolean(crossing),
      offsets: o,
      order: orderOf.get(st.id)!,
    }
  })
  resolveLabelCollisions(placements, ordered, lines)
  return { lines, stations: placements }
}

/* ------------------------------------------------------------------ label collisions */

type Box = [number, number, number, number] // x1, y1, x2, y2 in board units

// Label size estimate in board units (labels wrap at about 150 px, 14 px bold text).
const PX_PER_UNIT = 0.87
const CHAR_W = 7.6 / PX_PER_UNIT
const WRAP_W = 150 / PX_PER_UNIT
const LINE_H = 17 / PX_PER_UNIT

function labelBox(side: LabelSide, x: number, y: number, text: string): Box {
  const textW = text.length * CHAR_W
  const w = Math.min(WRAP_W, textW) + 10
  const h = Math.ceil(textW / WRAP_W) * LINE_H + 4
  switch (side) {
    case 'n':
      return [x - w / 2, y - 20 - h, x + w / 2, y - 20]
    case 's':
      return [x - w / 2, y + 20, x + w / 2, y + 20 + h]
    case 'e':
      return [x + 22, y - h / 2, x + 22 + w, y + h / 2]
    case 'w':
      return [x - 22 - w, y - h / 2, x - 22, y + h / 2]
    case 'ne':
      return [x + 14, y - 18 - h, x + 14 + w, y - 18]
    case 'se':
      return [x + 14, y + 18, x + 14 + w, y + 18 + h]
    case 'sw':
      return [x - 14 - w, y + 18, x - 14, y + 18 + h]
    case 'nw':
      return [x - 14 - w, y - 18 - h, x - 14, y - 18]
  }
}

const overlap = (a: Box, b: Box) =>
  Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])) *
  Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]))

const OPPOSITE: Record<LabelSide, LabelSide> = {
  n: 's',
  s: 'n',
  e: 'w',
  w: 'e',
  ne: 'sw',
  sw: 'ne',
  se: 'nw',
  nw: 'se',
}

/**
 * Labels keep their preferred side unless that side overlaps a label already placed or another
 * station's dot; then the side with the least overlap wins (the preferred side wins ties).
 */
function resolveLabelCollisions(
  placements: StationPlacement[],
  stations: MapStation[],
  lines: LinePath[],
): void {
  const textOf = new Map(stations.map((s) => [s.id, s.label || s.name]))
  // A flagged station also carries a badge at its upper right, so its box reaches further.
  const statusOf = new Map(stations.map((s) => [s.id, s.status]))
  const dots: Box[] = placements.map((p) =>
    statusOf.get(p.id) && statusOf.get(p.id) !== 'ok'
      ? [p.x - 17, p.y - 26, p.x + 26, p.y + 17]
      : [p.x - 17, p.y - 17, p.x + 17, p.y + 17],
  )
  // Line-name tags and the lines themselves are obstacles too (a label plate would hide them).
  const tags: Box[] = lines.map((l) => [l.tag.x - 42, l.tag.y - 14, l.tag.x + 42, l.tag.y + 14])
  const track: Box[] = []
  for (const l of lines) {
    for (let s = 0; s < l.length; s += 12) {
      const p = pointAt(l, s)
      track.push([p.x - 7, p.y - 7, p.x + 7, p.y + 7])
    }
  }
  const designed = placements.map((p) => p.side)
  // labels[i] is station i's current label box (null until placed in the first pass).
  const labels: (Box | null)[] = placements.map(() => null)
  // Pass 1 places labels in route order; later passes let an earlier label move aside
  // (for example to the free end of a line) once it is known who would sit next to it.
  for (let pass = 0; pass < 3; pass++) {
    placements.forEach((p, i) => placeLabel(p, i))
  }

  function placeLabel(p: StationPlacement, i: number): void {
    const text = textOf.get(p.id) ?? ''
    const preferred = designed[i]
    const candidates: LabelSide[] = [
      preferred,
      OPPOSITE[preferred],
      ...(['n', 's', 'e', 'w', 'ne', 'se', 'sw', 'nw'] as LabelSide[]).filter(
        (c) => c !== preferred && c !== OPPOSITE[preferred],
      ),
    ]
    let best = preferred
    let bestCost = Infinity
    candidates.forEach((side, rank) => {
      const box = labelBox(side, p.x, p.y, text)
      let cost = 0
      // Text over text is unreadable, so it costs more than crossing a dot or the track.
      labels.forEach((b, j) => {
        if (b && j !== i) cost += 3 * overlap(box, b)
      })
      dots.forEach((d, j) => {
        if (j !== i) cost += 3 * overlap(box, d)
      })
      for (const t of tags) cost += 2 * overlap(box, t)
      for (const t of track) cost += 0.6 * overlap(box, t)
      // Leaving the board is costly; small bias keeps the designed side when it is free.
      if (box[0] < 0 || box[2] > BOARD_W || box[1] < 0 || box[3] > BOARD_H) cost += 4000
      cost += rank * 20
      if (cost < bestCost) {
        bestCost = cost
        best = side
      }
    })
    p.side = best
    labels[i] = labelBox(best, p.x, p.y, text)
  }
}

/** Points a train passes riding from one station to the next. */
export function trainRoute(
  layout: MetroLayout,
  from: StationPlacement,
  to: StationPlacement,
): { x: number; y: number; angle: number }[] {
  const byId = Object.fromEntries(layout.lines.map((l) => [l.lineId, l])) as Record<
    LineId,
    LinePath
  >
  const along = (lineId: LineId, s0: number, s1: number) => {
    const n = Math.max(2, Math.ceil(Math.abs(s1 - s0) / 6))
    return Array.from({ length: n + 1 }, (_, i) => pointAt(byId[lineId], s0 + ((s1 - s0) * i) / n))
  }
  for (const l of from.lines) {
    if (to.lines.includes(l) && from.offsets[l] !== undefined && to.offsets[l] !== undefined) {
      return along(l, from.offsets[l]!, to.offsets[l]!)
    }
  }
  const crossing = CROSSINGS.find(
    (c) => c.lines.includes(from.lineId) && c.lines.includes(to.lineId),
  )
  if (crossing && from.offsets[from.lineId] !== undefined && to.offsets[to.lineId] !== undefined) {
    const a = nearestS(byId[from.lineId], crossing.x, crossing.y)
    const b = nearestS(byId[to.lineId], crossing.x, crossing.y)
    return [
      ...along(from.lineId, from.offsets[from.lineId]!, a),
      ...along(to.lineId, b, to.offsets[to.lineId]!),
    ]
  }
  const angle = (Math.atan2(to.y - from.y, to.x - from.x) * 180) / Math.PI
  return Array.from({ length: 25 }, (_, i) => ({
    x: from.x + ((to.x - from.x) * i) / 24,
    y: from.y + ((to.y - from.y) * i) / 24,
    angle,
  }))
}

/* ------------------------------------------------------------------ one train per line */

/** How far before its next stop a parked train waits on the track. */
export const PARK_BACK = 38

function pathOf(layout: MetroLayout, lineId: LineId): LinePath | undefined {
  return layout.lines.find((l) => l.lineId === lineId)
}

/** Like pointAt, but before the line's start it carries on straight back (the train's depot). */
function trackAt(path: LinePath, s: number): { x: number; y: number; angle: number } {
  if (s >= 0) return pointAt(path, s)
  const a = pointAt(path, 0)
  const rad = (a.angle * Math.PI) / 180
  return { x: a.x + Math.cos(rad) * s, y: a.y + Math.sin(rad) * s, angle: a.angle }
}

/** Where a line's train waits: on that line, `back` units before the station. */
export function parkAt(
  layout: MetroLayout,
  place: StationPlacement,
  lineId: LineId,
  back = PARK_BACK,
): { x: number; y: number; angle: number } | null {
  const path = pathOf(layout, lineId)
  const s = place.offsets[lineId]
  if (!path || s === undefined) return null
  return trackAt(path, s - back)
}

function rideBetween(path: LinePath, s0: number, s1: number) {
  const n = Math.max(2, Math.ceil(Math.abs(s1 - s0) / 6))
  return Array.from({ length: n + 1 }, (_, i) => trackAt(path, s0 + ((s1 - s0) * i) / n))
}

/** Points along one line from the parked spot at `from` to the parked spot at `to`. */
export function lineRide(
  layout: MetroLayout,
  lineId: LineId,
  from: StationPlacement,
  to: StationPlacement,
  backFrom = PARK_BACK,
  backTo = PARK_BACK,
): { x: number; y: number; angle: number }[] {
  const path = pathOf(layout, lineId)
  const a = from.offsets[lineId]
  const b = to.offsets[lineId]
  if (!path || a === undefined || b === undefined) return []
  return rideBetween(path, a - backFrom, b - backTo)
}

/** Points from the parked spot at `place` into the station itself (a line's last stop). */
export function lineRideInto(
  layout: MetroLayout,
  lineId: LineId,
  place: StationPlacement,
  back = PARK_BACK,
): { x: number; y: number; angle: number }[] {
  const path = pathOf(layout, lineId)
  const a = place.offsets[lineId]
  if (!path || a === undefined) return []
  return rideBetween(path, a - back, a)
}

/** The lines each station is actually drawn on (its primary line, plus a crossing it anchors). */
export function placedLines(layout: MetroLayout): Map<string, LineId[]> {
  return new Map(
    layout.stations.map((p) => [p.id, LINE_ORDER.filter((l) => p.offsets[l] !== undefined)]),
  )
}

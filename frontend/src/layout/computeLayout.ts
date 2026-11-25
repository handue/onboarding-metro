import type { LineId, MapData } from '../types/map'

export interface LayoutOptions {
  width: number
  height: number
  padX?: number
  padTop?: number
  padBottom?: number
}

export interface RailLayout {
  lineId: LineId
  y: number
  x1: number
  x2: number
}

export interface Connector {
  lineId: LineId
  y: number
}

export interface StationLayout {
  id: string
  lineId: LineId
  x: number
  y: number
  column: number
  isInterchange: boolean
  connectors: Connector[]
}

export interface DayTick {
  day: number
  x: number
}

export interface MapLayout {
  rails: RailLayout[]
  stations: StationLayout[]
  dayTicks: DayTick[]
  columnWidth: number
}

const LINE_ORDER: LineId[] = ['tools', 'people', 'policies']

export function computeLayout(map: Pick<MapData, 'stations'>, opts: LayoutOptions): MapLayout {
  const padX = opts.padX ?? 72
  const padTop = opts.padTop ?? 64
  const padBottom = opts.padBottom ?? 56

  const usableHeight = opts.height - padTop - padBottom

  // Build rails: 3 rails evenly spaced
  const rails: RailLayout[] = LINE_ORDER.map((lineId, i) => {
    const y =
      LINE_ORDER.length === 1 ? padTop : padTop + (i / (LINE_ORDER.length - 1)) * usableHeight
    return { lineId, y, x1: padX, x2: opts.width - padX }
  })

  const railYByLine = new Map<LineId, number>(rails.map((r) => [r.lineId, r.y]))

  const n = map.stations.length
  const columnWidth = (opts.width - 2 * padX) / Math.max(n, 1)

  // Sort stations by day ascending, ties by original index (stable)
  const indexed = map.stations.map((s, i) => ({ s, i }))
  indexed.sort((a, b) => (a.s.day !== b.s.day ? a.s.day - b.s.day : a.i - b.i))

  const stations: StationLayout[] = indexed.map(({ s }, column) => {
    const x = padX + (column + 0.5) * columnWidth
    const primaryY = railYByLine.get(s.line) ?? padTop

    const isInterchange = s.lines.length > 1

    // Connectors: other lines in s.lines, filtered to known lines, in LINE_ORDER
    const connectors: Connector[] = LINE_ORDER.filter(
      (lid) => lid !== s.line && s.lines.includes(lid),
    ).map((lid) => ({ lineId: lid, y: railYByLine.get(lid)! }))

    return {
      id: s.id,
      lineId: s.line,
      x,
      y: primaryY,
      column,
      isInterchange,
      connectors,
    }
  })

  // dayTicks: one per distinct day, x = first station with that day
  const seenDays = new Set<number>()
  const dayTicks: DayTick[] = []
  for (const st of stations.slice().sort((a, b) => a.x - b.x)) {
    const originalStation = map.stations.find((s) => s.id === st.id)!
    if (!seenDays.has(originalStation.day)) {
      seenDays.add(originalStation.day)
      dayTicks.push({ day: originalStation.day, x: st.x })
    }
  }
  dayTicks.sort((a, b) => a.day - b.day)

  return { rails, stations, dayTicks, columnWidth }
}

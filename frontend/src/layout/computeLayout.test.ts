import { describe, it, expect } from 'vitest'
import { computeLayout } from './computeLayout'
import type { LineId, MapStation } from '../types/map'

const opts = { width: 1200, height: 800, padX: 72, padTop: 64, padBottom: 56 }
// rail ys: tools=64, people=64 + (800-64-56)/2 = 64+340=404, policies=800-56=744

function makeStation(
  overrides: Partial<MapStation> & Pick<MapStation, 'id' | 'line' | 'day'>,
): MapStation {
  return {
    name: overrides.id,
    lines: [overrides.line],
    status: 'ok',
    topic_key: overrides.id,
    roles: ['All'],
    tasks: ['Task'],
    sources: [],
    review_reason: null,
    conflict: null,
    ...overrides,
  }
}

describe('computeLayout', () => {
  it('empty map returns 3 rails, no stations, no ticks, columnWidth = width - 2*padX', () => {
    const result = computeLayout({ stations: [] }, opts)
    expect(result.rails).toHaveLength(3)
    expect(result.stations).toHaveLength(0)
    expect(result.dayTicks).toHaveLength(0)
    expect(result.columnWidth).toBe(opts.width - 2 * opts.padX)
  })

  it('rails are tools, people, policies in order with correct ys and x1/x2', () => {
    const result = computeLayout({ stations: [] }, opts)
    expect(result.rails[0].lineId).toBe('tools')
    expect(result.rails[1].lineId).toBe('people')
    expect(result.rails[2].lineId).toBe('policies')
    expect(result.rails[0].y).toBe(64)
    expect(result.rails[1].y).toBe(404)
    expect(result.rails[2].y).toBe(744)
    expect(result.rails[0].x1).toBe(72)
    expect(result.rails[0].x2).toBe(1128)
  })

  it('single station: centered column, correct rail y', () => {
    const s = makeStation({ id: 's1', line: 'people', day: 1 })
    const result = computeLayout({ stations: [s] }, opts)
    expect(result.stations).toHaveLength(1)
    const st = result.stations[0]
    expect(st.id).toBe('s1')
    expect(st.lineId).toBe('people')
    expect(st.column).toBe(0)
    // columnWidth = (1200-144)/1 = 1056, x = 72 + 0.5*1056 = 600
    expect(st.x).toBe(72 + 0.5 * (opts.width - 2 * opts.padX))
    expect(st.y).toBe(404)
    expect(st.isInterchange).toBe(false)
    expect(st.connectors).toHaveLength(0)
  })

  it('20 stations: columns follow day then original order, x strictly increasing, all x in [padX, width-padX]', () => {
    const days = [3, 1, 2, 1, 3, 2, 1, 4, 2, 3, 4, 1, 5, 2, 4, 3, 5, 1, 2, 4]
    const stations = days.map((day, i) => makeStation({ id: `s${i}`, line: 'tools', day }))
    const result = computeLayout({ stations }, opts)
    expect(result.stations).toHaveLength(20)

    const xs = result.stations.map((s) => s.x)
    for (let i = 1; i < xs.length; i++) {
      expect(xs[i]).toBeGreaterThan(xs[i - 1])
    }
    xs.forEach((x) => {
      expect(x).toBeGreaterThan(opts.padX)
      expect(x).toBeLessThan(opts.width - opts.padX)
    })
  })

  it('same-day stations keep original input order', () => {
    const stations = [
      makeStation({ id: 'a', line: 'tools', day: 2 }),
      makeStation({ id: 'b', line: 'tools', day: 2 }),
      makeStation({ id: 'c', line: 'tools', day: 2 }),
    ]
    const result = computeLayout({ stations }, opts)
    const ids = result.stations.map((s) => s.id)
    expect(ids).toEqual(['a', 'b', 'c'])
  })

  it('interchange on tools with lines [tools, policies] has one connector at policies y', () => {
    const s = makeStation({ id: 'x1', line: 'tools', day: 1, lines: ['tools', 'policies'] })
    const result = computeLayout({ stations: [s] }, opts)
    const st = result.stations[0]
    expect(st.isInterchange).toBe(true)
    expect(st.connectors).toHaveLength(1)
    expect(st.connectors[0].lineId).toBe('policies')
    expect(st.connectors[0].y).toBe(744)
  })

  it('primary line listed second in lines still uses that line as primary', () => {
    const s = makeStation({ id: 'x2', line: 'people', day: 1, lines: ['tools', 'people'] })
    const result = computeLayout({ stations: [s] }, opts)
    const st = result.stations[0]
    expect(st.lineId).toBe('people')
    expect(st.y).toBe(404)
    expect(st.connectors).toHaveLength(1)
    expect(st.connectors[0].lineId).toBe('tools')
    expect(st.connectors[0].y).toBe(64)
  })

  it('input object is not mutated after call', () => {
    const stations = [
      makeStation({ id: 'a', line: 'tools', day: 3 }),
      makeStation({ id: 'b', line: 'people', day: 1 }),
    ]
    const before = structuredClone({ stations })
    computeLayout({ stations }, opts)
    expect({ stations }).toEqual(before)
  })

  it('dayTicks: one per distinct day at x of first station with that day, ascending', () => {
    const stations = [
      makeStation({ id: 'a', line: 'tools', day: 2 }),
      makeStation({ id: 'b', line: 'tools', day: 1 }),
      makeStation({ id: 'c', line: 'tools', day: 2 }),
    ]
    const result = computeLayout({ stations }, opts)
    // sorted by day: b(day1,col0), a(day2,col1), c(day2,col2)
    expect(result.dayTicks).toHaveLength(2)
    expect(result.dayTicks[0].day).toBe(1)
    expect(result.dayTicks[1].day).toBe(2)
    // day1 first station is b => col0
    const colWidth = (1200 - 144) / 3
    expect(result.dayTicks[0].x).toBeCloseTo(72 + 0.5 * colWidth)
    // day2 first station is a => col1
    expect(result.dayTicks[1].x).toBeCloseTo(72 + 1.5 * colWidth)
  })

  it('unknown line ids in lines are ignored', () => {
    const s: MapStation = makeStation({
      id: 'u1',
      line: 'tools',
      day: 1,
      lines: ['tools', 'unknown' as LineId],
    })
    const result = computeLayout({ stations: [s] }, opts)
    const st = result.stations[0]
    expect(st.connectors).toHaveLength(0)
  })
})

import { describe, it, expect } from 'vitest'
import { computeMetroLayout, linePaths } from './metroLayout'
import type { LineId, MapStation } from '../types/map'

function st(id: string, line: LineId, day: number, lines: LineId[] = [line]): MapStation {
  return {
    id,
    name: id,
    line,
    lines,
    day,
    topic_key: id,
    roles: ['All'],
    tasks: ['Task'],
    sources: [],
    status: 'ok',
    review_reason: null,
    conflict: null,
  }
}

describe('computeMetroLayout (fixed design)', () => {
  it('always uses the same line shapes', () => {
    const a = computeMetroLayout([st('a', 'tools', 1)])
    const b = computeMetroLayout([st('b', 'people', 3), st('c', 'policies', 2)])
    expect(a.lines.map((l) => l.d)).toEqual(b.lines.map((l) => l.d))
  })

  it('puts a Tools + Policies station on the crossing', () => {
    const layout = computeMetroLayout([
      st('x', 'tools', 1),
      st('sec', 'tools', 2, ['tools', 'policies']),
      st('y', 'policies', 3),
    ])
    const sec = layout.stations.find((s) => s.id === 'sec')!
    expect(sec.atCrossing).toBe(true)
    expect([sec.x, sec.y]).toEqual([400, 310])
  })

  it('extends the line tails when a line has more stops than fit', () => {
    const many = Array.from({ length: 16 }, (_, i) => st(`t${i}`, 'tools', 1 + (i % 10)))
    const layout = computeMetroLayout(many)
    const normalTools = linePaths(false).find((l) => l.lineId === 'tools')!
    const usedTools = layout.lines.find((l) => l.lineId === 'tools')!
    expect(usedTools.length).toBeGreaterThan(normalTools.length)
    const xs = layout.stations.map((s) => `${Math.round(s.x)},${Math.round(s.y)}`)
    expect(new Set(xs).size).toBe(16) // no two stops on the same spot
  })
})

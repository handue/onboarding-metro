/**
 * MapBoard.test.tsx — Vitest + Testing Library tests for MapBoard.
 */

/// <reference types="@testing-library/jest-dom" />

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import MapBoard from './MapBoard'
import type { MapData, MapStation } from '../types/map'

// Minimal stub for computeLayout — the real one needs DOM measurements
vi.mock('../layout/computeLayout', () => ({
  computeLayout: (_map: unknown, _opts: unknown) => ({
    rails: [
      { lineId: 'tools', y: 100, x1: 80, x2: 920 },
      { lineId: 'people', y: 340, x1: 80, x2: 920 },
      { lineId: 'policies', y: 580, x1: 80, x2: 920 },
    ],
    stations: [
      {
        id: 's1',
        lineId: 'tools',
        x: 150,
        y: 100,
        column: 0,
        isInterchange: false,
        connectors: [],
      },
      {
        id: 's2',
        lineId: 'tools',
        x: 300,
        y: 100,
        column: 1,
        isInterchange: false,
        connectors: [],
      },
      {
        id: 's3',
        lineId: 'people',
        x: 300,
        y: 340,
        column: 1,
        isInterchange: true,
        connectors: [{ lineId: 'tools', y: 100 }],
      },
      {
        id: 's4',
        lineId: 'policies',
        x: 450,
        y: 580,
        column: 2,
        isInterchange: false,
        connectors: [],
      },
      {
        id: 's5',
        lineId: 'people',
        x: 600,
        y: 340,
        column: 3,
        isInterchange: false,
        connectors: [],
      },
    ],
    dayTicks: [
      { day: 1, x: 150 },
      { day: 2, x: 300 },
    ],
    columnWidth: 150,
  }),
}))

function makeStation(
  overrides: Partial<MapStation> &
    Pick<MapStation, 'id' | 'name' | 'line' | 'lines' | 'day' | 'status'>,
): MapStation {
  return {
    topic_key: overrides.id,
    roles: ['All'],
    tasks: ['Do the thing'],
    sources: [{ doc: 'manual.pdf', page: 1, quote: 'quote', match: null }],
    review_reason: null,
    conflict: null,
    ...overrides,
  }
}

const mapData: MapData = {
  version: 1,
  title: 'Test map',
  lines: [
    { id: 'tools', name: 'Tools', color: '#e55' },
    { id: 'people', name: 'People', color: '#5a5' },
    { id: 'policies', name: 'Policies', color: '#55e' },
  ],
  stations: [
    makeStation({
      id: 's1',
      name: 'Station One',
      line: 'tools',
      lines: ['tools'],
      day: 1,
      status: 'ok',
    }),
    makeStation({
      id: 's2',
      name: 'Station Two',
      line: 'tools',
      lines: ['tools'],
      day: 2,
      status: 'ok',
    }),
    makeStation({
      id: 's3',
      name: 'Station Three',
      line: 'people',
      lines: ['people', 'tools'],
      day: 2,
      status: 'needs_review',
    }),
    makeStation({
      id: 's4',
      name: 'Station Four',
      line: 'policies',
      lines: ['policies'],
      day: 3,
      status: 'ok',
    }),
    makeStation({
      id: 's5',
      name: 'Station Five',
      line: 'people',
      lines: ['people'],
      day: 4,
      status: 'ok',
    }),
  ],
  meta: {
    provider: 'sample',
    model: 'test',
    generated_at: '2026-01-01T00:00:00Z',
    sample: true,
  },
}

// Helper: build a MapConflict object
function makeConflict(resolution: null | 'a' | 'b' | 'ask_hr') {
  return {
    summary: 's',
    a: { doc: 'a.pdf', page: 1, quote: 'qa' },
    b: { doc: 'b.pdf', page: 2, quote: 'qb' },
    resolution,
  }
}

describe('MapBoard', () => {
  const onSelect = vi.fn()

  beforeEach(() => {
    onSelect.mockReset()
  })

  it('renders 5 station buttons with correct accessible names', () => {
    render(
      <MapBoard
        map={mapData}
        doneIds={new Set()}
        currentIds={{ tools: 's1' }}
        selectedId={null}
        onSelect={onSelect}
      />,
    )

    expect(screen.getAllByRole('button').length).toBe(5)
    expect(screen.getByRole('button', { name: /Station One/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Station Two/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Station Three/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Station Four/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Station Five/i })).toBeInTheDocument()
  })

  it('includes "interchange" in the aria-label for the interchange station', () => {
    render(
      <MapBoard
        map={mapData}
        doneIds={new Set()}
        currentIds={{ tools: 's1' }}
        selectedId={null}
        onSelect={onSelect}
      />,
    )

    const btn = screen.getByRole('button', { name: /Station Three/i })
    expect(btn.getAttribute('aria-label')).toContain('interchange')
  })

  it('marks exactly one station as the current stop', () => {
    render(
      <MapBoard
        map={mapData}
        doneIds={new Set()}
        currentIds={{ tools: 's1' }}
        selectedId={null}
        onSelect={onSelect}
      />,
    )

    const currentButtons = screen
      .getAllByRole('button')
      .filter((btn) => btn.getAttribute('aria-label')?.includes('current stop'))
    expect(currentButtons.length).toBe(1)
  })

  it('calls onSelect with the station id when clicked', async () => {
    const user = userEvent.setup()
    render(
      <MapBoard
        map={mapData}
        doneIds={new Set()}
        currentIds={{ tools: 's1' }}
        selectedId={null}
        onSelect={onSelect}
      />,
    )

    await user.click(screen.getByRole('button', { name: /Station Two/i }))
    expect(onSelect).toHaveBeenCalledOnce()
    expect(onSelect).toHaveBeenCalledWith('s2')
  })

  it('the map key shows Tools, People, Policies and Interchange', () => {
    const { container } = render(
      <MapBoard
        map={mapData}
        doneIds={new Set()}
        currentIds={{ tools: 's1' }}
        selectedId={null}
        onSelect={onSelect}
      />,
    )

    const keyEl = container.querySelector('ul.key') as HTMLElement
    expect(within(keyEl).getByText('Tools')).toBeInTheDocument()
    expect(within(keyEl).getByText('People')).toBeInTheDocument()
    expect(within(keyEl).getByText('Policies')).toBeInTheDocument()
    expect(within(keyEl).getByText('Interchange')).toBeInTheDocument()
  })

  it('conflict with resolution "a" shows no badge and aria-label contains "conflict resolved by HR"', () => {
    const conflictMap: MapData = {
      ...mapData,
      stations: mapData.stations.map((s) =>
        s.id === 's1' ? { ...s, status: 'conflict', conflict: makeConflict('a') } : s,
      ),
    }
    const { container } = render(
      <MapBoard
        map={conflictMap}
        doneIds={new Set()}
        currentIds={{}}
        selectedId={null}
        onSelect={vi.fn()}
      />,
    )
    const btn =
      container.querySelector('button[data-id="s1"]') ??
      screen.getByRole('button', { name: /Station One/i })
    expect(btn.querySelector('.stn-flag')).toBeNull()
    expect(btn.getAttribute('aria-label')).toContain('conflict resolved by HR')
  })

  it('conflict with resolution null renders "!" badge', () => {
    const conflictMap: MapData = {
      ...mapData,
      stations: mapData.stations.map((s) =>
        s.id === 's1' ? { ...s, status: 'conflict', conflict: makeConflict(null) } : s,
      ),
    }
    const { container } = render(
      <MapBoard
        map={conflictMap}
        doneIds={new Set()}
        currentIds={{}}
        selectedId={null}
        onSelect={vi.fn()}
      />,
    )
    const btn =
      container.querySelector('button[data-id="s1"]') ??
      screen.getByRole('button', { name: /Station One/i })
    const badge = btn.querySelector('.stn-flag')
    expect(badge).not.toBeNull()
    expect(badge!.textContent).toBe('!')
  })

  it('conflict with resolution "ask_hr" renders "!" badge', () => {
    const conflictMap: MapData = {
      ...mapData,
      stations: mapData.stations.map((s) =>
        s.id === 's1' ? { ...s, status: 'conflict', conflict: makeConflict('ask_hr') } : s,
      ),
    }
    const { container } = render(
      <MapBoard
        map={conflictMap}
        doneIds={new Set()}
        currentIds={{}}
        selectedId={null}
        onSelect={vi.fn()}
      />,
    )
    const btn =
      container.querySelector('button[data-id="s1"]') ??
      screen.getByRole('button', { name: /Station One/i })
    const badge = btn.querySelector('.stn-flag')
    expect(badge).not.toBeNull()
    expect(badge!.textContent).toBe('!')
  })
})

/**
 * ReviewDock.test.tsx — unit tests for the ReviewDock component.
 * fetch is mocked globally.
 */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { act } from 'react'
import { useMapStore } from '../store/mapStore'
import type { MapData, MapStation } from '../types/map'
import ReviewDock from './ReviewDock'

// --- helpers ---

function makeStation(overrides: Partial<MapStation>): MapStation {
  return {
    id: 'st1',
    name: 'Station One',
    line: 'tools',
    lines: ['tools'],
    day: 1,
    topic_key: 'station_one',
    roles: ['All'],
    tasks: ['Do A'],
    sources: [{ doc: 'Doc1.pdf', page: 2, quote: 'Some quote here', match: 90 }],
    status: 'ok',
    review_reason: null,
    conflict: null,
    ...overrides,
  }
}

function makeConflictStation(resolution: null | 'a' | 'b' | 'ask_hr' = null): MapStation {
  return makeStation({
    id: 'conflict1',
    name: 'Conflict Station',
    status: 'conflict',
    conflict: {
      summary: 'Two docs disagree on this',
      a: { doc: 'DocA.pdf', page: 1, quote: 'Quote from A' },
      b: { doc: 'DocB.pdf', page: 3, quote: 'Quote from B' },
      resolution,
    },
  })
}

function makeReviewStation(): MapStation {
  return makeStation({
    id: 'review1',
    name: 'Review Station',
    status: 'needs_review',
    review_reason: 'Needs human verification',
    sources: [{ doc: 'Doc1.pdf', page: 5, quote: 'Review quote', match: 70 }],
  })
}

function makeMapData(stations: MapStation[]): MapData {
  return {
    version: 1,
    title: 'Test Map',
    stations,
    lines: [
      { id: 'tools', name: 'Tools', color: '#000000' },
      { id: 'people', name: 'People', color: '#000001' },
      { id: 'policies', name: 'Policies', color: '#000002' },
    ],
    meta: {
      provider: 'sample',
      model: 'test',
      generated_at: '2026-01-01T00:00:00Z',
      sample: false,
    },
  }
}

function seedStore(mapData: MapData, dropped: string[] = []) {
  act(() => {
    useMapStore.getState().setDone(mapData, false, null, dropped)
  })
}

// Reset store between tests
beforeEach(() => {
  act(() => {
    useMapStore.getState().startOver()
  })
  vi.restoreAllMocks()
})

// --- tests ---

describe('ReviewDock', () => {
  it('shows the right counts in the summary line', () => {
    const mapData = makeMapData([
      makeStation({ id: 'ok1', status: 'ok' }),
      makeConflictStation('a'), // resolved — no unresolved warning
      { ...makeConflictStation('b'), id: 'conflict2' }, // resolved
      makeReviewStation(),
    ])
    seedStore(mapData)
    render(<ReviewDock />)

    // 4 stations · 2 conflicts · 1 to check
    expect(screen.getByText(/4 stations · 2 conflicts · 1 to check/)).toBeTruthy()
  })

  it('choosing "Use B" sets resolution and shows Resolved badge', async () => {
    const mapData = makeMapData([makeConflictStation()])
    seedStore(mapData)
    render(<ReviewDock />)

    // Pick "Use B"
    const radioB = screen.getByDisplayValue('b')
    fireEvent.click(radioB)

    // Store should have resolution = 'b'
    const updated = useMapStore.getState().mapData!.stations[0]
    expect(updated.conflict?.resolution).toBe('b')

    // Re-render picks up store update — Resolved badge should appear
    await waitFor(() => {
      expect(screen.getByText('Resolved')).toBeTruthy()
    })
  })

  it('"Looks right" turns a needs_review station to ok', () => {
    const mapData = makeMapData([makeReviewStation()])
    seedStore(mapData)
    render(<ReviewDock />)

    const btn = screen.getByRole('button', { name: /looks right/i })
    fireEvent.click(btn)

    const updated = useMapStore.getState().mapData!.stations[0]
    expect(updated.status).toBe('ok')
    expect(updated.review_reason).toBeNull()
  })

  it('renaming a station updates the store', () => {
    const mapData = makeMapData([makeReviewStation()])
    seedStore(mapData)
    render(<ReviewDock />)

    const input = screen.getByRole('textbox', { name: /rename station/i })
    fireEvent.change(input, { target: { value: 'New Name' } })
    fireEvent.blur(input)

    const updated = useMapStore.getState().mapData!.stations[0]
    expect(updated.name).toBe('New Name')
  })

  it('"Publish map" posts the map, then mode becomes newhire and publishedAt is set', async () => {
    const mapData = makeMapData([makeStation({ id: 'ok1' })])
    seedStore(mapData)

    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ published: true, stations: 1, published_at: '2026-01-01T00:00:00Z' }),
    })
    vi.stubGlobal('fetch', mockFetch)

    render(<ReviewDock />)

    const btn = screen.getByRole('button', { name: /publish map/i })
    fireEvent.click(btn)

    await waitFor(() => {
      expect(useMapStore.getState().mode).toBe('newhire')
      expect(useMapStore.getState().publishedAt).toBe('2026-01-01T00:00:00Z')
    })

    expect(mockFetch).toHaveBeenCalledWith(
      '/api/publish',
      expect.objectContaining({ method: 'POST' }),
    )
  })

  it('a 422 response shows an error and stays in admin', async () => {
    const mapData = makeMapData([makeStation({ id: 'ok1' })])
    seedStore(mapData)

    const mockFetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 422,
      json: async () => ({
        detail: [{ path: 'stations', message: 'Validation failed' }],
      }),
    })
    vi.stubGlobal('fetch', mockFetch)

    render(<ReviewDock />)

    const btn = screen.getByRole('button', { name: /publish map/i })
    fireEvent.click(btn)

    await waitFor(() => {
      expect(screen.getByText(/Validation failed/)).toBeTruthy()
    })

    expect(useMapStore.getState().mode).toBe('admin')
    expect(useMapStore.getState().publishedAt).toBeNull()
  })

  it('shows unresolved-conflict warning when a conflict has no resolution', () => {
    const mapData = makeMapData([makeConflictStation(null)])
    seedStore(mapData)
    render(<ReviewDock />)

    expect(screen.getByText(/1 conflict.*unresolved/i)).toBeTruthy()
  })

  it('does not show unresolved warning when all conflicts are resolved', async () => {
    const mapData = makeMapData([makeConflictStation('a')])
    seedStore(mapData)
    render(<ReviewDock />)

    expect(screen.queryByText(/unresolved/i)).toBeNull()
  })
})

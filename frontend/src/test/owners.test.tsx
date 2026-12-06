import { act, render, screen } from '@testing-library/react'
import { describe, expect, it, beforeEach } from 'vitest'
import { ownerOf } from '../lib/owners'
import { useMapStore } from '../store/mapStore'
import type { MapStation, Owner } from '../types/map'

// ── Helpers ──────────────────────────────────────────────────────────────────

function makeStation(
  id: string,
  line: 'tools' | 'people' | 'policies',
  owner?: Owner | null,
): MapStation {
  return {
    id,
    name: id,
    line,
    lines: [line],
    day: 1,
    topic_key: id,
    roles: ['All'],
    tasks: ['task'],
    sources: [],
    status: 'ok',
    review_reason: null,
    conflict: null,
    owner,
  }
}

function makeMapData(stations: MapStation[]) {
  return {
    version: 1 as const,
    title: 'Test',
    lines: [
      { id: 'tools' as const, name: 'Tools', color: '#000' },
      { id: 'people' as const, name: 'People', color: '#000' },
      { id: 'policies' as const, name: 'Policies', color: '#000' },
    ],
    stations,
    meta: {
      provider: 'ollama' as const,
      model: 'granite3.3:8b',
      generated_at: '2024-01-01T00:00:00Z',
      sample: false,
    },
  }
}

// ── ownerOf ───────────────────────────────────────────────────────────────────

describe('ownerOf()', () => {
  it('returns explicit owner when set', () => {
    expect(ownerOf(makeStation('s', 'tools', 'HR'))).toBe('HR')
    expect(ownerOf(makeStation('s', 'people', 'Buddy'))).toBe('Buddy')
    expect(ownerOf(makeStation('s', 'policies', 'Manager'))).toBe('Manager')
    expect(ownerOf(makeStation('s', 'tools', 'IT'))).toBe('IT')
  })

  it('falls back to IT for tools line when no owner', () => {
    expect(ownerOf(makeStation('s', 'tools'))).toBe('IT')
    expect(ownerOf(makeStation('s', 'tools', null))).toBe('IT')
  })

  it('falls back to Manager for people line when no owner', () => {
    expect(ownerOf(makeStation('s', 'people'))).toBe('Manager')
    expect(ownerOf(makeStation('s', 'people', null))).toBe('Manager')
  })

  it('falls back to HR for policies line when no owner', () => {
    expect(ownerOf(makeStation('s', 'policies'))).toBe('HR')
    expect(ownerOf(makeStation('s', 'policies', null))).toBe('HR')
  })
})

// ── setOwner ──────────────────────────────────────────────────────────────────

describe('setOwner()', () => {
  beforeEach(() => {
    useMapStore.setState({ mapData: null, reviewer: 'All' })
  })

  it('changes only the target station', () => {
    const s1 = makeStation('s1', 'tools')
    const s2 = makeStation('s2', 'people')
    act(() => {
      useMapStore.setState({ mapData: makeMapData([s1, s2]) })
      useMapStore.getState().setOwner('s1', 'HR')
    })
    const stations = useMapStore.getState().mapData!.stations
    expect(stations.find((s) => s.id === 's1')!.owner).toBe('HR')
    expect(stations.find((s) => s.id === 's2')!.owner).toBeUndefined()
  })
})

// ── setReviewer / setDone resets reviewer ─────────────────────────────────────

describe('reviewer reset', () => {
  beforeEach(() => {
    useMapStore.setState({ reviewer: 'All' })
  })

  it('setReviewer changes reviewer', () => {
    act(() => {
      useMapStore.getState().setReviewer('IT')
    })
    expect(useMapStore.getState().reviewer).toBe('IT')
  })

  it('setDone resets reviewer to All', () => {
    act(() => {
      useMapStore.setState({ reviewer: 'Manager' })
      useMapStore.getState().setDone(makeMapData([makeStation('s1', 'tools')]), false, null)
    })
    expect(useMapStore.getState().reviewer).toBe('All')
  })

  it('startOver resets reviewer to All', () => {
    act(() => {
      useMapStore.setState({ reviewer: 'HR' })
      useMapStore.getState().startOver()
    })
    expect(useMapStore.getState().reviewer).toBe('All')
  })
})

// ── ReviewDock: caption when reviewer is IT ───────────────────────────────────

describe('ReviewDock with reviewer=IT', () => {
  it('shows "1 of 3 steps are yours" when reviewer is IT and 1 of 3 stations is IT-owned', async () => {
    const stations = [
      makeStation('s1', 'tools', 'HR'), // HR
      makeStation('s2', 'tools', 'IT'), // IT → 1
      makeStation('s3', 'people'), // no owner → Manager (line fallback)
    ]
    act(() => {
      useMapStore.setState({
        view: 'map',
        mapData: makeMapData(stations),
        isSampleData: false,
        sampleReason: null,
        dropped: [],
        evalSummary: null,
        reviewer: 'IT',
      })
    })

    const { default: ReviewDock } = await import('../components/ReviewDock')
    render(<ReviewDock />)

    expect(screen.getByText(/1 of 3 steps are yours/)).toBeInTheDocument()
  })
})

// ── StationPanel: shows "Owner: Hiring manager" for a people station ──────────

describe('StationPanel owner badge', () => {
  it('shows "Owner: Hiring manager" for an un-owned people station', async () => {
    const station = makeStation('s1', 'people')

    const { default: StationPanel } = await import('../components/StationPanel')
    render(
      <StationPanel
        station={station}
        stopIndex={1}
        stopCount={1}
        isDone={false}
        isCurrent={true}
        checked={[false]}
        onToggle={() => {}}
        onComplete={() => {}}
      />,
    )

    expect(screen.getByText('Owner: Hiring manager')).toBeInTheDocument()
  })
})

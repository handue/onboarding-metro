/**
 * StationPanel.test.tsx — tests for StationPanel component and progressStore.
 */

/// <reference types="@testing-library/jest-dom" />

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, act } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import StationPanel from './StationPanel'
import { useProgressStore } from '../store/progressStore'
import type { MapStation } from '../types/map'

function makeStation(overrides: Partial<MapStation> = {}): MapStation {
  return {
    id: 'st1',
    name: 'Test Station',
    line: 'tools',
    lines: ['tools'],
    day: 1,
    topic_key: 'st1',
    roles: ['All'],
    tasks: ['Task one', 'Task two', 'Task three'],
    sources: [{ doc: 'manual.pdf', page: 3, quote: 'some quote text', match: 85 }],
    status: 'ok',
    review_reason: null,
    conflict: null,
    ...overrides,
  }
}

const defaultProps = {
  stopIndex: 1,
  stopCount: 5,
  isDone: false,
  isCurrent: true,
  onToggle: vi.fn(),
  onComplete: vi.fn(),
}

beforeEach(() => {
  defaultProps.onToggle.mockReset?.()
  defaultProps.onComplete.mockReset?.()
})

describe('StationPanel — button disabled/enabled', () => {
  it('button is disabled when no tasks are checked', () => {
    render(
      <StationPanel {...defaultProps} station={makeStation()} checked={[false, false, false]} />,
    )
    expect(screen.getByRole('button', { name: /mark station complete/i })).toBeDisabled()
  })

  it('button is disabled when only some tasks are checked', () => {
    render(
      <StationPanel {...defaultProps} station={makeStation()} checked={[true, false, false]} />,
    )
    expect(screen.getByRole('button', { name: /mark station complete/i })).toBeDisabled()
  })

  it('button is enabled when all 3 tasks are checked', () => {
    render(<StationPanel {...defaultProps} station={makeStation()} checked={[true, true, true]} />)
    expect(screen.getByRole('button', { name: /mark station complete/i })).toBeEnabled()
  })

  it('calls onComplete when button is clicked with all tasks checked', async () => {
    const onComplete = vi.fn()
    const user = userEvent.setup()
    render(
      <StationPanel
        {...defaultProps}
        station={makeStation()}
        checked={[true, true, true]}
        onComplete={onComplete}
      />,
    )
    await user.click(screen.getByRole('button', { name: /mark station complete/i }))
    expect(onComplete).toHaveBeenCalledOnce()
  })
})

describe('StationPanel — needs_review', () => {
  it('shows the review reason', () => {
    render(
      <StationPanel
        {...defaultProps}
        station={makeStation({ status: 'needs_review', review_reason: 'Check with manager' })}
        checked={[false, false, false]}
      />,
    )
    expect(screen.getByText(/Check with manager/i)).toBeInTheDocument()
  })
})

describe('StationPanel — conflict', () => {
  it('shows "Confirm with HR" badge', () => {
    render(
      <StationPanel
        {...defaultProps}
        station={makeStation({
          status: 'conflict',
          conflict: {
            summary: 'Policy disagreement',
            a: { doc: 'handbook.pdf', page: 2, quote: 'Text from handbook' },
            b: { doc: 'policy.pdf', page: 7, quote: 'Text from policy' },
            resolution: null,
          },
        })}
        checked={[false, false, false]}
      />,
    )
    expect(screen.getByText(/Confirm with HR/i)).toBeInTheDocument()
  })

  it('shows both doc references', () => {
    render(
      <StationPanel
        {...defaultProps}
        station={makeStation({
          status: 'conflict',
          conflict: {
            summary: 'Policy disagreement',
            a: { doc: 'handbook.pdf', page: 2, quote: 'Text from handbook' },
            b: { doc: 'policy.pdf', page: 7, quote: 'Text from policy' },
            resolution: null,
          },
        })}
        checked={[false, false, false]}
      />,
    )
    expect(screen.getByText(/handbook\.pdf/i)).toBeInTheDocument()
    expect(screen.getByText(/policy\.pdf/i)).toBeInTheDocument()
  })
})

describe('StationPanel — match null', () => {
  it('shows "match not computed" when match is null', () => {
    render(
      <StationPanel
        {...defaultProps}
        station={makeStation({
          sources: [{ doc: 'manual.pdf', page: 1, quote: 'some text', match: null }],
        })}
        checked={[false, false, false]}
      />,
    )
    expect(screen.getByText(/match not computed/i)).toBeInTheDocument()
  })
})

describe('progressStore — syncMap clears progress on new key', () => {
  beforeEach(() => {
    // Reset store state before each test
    act(() => {
      useProgressStore.getState().reset()
    })
  })

  it('syncMap with the same key keeps existing progress', () => {
    const fakeMap = {
      stations: [],
      meta: { generated_at: '2026-01-01T00:00:00Z', sample: false },
    } as any

    act(() => {
      useProgressStore.getState().syncMap(fakeMap)
      useProgressStore.getState().completeStation('s1')
    })

    act(() => {
      useProgressStore.getState().syncMap(fakeMap)
    })

    expect(useProgressStore.getState().done).toContain('s1')
  })

  it('syncMap with a new key clears checked and done', () => {
    const mapA = {
      stations: [],
      meta: { generated_at: '2026-01-01T00:00:00Z', sample: false },
    } as any
    const mapB = {
      stations: [],
      meta: { generated_at: '2026-06-01T00:00:00Z', sample: false },
    } as any

    act(() => {
      useProgressStore.getState().syncMap(mapA)
      useProgressStore.getState().completeStation('s1')
      useProgressStore.getState().toggleTask('s1', 0, 2)
    })

    act(() => {
      useProgressStore.getState().syncMap(mapB)
    })

    const state = useProgressStore.getState()
    expect(state.done).toHaveLength(0)
    expect(Object.keys(state.checked)).toHaveLength(0)
    expect(state.mapKey).toBe('2026-06-01T00:00:00Z')
  })
})

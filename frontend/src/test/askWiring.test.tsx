/**
 * Tests for the "Ask the guides" button wiring in MapView (new-hire dock).
 */

import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useMapStore } from '../store/mapStore'
import { useAskStore } from '../store/askStore'
import type { MapData } from '../types/map'
import MapView from '../components/MapView'

// Stub fetch so nothing hits the network (returns a never-resolving promise)
globalThis.fetch = vi.fn(() => new Promise(() => {})) as unknown as typeof fetch

/** Minimal two-station MapData for testing. */
function makeMapData(): MapData {
  return {
    version: 1,
    title: 'Test Route',
    lines: [
      { id: 'tools', name: 'Tools', color: '#2457D6' },
      { id: 'people', name: 'People', color: '#C2480A' },
      { id: 'policies', name: 'Policies', color: '#0B7D6E' },
    ],
    stations: [
      {
        id: 's1',
        name: 'Laptop Setup',
        line: 'tools',
        lines: ['tools'],
        day: 1,
        topic_key: 'laptop_setup',
        roles: ['All'],
        tasks: ['Configure laptop'],
        sources: [
          { doc: 'IT_Setup_Guide.pdf', page: 1, quote: 'Configure your laptop', match: 95 },
        ],
        status: 'ok',
        review_reason: null,
        conflict: null,
      },
      {
        id: 's2',
        name: 'Meet the Team',
        line: 'people',
        lines: ['people'],
        day: 2,
        topic_key: 'meet_team',
        roles: ['All'],
        tasks: ['Attend standup'],
        sources: [
          { doc: 'Team_Directory.pdf', page: 1, quote: 'Join the daily standup', match: 88 },
        ],
        status: 'ok',
        review_reason: null,
        conflict: null,
      },
    ],
    meta: {
      provider: 'ollama',
      model: 'granite3.3:8b',
      generated_at: '2024-01-01T00:00:00Z',
      sample: false,
    },
  }
}

beforeEach(() => {
  localStorage.clear()
  act(() => {
    useMapStore.setState({ view: 'map', mode: 'newhire', mapData: makeMapData() })
  })
})

afterEach(() => {
  localStorage.clear()
  vi.clearAllMocks()
})

describe('Ask the guides wiring', () => {
  it('shows the Ask button and opens the panel on click', async () => {
    const user = userEvent.setup()
    render(<MapView />)

    const askBtn = screen.getByRole('button', { name: /ask the guides/i })
    expect(askBtn).toBeInTheDocument()

    await user.click(askBtn)

    // Panel heading appears (level 2)
    expect(screen.getByRole('heading', { level: 2, name: /ask the guides/i })).toBeInTheDocument()
    // The open button is gone
    expect(screen.queryByRole('button', { name: /ask the guides/i })).toBeNull()
  })

  it('closes the panel and brings the button back', async () => {
    const user = userEvent.setup()
    render(<MapView />)

    await user.click(screen.getByRole('button', { name: /ask the guides/i }))
    expect(screen.getByRole('heading', { level: 2, name: /ask the guides/i })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /close/i }))

    expect(screen.getByRole('button', { name: /ask the guides/i })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { level: 2, name: /ask the guides/i })).toBeNull()
  })

  it('shows the speech bubble once, then keeps it tucked away', () => {
    vi.useFakeTimers()
    try {
      const { container } = render(<MapView />)
      const spot = () => container.querySelector('.ask-spot')

      expect(spot()).not.toHaveClass('is-tucked')
      act(() => {
        vi.advanceTimersByTime(8000)
      })
      expect(spot()).toHaveClass('is-tucked')
      // The train is still the button while the bubble is away
      expect(screen.getByRole('button', { name: /ask the guides/i })).toBeInTheDocument()
      act(() => {
        vi.advanceTimersByTime(60000)
      })
      expect(spot()).toHaveClass('is-tucked')
    } finally {
      vi.useRealTimers()
    }
  })

  it('keeps the bubble tucked after the panel is closed', async () => {
    const user = userEvent.setup()
    const { container } = render(<MapView />)

    await user.click(screen.getByRole('button', { name: /ask the guides/i }))
    await user.click(screen.getByRole('button', { name: /close/i }))

    expect(container.querySelector('.ask-spot')).toHaveClass('is-tucked')
  })

  it('closes the panel when mode switches to admin', async () => {
    const user = userEvent.setup()
    render(<MapView />)

    await user.click(screen.getByRole('button', { name: /ask the guides/i }))
    expect(screen.getByRole('heading', { level: 2, name: /ask the guides/i })).toBeInTheDocument()

    act(() => {
      useMapStore.setState({ mode: 'admin' })
    })

    // Panel heading gone; ReviewDock is shown instead
    expect(screen.queryByRole('heading', { level: 2, name: /ask the guides/i })).toBeNull()
  })

  it('panel stays closed when switching to admin and back to newhire', async () => {
    const user = userEvent.setup()
    render(<MapView />)

    await user.click(screen.getByRole('button', { name: /ask the guides/i }))
    expect(screen.getByRole('heading', { level: 2, name: /ask the guides/i })).toBeInTheDocument()

    // Switch to admin — panel should close
    act(() => {
      useMapStore.setState({ mode: 'admin' })
    })
    expect(screen.queryByRole('heading', { level: 2, name: /ask the guides/i })).toBeNull()

    // Switch back to newhire — Ask button should be shown, not the panel
    act(() => {
      useMapStore.setState({ mode: 'newhire' })
    })
    expect(screen.getByRole('button', { name: /ask the guides/i })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { level: 2, name: /ask the guides/i })).toBeNull()
  })

  it('Escape closes the panel and brings the Ask button back', async () => {
    const user = userEvent.setup()
    render(<MapView />)

    await user.click(screen.getByRole('button', { name: /ask the guides/i }))
    expect(screen.getByRole('heading', { level: 2, name: /ask the guides/i })).toBeInTheDocument()

    // Press Escape while focus is inside the panel (e.g. on the input)
    const input = screen.getByPlaceholderText(/ask about any step/i)
    await user.type(input, '{Escape}')

    expect(screen.queryByRole('heading', { level: 2, name: /ask the guides/i })).toBeNull()
    expect(screen.getByRole('button', { name: /ask the guides/i })).toBeInTheDocument()
  })

  it('new mapData clears the chat', async () => {
    const user = userEvent.setup()
    render(<MapView />)

    // Open the panel and ask a question
    await user.click(screen.getByRole('button', { name: /ask the guides/i }))
    await user.type(screen.getByPlaceholderText(/ask about any step/i), 'What is VPN?')
    await user.click(screen.getByRole('button', { name: /^ask$/i }))

    // The user message should be in the store
    expect(useAskStore.getState().messages.length).toBeGreaterThan(0)

    // Set new mapData — should clear the store
    act(() => {
      useMapStore.setState({ mapData: { ...makeMapData(), title: 'New Map' } })
    })

    expect(useAskStore.getState().messages).toHaveLength(0)
    expect(useAskStore.getState().pending).toBe(false)
  })
})

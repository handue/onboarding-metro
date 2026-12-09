import { describe, it, expect, vi, beforeEach } from 'vitest'
import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { askGuides } from '../lib/ask'
import type { AskResult } from '../lib/ask'
import { useAskStore } from '../store/askStore'
import { useMapStore } from '../store/mapStore'
import type { MapStation, Role } from '../types/map'

// ── Helpers ───────────────────────────────────────────────────────────────────

function makeStation(
  id: string,
  day: number,
  doc: string,
  label?: string,
  roles: Role[] = ['All'],
): MapStation {
  return {
    id,
    name: id,
    line: 'tools',
    lines: ['tools'],
    day,
    topic_key: id,
    label: label ?? null,
    roles,
    tasks: ['task'],
    sources: [{ doc, page: 1, quote: 'quote', match: null }],
    status: 'ok',
    review_reason: null,
    conflict: null,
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

const baseResult: AskResult = {
  found: true,
  answer: 'Here is your answer.',
  sources: [
    { doc: 'IT_Setup.pdf', page: 1, quote: 'Set up your laptop', match: 95, hr_confirmed: false },
  ],
  owner: 'IT',
  station: 'Laptop Setup',
  confirm_with_hr: [],
  note: 'Check with IT for details.',
}

// ── askGuides ─────────────────────────────────────────────────────────────────

describe('askGuides', () => {
  it('posts the question and returns the result', async () => {
    const fakeFetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => baseResult,
    } as unknown as Response)

    const result = await askGuides('What is the VPN?', fakeFetch)
    expect(fakeFetch).toHaveBeenCalledWith(
      '/api/ask',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ question: 'What is the VPN?' }),
      }),
    )
    expect(result).toEqual(baseResult)
  })

  it('throws on a 500 response', async () => {
    const fakeFetch = vi.fn().mockResolvedValue({
      ok: false,
      json: async () => ({}),
    } as unknown as Response)

    await expect(askGuides('test', fakeFetch)).rejects.toThrow('unreachable')
  })
})

// ── askStore ──────────────────────────────────────────────────────────────────

beforeEach(() => {
  useAskStore.setState({ messages: [], pending: false })
})

describe('askStore', () => {
  it('adds me + bot messages and pending toggles', async () => {
    const fakeFetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => baseResult,
    } as unknown as Response)

    await act(async () => {
      await useAskStore.getState().ask('What is the VPN?', fakeFetch)
    })

    const { messages, pending } = useAskStore.getState()
    expect(pending).toBe(false)
    expect(messages).toHaveLength(2)
    expect(messages[0]).toMatchObject({ who: 'me', text: 'What is the VPN?' })
    expect(messages[1]).toMatchObject({ who: 'bot', text: baseResult.answer })
  })

  it('shows error text on rejected fetch', async () => {
    const fakeFetch = vi.fn().mockRejectedValue(new Error('network'))

    await act(async () => {
      await useAskStore.getState().ask('question', fakeFetch)
    })

    const { messages } = useAskStore.getState()
    expect(messages[1]).toMatchObject({
      who: 'bot',
      text: "The guides couldn't be reached. Try again in a moment.",
    })
  })

  it('ignores empty questions', async () => {
    const fakeFetch = vi.fn()

    await act(async () => {
      await useAskStore.getState().ask('   ', fakeFetch)
    })

    expect(useAskStore.getState().messages).toHaveLength(0)
    expect(fakeFetch).not.toHaveBeenCalled()
  })

  it('ignores calls while pending', async () => {
    const fakeFetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => baseResult,
    } as unknown as Response)

    useAskStore.setState({ pending: true })
    await act(async () => {
      await useAskStore.getState().ask('question', fakeFetch)
    })
    expect(fakeFetch).not.toHaveBeenCalled()
  })

  it('clear() during a pending ask drops the late answer', async () => {
    let resolveFetch!: (v: Response) => void
    const fakeFetch = vi.fn().mockReturnValue(
      new Promise<Response>((res) => {
        resolveFetch = res
      }),
    )

    // Start an ask (but don't await — the fetch is unresolved)
    const askPromise = useAskStore.getState().ask('question', fakeFetch)

    // clear() while the ask is in-flight
    useAskStore.getState().clear()
    expect(useAskStore.getState().messages).toHaveLength(0)
    expect(useAskStore.getState().pending).toBe(false)

    // Now resolve the fetch — the late answer must be dropped
    await act(async () => {
      resolveFetch({ ok: true, json: async () => baseResult } as unknown as Response)
      await askPromise
    })

    expect(useAskStore.getState().messages).toHaveLength(0)
    expect(useAskStore.getState().pending).toBe(false)
  })
})

// ── AskPanel ──────────────────────────────────────────────────────────────────

describe('AskPanel', () => {
  async function getPanel() {
    const { default: AskPanel } = await import('../components/AskPanel')
    return AskPanel
  }

  it('subtitle counts distinct docs', async () => {
    useMapStore.setState({
      mapData: makeMapData([
        makeStation('s1', 1, 'Guide_A.pdf'),
        makeStation('s2', 2, 'Guide_B.pdf'),
        makeStation('s3', 3, 'Guide_A.pdf'), // same doc, should not count twice
      ]),
    })

    const AskPanel = await getPanel()
    render(<AskPanel onClose={() => {}} />)
    expect(screen.getByText(/Answers only from your 2 guides/)).toBeInTheDocument()
  })

  it('shows three suggestions in day order', async () => {
    useMapStore.setState({
      role: 'All',
      mapData: makeMapData([
        makeStation('Setup', 3, 'a.pdf', 'Setup lbl'),
        makeStation('Welcome', 1, 'b.pdf', 'Welcome lbl'),
        makeStation('Laptop', 2, 'c.pdf', 'Laptop lbl'),
        makeStation('Benefits', 4, 'd.pdf', 'Benefits lbl'),
      ]),
    })

    const AskPanel = await getPanel()
    render(<AskPanel onClose={() => {}} />)

    const chips = screen.getAllByRole('button', { name: /What do I need for/ })
    expect(chips).toHaveLength(3)
    expect(chips[0]).toHaveTextContent('What do I need for "Welcome"?')
    expect(chips[1]).toHaveTextContent('What do I need for "Laptop"?')
    expect(chips[2]).toHaveTextContent('What do I need for "Setup"?')
  })

  it('suggestions skip stations not on the role route and use the full name', async () => {
    useMapStore.setState({
      role: 'Engineer',
      mapData: makeMapData([
        makeStation('All Station', 1, 'a.pdf', 'All lbl', ['All']),
        makeStation('Engineer Only', 2, 'b.pdf', 'Eng lbl', ['Engineer']),
        makeStation('Sales Only', 3, 'c.pdf', 'c.pdf', ['Sales']),
      ]),
    })

    const AskPanel = await getPanel()
    render(<AskPanel onClose={() => {}} />)

    const chips = screen.getAllByRole('button', { name: /What do I need for/ })
    expect(chips).toHaveLength(2)
    expect(chips[0]).toHaveTextContent('What do I need for "All Station"?')
    expect(chips[1]).toHaveTextContent('What do I need for "Engineer Only"?')
    // Sales-only station must not appear
    expect(screen.queryByText(/Sales Only/)).toBeNull()
  })

  it('submitting renders the answer with page 1 and a View original link', async () => {
    useAskStore.setState({ messages: [], pending: false })
    useMapStore.setState({ mapData: makeMapData([makeStation('s1', 1, 'IT_Setup.pdf')]) })

    // Pre-populate the store with the answer so render shows it
    await act(async () => {
      await useAskStore.getState().ask(
        'How do I set up my laptop?',
        vi.fn().mockResolvedValue({
          ok: true,
          json: async () => baseResult,
        } as unknown as Response),
      )
    })

    const AskPanel = await getPanel()
    render(<AskPanel onClose={() => {}} />)

    expect(screen.getByText('Here is your answer.')).toBeInTheDocument()
    expect(screen.getByText(/page 1/)).toBeInTheDocument()

    const link = screen.getByRole('link', { name: 'View original' })
    expect(link.getAttribute('href')).toContain('page=1')
  })

  it('renders not-found with "IT can help with Laptop"', async () => {
    useAskStore.setState({ messages: [], pending: false })
    useMapStore.setState({ mapData: null })

    const notFoundResult: AskResult = {
      found: false,
      answer: 'I could not find an answer.',
      sources: [],
      owner: 'IT',
      station: 'Laptop',
      confirm_with_hr: [],
      note: '',
    }

    await act(async () => {
      await useAskStore.getState().ask(
        'Laptop setup?',
        vi.fn().mockResolvedValue({
          ok: true,
          json: async () => notFoundResult,
        } as unknown as Response),
      )
    })

    const AskPanel = await getPanel()
    render(<AskPanel onClose={() => {}} />)

    // text is split between <span> and text node — use a container query
    expect(
      screen.getByText(
        (_, el) =>
          el?.className === 'ask-owner' && /IT can help with Laptop/.test(el.textContent ?? ''),
      ),
    ).toBeInTheDocument()
  })

  it('renders confirm_with_hr line', async () => {
    useAskStore.setState({ messages: [], pending: false })
    useMapStore.setState({ mapData: null })

    const confirmResult: AskResult = {
      found: true,
      answer: 'The policy is X.',
      sources: [],
      owner: 'HR',
      station: null,
      confirm_with_hr: ['vacation policy', 'remote work'],
      note: '',
    }

    await act(async () => {
      await useAskStore.getState().ask(
        'What is the vacation policy?',
        vi.fn().mockResolvedValue({
          ok: true,
          json: async () => confirmResult,
        } as unknown as Response),
      )
    })

    const AskPanel = await getPanel()
    render(<AskPanel onClose={() => {}} />)

    expect(
      screen.getByText(/HR hasn't settled vacation policy, remote work yet/),
    ).toBeInTheDocument()
  })

  it('renders "Differs" badge and note in ask-confirm for a differing source', async () => {
    useAskStore.setState({ messages: [], pending: false })
    useMapStore.setState({ mapData: null })

    const differingResult: AskResult = {
      found: true,
      answer: 'You should provide 5 days notice.',
      sources: [
        {
          doc: 'Benefits_Overview.pdf',
          page: 2,
          quote: 'provide a minimum of 5 business days notice',
          match: 95,
          hr_confirmed: false,
          differs: false,
        },
        {
          doc: 'Employee_Handbook.pdf',
          page: 3,
          quote: 'notify your manager at least 3 days in advance',
          match: 92,
          hr_confirmed: false,
          differs: true,
        },
      ],
      owner: 'HR',
      station: null,
      confirm_with_hr: [],
      note: 'Your guides differ on this. Confirm with HR before you act on it.',
    }

    await act(async () => {
      await useAskStore.getState().ask(
        'How much notice for planned absences?',
        vi.fn().mockResolvedValue({
          ok: true,
          json: async () => differingResult,
        } as unknown as Response),
      )
    })

    const AskPanel = await getPanel()
    render(<AskPanel onClose={() => {}} />)

    expect(screen.getByText('Differs')).toBeInTheDocument()
    const confirms = document.querySelectorAll('.ask-confirm')
    const noteConfirm = Array.from(confirms).find((el) =>
      el.textContent?.includes('Your guides differ on this'),
    )
    expect(noteConfirm).toBeTruthy()
    expect(document.querySelector('.ask-note')).toBeNull()
  })

  it('Close calls onClose', async () => {
    useMapStore.setState({ mapData: null })
    const onClose = vi.fn()

    const AskPanel = await getPanel()
    render(<AskPanel onClose={onClose} />)

    await act(async () => {
      await userEvent.click(screen.getByRole('button', { name: 'Close' }))
    })

    expect(onClose).toHaveBeenCalledOnce()
  })
})

// ── TrainBuddy ────────────────────────────────────────────────────────────────

describe('TrainBuddy', () => {
  it('renders an svg with class tb', async () => {
    const { default: TrainBuddy } = await import('../components/TrainBuddy')
    const { container } = render(<TrainBuddy />)
    const svg = container.querySelector('svg')
    expect(svg).not.toBeNull()
    expect(svg?.classList.contains('tb')).toBe(true)
    expect(svg?.classList.contains('tb-busy')).toBe(false)
  })

  it('renders class tb-busy when busy', async () => {
    const { default: TrainBuddy } = await import('../components/TrainBuddy')
    const { container } = render(<TrainBuddy busy />)
    const svg = container.querySelector('svg')
    expect(svg?.classList.contains('tb-busy')).toBe(true)
  })
})

/**
 * Tests for progressSync helpers, InsightsCard, and progressStore.reset.
 */

import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { buildReport, sendProgress } from '../lib/progressSync'
import { useProgressStore } from '../store/progressStore'
import { useMapStore } from '../store/mapStore'

// ── buildReport ───────────────────────────────────────────────────────────────

describe('buildReport()', () => {
  it('filters done to routeIds only', () => {
    const report = buildReport({
      hireId: 'h1',
      name: 'Alice',
      role: 'All',
      start: '2025-01-06',
      calDay: 3,
      routeIds: ['s1', 's2'],
      done: ['s1', 's3'],
      late: new Set(),
    })
    expect(report.done).toEqual(['s1'])
    expect(report.done).not.toContain('s3')
  })

  it('trims the name', () => {
    const report = buildReport({
      hireId: 'h1',
      name: '  Bob  ',
      role: 'All',
      start: '2025-01-06',
      calDay: 1,
      routeIds: ['s1'],
      done: [],
      late: new Set(),
    })
    expect(report.name).toBe('Bob')
  })

  it('converts late Set to array filtered to route', () => {
    const report = buildReport({
      hireId: 'h1',
      name: 'Carol',
      role: 'All',
      start: '2025-01-06',
      calDay: 5,
      routeIds: ['s1', 's2'],
      done: [],
      late: new Set(['s1', 's99']),
    })
    expect(report.late).toEqual(['s1'])
  })
})

// ── sendProgress ──────────────────────────────────────────────────────────────

describe('sendProgress()', () => {
  it('returns true on a successful fetch', async () => {
    const mockFetch = vi.fn().mockResolvedValue({ ok: true })
    const body = buildReport({
      hireId: 'h1',
      name: 'Alice',
      role: 'All',
      start: '2025-01-06',
      calDay: 1,
      routeIds: ['s1'],
      done: ['s1'],
      late: new Set(),
    })
    const result = await sendProgress(body, mockFetch as unknown as typeof fetch)
    expect(result).toBe(true)
  })

  it('returns false when fetch rejects', async () => {
    const mockFetch = vi.fn().mockRejectedValue(new Error('Network down'))
    const body = buildReport({
      hireId: 'h1',
      name: 'Alice',
      role: 'All',
      start: '2025-01-06',
      calDay: 1,
      routeIds: ['s1'],
      done: [],
      late: new Set(),
    })
    const result = await sendProgress(body, mockFetch as unknown as typeof fetch)
    expect(result).toBe(false)
  })

  it('returns false when res.ok is false', async () => {
    const mockFetch = vi.fn().mockResolvedValue({ ok: false })
    const body = buildReport({
      hireId: 'h1',
      name: 'Alice',
      role: 'All',
      start: '2025-01-06',
      calDay: 1,
      routeIds: [],
      done: [],
      late: new Set(),
    })
    const result = await sendProgress(body, mockFetch as unknown as typeof fetch)
    expect(result).toBe(false)
  })
})

// ── InsightsCard ──────────────────────────────────────────────────────────────

const SAMPLE_INSIGHTS = {
  hires: 4,
  stuck: [
    {
      id: 's1',
      name: 'Laptop Setup',
      owner: 'IT',
      day: 1,
      late: 2,
      done: 4,
      quote: 'q',
      doc: 'd',
      page: 1,
    },
    {
      id: 's2',
      name: 'Meet Manager',
      owner: 'Manager',
      day: 2,
      late: 1,
      done: 3,
      quote: 'q',
      doc: 'd',
      page: 2,
    },
  ],
  owners: { IT: 2, Manager: 1 },
}

describe('InsightsCard', () => {
  beforeEach(() => {
    useMapStore.setState({ reviewer: 'All', publishedAt: '2025-01-01T00:00:00Z' })
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => SAMPLE_INSIGHTS,
      }),
    )
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('renders rows and caption from stubbed GET', async () => {
    const { default: InsightsCard } = await import('../components/InsightsCard')
    render(<InsightsCard />)

    await waitFor(() => {
      expect(screen.getByText(/From the progress of 4 new hire/i)).toBeInTheDocument()
    })
    expect(screen.getByText('Laptop Setup')).toBeInTheDocument()
    expect(screen.getByText('Meet Manager')).toBeInTheDocument()
  })

  it('reviewer IT hides a Manager row', async () => {
    useMapStore.setState({ reviewer: 'IT', publishedAt: '2025-01-01T00:00:00Z' })

    const { default: InsightsCard } = await import('../components/InsightsCard')
    render(<InsightsCard />)

    await waitFor(() => {
      expect(screen.getByText('Laptop Setup')).toBeInTheDocument()
    })
    expect(screen.queryByText('Meet Manager')).not.toBeInTheDocument()
  })

  it('clicking Summarize shows summary and note', async () => {
    const user = userEvent.setup()
    const summaryInsights = {
      ...SAMPLE_INSIGHTS,
      summary: 'New hires struggle with Laptop Setup on day 1.',
      summary_note: 'Based on 4 hires.',
    }
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce({ ok: true, json: async () => SAMPLE_INSIGHTS })
        .mockResolvedValueOnce({ ok: true, json: async () => summaryInsights }),
    )

    const { default: InsightsCard } = await import('../components/InsightsCard')
    render(<InsightsCard />)

    await waitFor(() => {
      expect(screen.getByText(/From the progress/i)).toBeInTheDocument()
    })

    const btn = screen.getByRole('button', { name: /Summarize with IBM Granite/i })
    await user.click(btn)

    await waitFor(() => {
      expect(screen.getByText('New hires struggle with Laptop Setup on day 1.')).toBeInTheDocument()
      expect(screen.getByText('Based on 4 hires.')).toBeInTheDocument()
    })
  })

  it('hires 0 shows the empty text', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ hires: 0, stuck: [], owners: {} }),
      }),
    )

    const { default: InsightsCard } = await import('../components/InsightsCard')
    render(<InsightsCard />)

    await waitFor(() => {
      expect(screen.getByText(/No progress yet/i)).toBeInTheDocument()
    })
    // Summarize button should not be shown when hires is 0
    expect(screen.queryByRole('button', { name: /Summarize/i })).not.toBeInTheDocument()
  })

  it('shows error caption on fetch failure', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('Network error')))

    const { default: InsightsCard } = await import('../components/InsightsCard')
    render(<InsightsCard />)

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Could not load progress.')
    })
  })

  it('after summarizing, Download PDF button POSTs correctly and triggers download', async () => {
    const user = userEvent.setup()
    const summaryInsights = {
      ...SAMPLE_INSIGHTS,
      summary: 'Hires struggle.',
      summary_note: 'Based on 4.',
    }
    const pdfBlob = new Blob(['%PDF'], { type: 'application/pdf' })
    const mockHeaders = new Map([
      ['Content-Disposition', 'attachment; filename="onboarding-report-2026-12-08.pdf"'],
    ])
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce({ ok: true, json: async () => SAMPLE_INSIGHTS })
        .mockResolvedValueOnce({ ok: true, json: async () => summaryInsights })
        .mockResolvedValueOnce({
          ok: true,
          headers: { get: (k: string) => mockHeaders.get(k) ?? null },
          blob: async () => pdfBlob,
        }),
    )
    const fakeUrl = 'blob:http://localhost/fake-url'
    vi.stubGlobal('URL', {
      createObjectURL: vi.fn().mockReturnValue(fakeUrl),
      revokeObjectURL: vi.fn(),
    })
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})

    const { default: InsightsCard } = await import('../components/InsightsCard')
    render(<InsightsCard />)

    await waitFor(() => {
      expect(screen.getByText(/From the progress/i)).toBeInTheDocument()
    })

    await user.click(screen.getByRole('button', { name: /Summarize with IBM Granite/i }))
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Download PDF report/i })).toBeInTheDocument()
    })

    await user.click(screen.getByRole('button', { name: /Download PDF report/i }))

    await waitFor(() => {
      expect((fetch as ReturnType<typeof vi.fn>).mock.calls[2][0]).toBe('/api/insights/report')
    })
    const [, fetchInit] = (fetch as ReturnType<typeof vi.fn>).mock.calls[2] as [string, RequestInit]
    expect(JSON.parse(fetchInit.body as string)).toEqual({
      summary: 'Hires struggle.',
      summary_note: 'Based on 4.',
    })
    expect(URL.createObjectURL).toHaveBeenCalledWith(pdfBlob)
    await waitFor(() => {
      expect(clickSpy).toHaveBeenCalled()
    })
    const anchor = clickSpy.mock.instances[0] as HTMLAnchorElement
    expect(anchor.download).toBe('onboarding-report-2026-12-08.pdf')

    clickSpy.mockRestore()
  })

  it('a failed report response shows the error message', async () => {
    const user = userEvent.setup()
    const summaryInsights = {
      ...SAMPLE_INSIGHTS,
      summary: 'Hires struggle.',
      summary_note: 'Based on 4.',
    }
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce({ ok: true, json: async () => SAMPLE_INSIGHTS })
        .mockResolvedValueOnce({ ok: true, json: async () => summaryInsights })
        .mockResolvedValueOnce({ ok: false }),
    )

    const { default: InsightsCard } = await import('../components/InsightsCard')
    render(<InsightsCard />)

    await waitFor(() => {
      expect(screen.getByText(/From the progress/i)).toBeInTheDocument()
    })

    await user.click(screen.getByRole('button', { name: /Summarize with IBM Granite/i }))
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Download PDF report/i })).toBeInTheDocument()
    })

    await user.click(screen.getByRole('button', { name: /Download PDF report/i }))

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Could not make the PDF. Try again.')
    })
  })

  it('before summarizing, no Download PDF report button', async () => {
    const { default: InsightsCard } = await import('../components/InsightsCard')
    render(<InsightsCard />)

    await waitFor(() => {
      expect(screen.getByText(/From the progress/i)).toBeInTheDocument()
    })

    expect(screen.queryByRole('button', { name: /Download PDF report/i })).not.toBeInTheDocument()
  })
})

// ── progressStore.reset ───────────────────────────────────────────────────────

describe('progressStore.reset()', () => {
  it('keeps hireId and hireName after reset', () => {
    act(() => {
      useProgressStore.setState({ hireName: 'Dana', done: ['s1', 's2'], mapKey: 'some-key' })
    })

    act(() => {
      useProgressStore.getState().reset()
    })

    const state = useProgressStore.getState()
    expect(state.hireName).toBe('Dana')
    expect(state.hireId).toBeTruthy()
    expect(state.done).toEqual([])
    expect(state.mapKey).toBeNull()
  })
})

describe('InsightsCard in the view-only demo', () => {
  afterEach(() => {
    vi.doUnmock('../lib/demo')
    vi.resetModules()
    vi.unstubAllGlobals()
  })

  it('with the saved summary, offers the saved sample PDF instead of the live report', async () => {
    vi.resetModules()
    vi.doMock('../lib/demo', () => ({
      IS_DEMO: true,
      demoUrl: (path: string) => '/onboarding-metro/demo/' + path,
    }))
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        hires: 3,
        stuck: [],
        owners: {},
        summary: 'Three new hires are late on VPN.',
        summary_note: 'Saved from a test run.',
      }),
    })
    vi.stubGlobal('fetch', fetchMock)
    const { default: InsightsCard } = await import('../components/InsightsCard')
    render(<InsightsCard />)

    expect(await screen.findByText('Three new hires are late on VPN.')).toBeInTheDocument()
    const link = await screen.findByRole('link', { name: /Download sample PDF report/i })
    expect(link).toHaveAttribute('href', '/onboarding-metro/demo/sample-report.pdf')
    expect(link).toHaveAttribute('download')
    expect(screen.getByText(/View-only demo/i)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Download PDF report/i })).not.toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})

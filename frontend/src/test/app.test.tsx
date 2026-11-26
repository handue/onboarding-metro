/**
 * Frontend tests for the app flow: Upload, Processing, Map, and store.
 *
 * Uses Vitest + @testing-library/react + jsdom.
 * EventSource and fetch are mocked to avoid real network calls.
 */

import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useMapStore, DOCUMENTS } from '../store/mapStore'
import type { LineId, MapData, MapStation } from '../types/map'
import { currentByLine, mostUrgent, nextStops, panelLine } from '../components/MapView'

// ── Helpers ──────────────────────────────────────────────────────────────────

/** Minimal valid MapData for testing. */
function makeMapData(opts: { sample?: boolean; reason?: string } = {}): MapData {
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
      provider: opts.sample ? 'sample' : 'ollama',
      model: 'granite3.3:8b',
      generated_at: '2024-01-01T00:00:00Z',
      sample: opts.sample ?? false,
    },
  }
}

/** Mock EventSource implementation. Returns a controller to push events. */
class MockEventSourceController {
  listeners: ((e: MessageEvent) => void)[] = []
  errorListeners: (() => void)[] = []

  push(data: unknown) {
    const e = new MessageEvent('message', { data: JSON.stringify(data) })
    this.listeners.forEach((fn) => fn(e))
  }

  error() {
    this.errorListeners.forEach((fn) => fn())
  }
}

/** Active controllers keyed by URL. */
let esControllers: Map<string, MockEventSourceController> = new Map()

class MockEventSource {
  url: string
  controller: MockEventSourceController

  constructor(url: string) {
    this.url = url
    this.controller = new MockEventSourceController()
    esControllers.set(url, this.controller)
  }

  set onmessage(fn: (e: MessageEvent) => void) {
    this.controller.listeners.push(fn)
  }

  set onerror(fn: () => void) {
    this.controller.errorListeners.push(fn)
  }

  close() {
    esControllers.delete(this.url)
  }
}

// ── Setup / Teardown ─────────────────────────────────────────────────────────

beforeEach(() => {
  esControllers = new Map()
  // Reset Zustand store to initial upload state
  useMapStore.setState({
    view: 'upload',
    mapData: null,
    isSampleData: false,
    sampleReason: null,
    processing: {
      step: 1,
      parseStartedAt: null,
      extractStartedAt: null,
      buildStartedAt: null,
      parseDocs: DOCUMENTS.map((d) => ({
        filename: d.filename,
        status: 'waiting',
        pages: null,
        seconds: null,
        cached: false,
      })),
      extractDocs: DOCUMENTS.map((d) => ({
        filename: d.filename,
        status: 'waiting',
        stations: null,
        needsReview: null,
        seconds: null,
      })),
      provider: null,
      model: null,
      activeParseIndex: -1,
      activeExtractIndex: -1,
      error: null,
    },
  })

  // Install mock EventSource globally
  vi.stubGlobal('EventSource', MockEventSource)
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

// ── Upload screen tests ───────────────────────────────────────────────────────

describe('UploadDock', () => {
  it('lists the 5 exact document file names', async () => {
    const { default: App } = await import('../App')
    render(<App />)

    // Each document filename is rendered in full (e.g. "Employee_Handbook.pdf").
    for (const doc of DOCUMENTS) {
      expect(screen.getByText(doc.filename)).toBeInTheDocument()
    }
  })

  it('shows page count for each document', async () => {
    const { default: App } = await import('../App')
    render(<App />)

    // All 5 docs have 4 pages
    const counts = screen.getAllByText('4 pages')
    expect(counts).toHaveLength(5)
  })

  it('clicking "Generate the map" transitions to processing view', async () => {
    const user = userEvent.setup()
    const { default: App } = await import('../App')
    render(<App />)

    const btn = screen.getByRole('button', { name: /generate the map/i })
    await user.click(btn)

    // View should change to processing
    expect(useMapStore.getState().view).toBe('processing')
  })
})

// ── Processing screen tests ───────────────────────────────────────────────────

describe('ProcessingDock', () => {
  async function renderProcessing() {
    const { default: App } = await import('../App')
    const user = userEvent.setup()
    render(<App />)

    // Click "Generate the map" to start processing
    const btn = screen.getByRole('button', { name: /generate the map/i })
    await user.click(btn)

    return { user }
  }

  it('shows "Building your route." heading on processing screen', async () => {
    await renderProcessing()
    expect(screen.getByText('Building your route.')).toBeInTheDocument()
  })

  it('updates parse row when doc_done event arrives', async () => {
    await renderProcessing()

    const parseController = esControllers.get('/api/parse')!
    expect(parseController).toBeDefined()

    act(() => {
      parseController.push({ type: 'doc_started', filename: 'Employee_Handbook.pdf', index: 0 })
      parseController.push({
        type: 'doc_done',
        filename: 'Employee_Handbook.pdf',
        index: 0,
        pages: 4,
        status: 'parsed',
        cached: false,
        seconds: 2.1,
      })
    })

    await waitFor(() => {
      expect(screen.getByText(/parsed.*4 pages.*2\.1s/i)).toBeInTheDocument()
    })
  })

  it('shows "Loaded from cache" when cached: true', async () => {
    await renderProcessing()

    const parseController = esControllers.get('/api/parse')!

    act(() => {
      parseController.push({ type: 'doc_started', filename: 'IT_Setup_Guide.pdf', index: 1 })
      parseController.push({
        type: 'doc_done',
        filename: 'IT_Setup_Guide.pdf',
        index: 1,
        pages: 4,
        status: 'cached',
        cached: true,
        seconds: 0.1,
      })
    })

    await waitFor(() => {
      expect(screen.getByText('Loaded from cache')).toBeInTheDocument()
    })
  })

  it('transitions to map view on done event', async () => {
    await renderProcessing()

    const parseController = esControllers.get('/api/parse')!

    // Send all parse done events
    act(() => {
      parseController.push({ type: 'start', total: 5 })
      for (const doc of DOCUMENTS) {
        parseController.push({
          type: 'doc_done',
          filename: doc.filename,
          pages: 4,
          status: 'parsed',
          cached: false,
          seconds: 1.0,
        })
      }
      parseController.push({ type: 'done', parsed: 5, cached: 0, errors: 0, seconds: 5.0 })
    })

    // Now extract EventSource should be open
    await waitFor(() => {
      expect(esControllers.has('/api/extract')).toBe(true)
    })

    const extractController = esControllers.get('/api/extract')!
    const mapData = makeMapData()

    act(() => {
      extractController.push({
        type: 'start',
        total: 5,
        provider: 'ollama',
        model: 'granite3.3:8b',
      })
      extractController.push({
        type: 'done',
        sample: false,
        map: mapData,
        dropped: [],
        seconds: 10.0,
      })
    })

    await waitFor(() => {
      expect(useMapStore.getState().view).toBe('map')
    })
  })

  it('shows provider and model info', async () => {
    await renderProcessing()

    const parseController = esControllers.get('/api/parse')!

    act(() => {
      parseController.push({ type: 'done', parsed: 5, cached: 0, errors: 0, seconds: 5.0 })
    })

    await waitFor(() => expect(esControllers.has('/api/extract')).toBe(true))

    const extractController = esControllers.get('/api/extract')!
    act(() => {
      extractController.push({
        type: 'start',
        total: 5,
        provider: 'ollama',
        model: 'granite3.3:8b',
      })
    })

    await waitFor(() => {
      expect(screen.getByText(/granite3\.3:8b.*ollama/i)).toBeInTheDocument()
    })
  })
})

// ── Sample data banner ────────────────────────────────────────────────────────

describe('Sample data banner', () => {
  it('shows "Sample data" banner with reason when isSampleData is true', async () => {
    // Set store state directly to map view with sample data
    act(() => {
      const mapData = makeMapData({ sample: true })
      useMapStore.setState({
        view: 'map',
        mapData,
        isSampleData: true,
        sampleReason: 'Model unreachable: connection refused',
      })
    })

    const { default: App } = await import('../App')
    render(<App />)

    expect(screen.getByText('Sample data')).toBeInTheDocument()
    expect(screen.getByText('Model unreachable: connection refused')).toBeInTheDocument()
  })

  it('does not show banner when isSampleData is false', async () => {
    act(() => {
      const mapData = makeMapData()
      useMapStore.setState({ view: 'map', mapData, isSampleData: false, sampleReason: null })
    })

    const { default: App } = await import('../App')
    render(<App />)

    expect(screen.queryByText('Sample data')).not.toBeInTheDocument()
  })
})

// ── startOver ─────────────────────────────────────────────────────────────────

describe('startOver()', () => {
  it('resets the store to upload view with empty processing state', () => {
    // First move to map
    act(() => {
      const mapData = makeMapData()
      useMapStore.getState().setDone(mapData, false, null)
    })
    expect(useMapStore.getState().view).toBe('map')

    act(() => {
      useMapStore.getState().startOver()
    })

    const state = useMapStore.getState()
    expect(state.view).toBe('upload')
    expect(state.mapData).toBeNull()
    expect(state.isSampleData).toBe(false)
    expect(state.sampleReason).toBeNull()
    expect(state.processing.step).toBe(1)
    expect(state.processing.parseDocs.every((d) => d.status === 'waiting')).toBe(true)
    expect(state.processing.extractDocs.every((d) => d.status === 'waiting')).toBe(true)
    expect(state.processing.error).toBeNull()
  })
})

// ── One train per line ────────────────────────────────────────────────────────

function stn(id: string, day: number, lines: LineId[]): MapStation {
  return {
    id,
    name: id,
    line: lines[0],
    lines,
    day,
    topic_key: id,
    roles: ['All'],
    tasks: ['Do it'],
    sources: [],
    status: 'ok',
    review_reason: null,
    conflict: null,
  } as MapStation
}

describe('currentByLine() / mostUrgent()', () => {
  // Route (day) order mixes the lines, as the real map does.
  const route = [
    stn('2fa', 1, ['tools']),
    stn('intro', 1, ['people']),
    stn('laptop', 1, ['tools']),
    stn('security', 3, ['tools', 'policies']),
    stn('buddy', 4, ['people']),
  ]

  it('gives each line its own next stop', () => {
    expect(currentByLine(route, new Set())).toEqual({
      tools: '2fa',
      people: 'intro',
      policies: 'security',
    })
  })

  it('completing a tools stop moves only the tools train', () => {
    expect(currentByLine(route, new Set(['2fa']))).toEqual({
      tools: 'laptop',
      people: 'intro',
      policies: 'security',
    })
  })

  it('an interchange is the next stop of both its lines', () => {
    const cur = currentByLine(route, new Set(['2fa', 'laptop']))
    expect(cur.tools).toBe('security')
    expect(cur.policies).toBe('security')
  })

  it('a finished line has no train', () => {
    const cur = currentByLine(route, new Set(['intro', 'buddy']))
    expect(cur.people).toBeUndefined()
  })

  it('mostUrgent picks the earliest next stop in route order', () => {
    const cur = currentByLine(route, new Set(['2fa', 'laptop']))
    expect(mostUrgent(route, cur)).toBe('intro')
    expect(mostUrgent(route, {})).toBeNull()
  })
})

describe('trains follow the lines as drawn', () => {
  // 'github' is tools + people in the data but only drawn on tools (it anchors no crossing).
  const route = [
    stn('slack', 1, ['people']),
    stn('github', 2, ['tools', 'people']),
    stn('buddy', 3, ['people']),
    stn('figma', 4, ['tools']),
  ]
  const drawn = (s: MapStation, line: LineId) =>
    s.id === 'github' ? line === 'tools' : s.lines.includes(line)

  it('skips a stop on a line it is not drawn on', () => {
    const cur = currentByLine(route, new Set(['slack']), drawn)
    expect(cur.people).toBe('buddy')
    expect(cur.tools).toBe('github')
  })

  it('the panel follows the line whose next stop the station is', () => {
    const sec = stn('security', 3, ['tools', 'policies'])
    expect(panelLine(sec, { policies: 'security', tools: 'laptop' })).toBe('policies')
    expect(panelLine(sec, { policies: 'security', tools: 'security' })).toBe('tools')
    expect(panelLine(sec, {})).toBe('tools')
  })
})

describe('nextStops(): day by day', () => {
  const route = [
    stn('2fa', 1, ['tools']),
    stn('intro', 1, ['people']),
    stn('devenv', 2, ['policies']),
    stn('laptop', 1, ['tools']),
    stn('vpn', 3, ['tools']),
  ]

  it('a line whose next stop is a later day waits', () => {
    const r = nextStops(route, new Set(), 1)
    expect(r.all.policies).toBe('devenv')
    expect(r.open.policies).toBeUndefined()
    expect(r.open.tools).toBe('2fa')
    expect(r.day).toBe(1)
  })

  it('Day 2 opens once every Day 1 stop is done', () => {
    const r = nextStops(route, new Set(['2fa', 'intro', 'laptop']), 1)
    expect(r.day).toBe(2)
    expect(r.open.policies).toBe('devenv')
    expect(r.open.tools).toBeUndefined() // vpn is Day 3
  })

  it('on calendar Day 2 the Day 2 stops open even with Day 1 left (those are late)', () => {
    const r = nextStops(route, new Set(), 2)
    expect(r.open.policies).toBe('devenv')
    expect(r.open.tools).toBe('2fa')
  })
})

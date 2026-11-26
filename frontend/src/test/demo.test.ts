import { describe, it, expect, vi, beforeEach } from 'vitest'
import { demoUrl, loadDemoMap } from '../lib/demo'
import { originalHref as docLinksOriginalHref } from '../lib/docLinks'
import { useMapStore } from '../store/mapStore'
import type { MapData } from '../types/map'

// Reset the store before each test
beforeEach(() => {
  useMapStore.setState({
    view: 'upload',
    mode: 'admin',
    mapData: null,
    isSampleData: false,
    sampleReason: null,
    dropped: [],
    evalSummary: null,
    publishedAt: null,
  })
})

describe('demoUrl', () => {
  it('prepends base and demo/ to path', () => {
    expect(demoUrl('x.json', '/onboarding-metro/')).toBe('/onboarding-metro/demo/x.json')
  })
})

describe('originalHref', () => {
  it('returns demo PDF URL in demo mode', () => {
    expect(docLinksOriginalHref('IT Setup.pdf', 3, true, '/r/')).toBe(
      '/r/demo/pdfs/IT%20Setup.pdf#page=3',
    )
  })

  it('returns API URL when not in demo mode', () => {
    expect(docLinksOriginalHref('a.pdf', 2, false)).toBe('/api/documents/a.pdf/file#page=2')
  })
})

const minimalMapData: MapData = {
  version: 1,
  title: 'Test Map',
  lines: [
    { id: 'tools', name: 'Tools', color: '#000000' },
    { id: 'people', name: 'People', color: '#000000' },
    { id: 'policies', name: 'Policies', color: '#000000' },
  ],
  stations: [
    {
      id: 'station-1',
      name: 'Station One',
      line: 'tools',
      lines: ['tools'],
      day: 1,
      topic_key: 'station_one',
      roles: ['All'],
      tasks: ['Do the thing'],
      sources: [{ doc: 'IT_Setup_Guide.pdf', page: 1, quote: 'Do the thing', match: null }],
      status: 'ok',
      review_reason: null,
      conflict: null,
    },
  ],
  meta: {
    provider: 'ollama',
    model: 'granite3.3:8b',
    generated_at: '2025-01-01T00:00:00Z',
    sample: false,
  },
}

describe('loadDemoMap', () => {
  it('sets store to view:map with mapData on success', async () => {
    const fakeFetch = vi.fn().mockResolvedValue({
      json: () => Promise.resolve({ map: minimalMapData, eval: null }),
    } as unknown as Response)

    await loadDemoMap(fakeFetch)

    const state = useMapStore.getState()
    expect(state.view).toBe('map')
    expect(state.mapData).toEqual(minimalMapData)
  })

  it('sets processing error on fetch rejection', async () => {
    const fakeFetch = vi.fn().mockRejectedValue(new Error('network fail'))

    await loadDemoMap(fakeFetch)

    const state = useMapStore.getState()
    expect(state.processing.error).toBe('Demo data could not be loaded.')
  })
})

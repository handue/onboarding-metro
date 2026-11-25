/**
 * EvalCard.test.tsx — Unit tests for EvalCard and onRouteIds helper.
 */

import { describe, it, expect, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import EvalCard, { type EvalSummary } from './EvalCard'
import { onRouteIds } from './MapView'
import type { MapStation } from '../types/map'

const SAMPLE_SUMMARY: EvalSummary = {
  provider: 'ollama',
  model: 'granite3.3:8b',
  map_generated_at: '2025-01-01T00:00:00Z',
  evaluated_at: '2025-01-02T10:30:00Z',
  ai_stations: 10,
  gt_stations: 12,
  matched: 9,
  precision: 0.9,
  recall: 0.75,
  line_accuracy: 0.8,
  day_exact: 0.7,
  conflicts_flagged: 3,
  conflicts_correct: 2,
  conflict_recall: 0.67,
  conflict_precision: 0.67,
  sources_total: 20,
  sources_verified: 15,
  flagged_for_review: 2,
}

describe('EvalCard', () => {
  it('renders three numbers from a summary object', () => {
    render(<EvalCard evalSummary={SAMPLE_SUMMARY} isSampleData={false} />)

    // matched of gt_stations
    expect(screen.getByText('9 of 12')).toBeTruthy()
    expect(screen.getByText('expected tasks found')).toBeTruthy()

    // conflicts_correct of 3
    expect(screen.getByText('2 of 3')).toBeTruthy()
    expect(screen.getByText('planted conflicts caught')).toBeTruthy()

    // sources_verified of sources_total
    expect(screen.getByText('15 of 20')).toBeTruthy()
    expect(screen.getByText('quotes verified')).toBeTruthy()
  })

  it('shows sample note when evalSummary is null and isSampleData is true', () => {
    render(<EvalCard evalSummary={null} isSampleData={true} />)
    expect(
      screen.getByText(/Quality is measured on AI output only; sample data is not scored\./),
    ).toBeTruthy()
  })

  it('shows "No evaluation yet." when evalSummary is null and fetch returns 404', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      status: 404,
      ok: false,
      json: async () => ({}),
    })
    vi.stubGlobal('fetch', fetchMock)

    render(<EvalCard evalSummary={null} isSampleData={false} />)

    await waitFor(() => {
      expect(screen.getByText('No evaluation yet.')).toBeTruthy()
    })

    vi.unstubAllGlobals()
  })
})

describe('onRouteIds', () => {
  const makeStation = (id: string, roles: MapStation['roles']): MapStation =>
    ({
      id,
      name: id,
      line: 'tools',
      lines: ['tools'],
      day: 1,
      topic_key: id,
      roles,
      tasks: [],
      sources: [],
      status: 'ok',
      review_reason: null,
      conflict: null,
    }) as unknown as MapStation

  const stations: MapStation[] = [
    makeStation('engineer-only', ['Engineer']),
    makeStation('sales-only', ['Sales']),
    makeStation('designer-only', ['Designer']),
    makeStation('all-roles', ['All']),
    makeStation('engineer-sales', ['Engineer', 'Sales']),
  ]

  it('role "All" includes every station', () => {
    const result = onRouteIds(stations, 'All')
    expect(result.size).toBe(5)
  })

  it('role "Engineer" includes Engineer stations and All stations, excludes Sales-only', () => {
    const result = onRouteIds(stations, 'Engineer')
    expect(result.has('engineer-only')).toBe(true)
    expect(result.has('all-roles')).toBe(true)
    expect(result.has('engineer-sales')).toBe(true)
    expect(result.has('sales-only')).toBe(false)
    expect(result.has('designer-only')).toBe(false)
  })

  it('role "Sales" makes an Engineer-only station dimmed (excluded)', () => {
    const result = onRouteIds(stations, 'Sales')
    // Engineer-only is NOT on the route for Sales
    expect(result.has('engineer-only')).toBe(false)
    // Sales-only IS on the route
    expect(result.has('sales-only')).toBe(true)
    // All-roles station is on the route
    expect(result.has('all-roles')).toBe(true)
    // "of M stations" count for Sales role
    expect(result.size).toBe(3) // sales-only, all-roles, engineer-sales
  })
})

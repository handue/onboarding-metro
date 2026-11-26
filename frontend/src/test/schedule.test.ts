import { describe, expect, it } from 'vitest'
import {
  addBusinessDays,
  calendarDay,
  isLate,
  isValidISO,
  openDay,
  todayISO,
} from '../lib/schedule'
import { useProgressStore } from '../store/progressStore'
import type { MapData } from '../types/map'

describe('calendarDay()', () => {
  // 2026-11-23 is a Monday.
  it('counts business days from the start date', () => {
    expect(calendarDay('2026-11-23', '2026-11-23')).toBe(1)
    expect(calendarDay('2026-11-23', '2026-11-24')).toBe(2)
    expect(calendarDay('2026-11-23', '2026-11-27')).toBe(5)
    expect(calendarDay('2026-11-23', '2026-11-30')).toBe(6)
  })
  it('skips the weekend after a Friday start', () => {
    expect(calendarDay('2026-11-27', '2026-11-30')).toBe(2)
  })
  it('a weekend start begins on Monday', () => {
    expect(calendarDay('2026-11-28', '2026-11-30')).toBe(1)
  })
  it('is Day 1 before the start date', () => {
    expect(calendarDay('2026-11-23', '2026-11-20')).toBe(1)
  })
})

describe('addBusinessDays() / todayISO()', () => {
  it('jumps over a weekend', () => {
    expect(addBusinessDays('2026-11-27', 1)).toBe('2026-11-30')
    expect(addBusinessDays('2026-11-23', 0)).toBe('2026-11-23')
    expect(calendarDay('2026-11-26', addBusinessDays('2026-11-26', 3))).toBe(4)
  })
  it('formats a local date', () => {
    expect(todayISO(new Date(2026, 0, 5))).toBe('2026-01-05')
  })
})

describe('openDay() / isLate()', () => {
  const route = [
    { id: 'a', day: 1 },
    { id: 'b', day: 1 },
    { id: 'c', day: 2 },
    { id: 'd', day: 5 },
  ]
  it('stays on Day 1 while Day 1 stops are left', () => {
    expect(openDay(route, new Set(['a']), 1)).toBe(1)
  })
  it('opens Day 2 once Day 1 is done', () => {
    expect(openDay(route, new Set(['a', 'b']), 1)).toBe(2)
  })
  it('late work never blocks today', () => {
    expect(openDay(route, new Set(['a']), 3)).toBe(3)
  })
  it('everything done: the calendar day', () => {
    expect(openDay(route, new Set(['a', 'b', 'c', 'd']), 4)).toBe(4)
  })
  it('a stop is late after its day', () => {
    expect(isLate(route[0], new Set(), 2)).toBe(true)
    expect(isLate(route[0], new Set(), 1)).toBe(false)
    expect(isLate(route[0], new Set(['a']), 2)).toBe(false)
  })
})

describe('progressStore start date', () => {
  it('is kept when a new map arrives', () => {
    const store = useProgressStore.getState()
    store.setStartDate('2026-11-23')
    store.syncMap({ meta: { generated_at: `t-${Math.round(performance.now())}` } } as MapData)
    expect(useProgressStore.getState().startDate).toBe('2026-11-23')
    store.reset()
    expect(useProgressStore.getState().startDate).toBe('2026-11-23')
  })
})

describe('start date input safety', () => {
  it('accepts only complete, plausible dates', () => {
    expect(isValidISO('2026-11-24')).toBe(true)
    expect(isValidISO('0202-11-24')).toBe(false)
    expect(isValidISO('2026-02-30')).toBe(false)
    expect(isValidISO('2026-11-')).toBe(false)
  })
  it('counts long spans fast and right', () => {
    const t = performance.now()
    expect(calendarDay('1970-01-05', '2026-11-23')).toBe(1 + 2968 * 5)
    expect(performance.now() - t).toBeLessThan(50)
    expect(calendarDay('2026-11-23', '2026-12-07')).toBe(11)
  })
})

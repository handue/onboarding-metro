import { describe, expect, it } from 'vitest'
import { buildIcs, utcStamp } from '../lib/calendar'
import type { MapStation } from '../types/map'

const stationDay1: MapStation = {
  id: 'station-a',
  name: 'First Station',
  line: 'tools',
  lines: ['tools'],
  day: 1,
  topic_key: 'first',
  roles: ['All'],
  tasks: ['Complete setup, then proceed'],
  sources: [{ doc: 'handbook.pdf', page: 3, quote: 'Setup required', match: null }],
  status: 'ok',
  review_reason: null,
  conflict: null,
}

const stationDay2: MapStation = {
  id: 'station-b',
  name: 'Second Station',
  line: 'people',
  lines: ['people'],
  day: 2,
  topic_key: 'second',
  roles: ['All'],
  tasks: ['Meet the team'],
  sources: [{ doc: 'people.pdf', page: 7, quote: 'Team intro', match: null }],
  status: 'ok',
  review_reason: null,
  conflict: null,
}

// start = 2026-12-04 (Friday)
// day 1 → 2026-12-04 (Friday)   DTSTART:20261204  DTEND:20261205
// day 2 → 2026-12-07 (Monday)   DTSTART:20261207  DTEND:20261208

const STAMP = '20261202T090000Z'
// Pass stations in reverse (day 2 first) to verify sort
const ics = buildIcs([stationDay2, stationDay1], '2026-12-04', STAMP)
const eventBlocks = ics.split('BEGIN:VEVENT').slice(1)

describe('buildIcs()', () => {
  it('opens and closes a VCALENDAR', () => {
    expect(ics.startsWith('BEGIN:VCALENDAR\r\n')).toBe(true)
    expect(ics.endsWith('END:VCALENDAR\r\n')).toBe(true)
  })

  it('includes required calendar headers', () => {
    expect(ics).toContain('VERSION:2.0\r\n')
    expect(ics).toContain('PRODID:-//Onboarding Metro//EN\r\n')
    expect(ics).toContain('CALSCALE:GREGORIAN\r\n')
    expect(ics).toContain('X-WR-CALNAME:Onboarding route\r\n')
  })

  it('sorts events by day (day 1 first even though day 2 was passed first)', () => {
    expect(eventBlocks.length).toBe(2)
    const firstUid = eventBlocks[0].match(/UID:([^\r\n]+)/)![1]
    expect(firstUid).toBe('station-a@onboarding-metro')
    const secondUid = eventBlocks[1].match(/UID:([^\r\n]+)/)![1]
    expect(secondUid).toBe('station-b@onboarding-metro')
  })

  it('day 1 → DTSTART 20261204, DTEND 20261205', () => {
    expect(eventBlocks[0]).toContain('DTSTART;VALUE=DATE:20261204')
    expect(eventBlocks[0]).toContain('DTEND;VALUE=DATE:20261205')
  })

  it('day 2 → DTSTART 20261207 (Monday after Friday), DTEND 20261208', () => {
    expect(eventBlocks[1]).toContain('DTSTART;VALUE=DATE:20261207')
    expect(eventBlocks[1]).toContain('DTEND;VALUE=DATE:20261208')
  })

  it('escapes commas in task text', () => {
    // task "Complete setup, then proceed" → "Complete setup\\, then proceed"
    expect(eventBlocks[0]).toContain('Complete setup\\, then proceed')
  })

  it('uses CRLF line endings throughout', () => {
    // No bare \n (a \n not preceded by \r)
    const lf = ics.replace(/\r\n/g, '')
    expect(lf).not.toContain('\n')
  })

  it('folds a 200-char task into lines ≤ 75 chars each with continuation spaces', () => {
    const longTask = 'T'.repeat(200)
    const longStation: MapStation = {
      ...stationDay1,
      id: 'long-station',
      tasks: [longTask],
      sources: [],
    }
    const result = buildIcs([longStation], '2026-12-04', STAMP)
    const rawLines = result.split('\r\n')
    const descLines: string[] = []
    let inDesc = false
    for (const line of rawLines) {
      if (line.startsWith('DESCRIPTION:')) {
        inDesc = true
        descLines.push(line)
      } else if (inDesc && line.startsWith(' ')) {
        descLines.push(line)
      } else {
        inDesc = false
      }
    }
    expect(descLines.length).toBeGreaterThan(1)
    for (const line of descLines) {
      expect(line.length).toBeLessThanOrEqual(75)
    }
    // Continuation lines start with a space
    for (const line of descLines.slice(1)) {
      expect(line[0]).toBe(' ')
    }
  })
})

describe('utcStamp()', () => {
  it('formats a Date as YYYYMMDDTHHmmssZ in UTC', () => {
    expect(utcStamp(new Date(Date.UTC(2026, 11, 2, 9, 0, 0)))).toBe('20261202T090000Z')
  })
})

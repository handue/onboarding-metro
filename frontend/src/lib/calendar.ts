import { addBusinessDays } from './schedule'
import type { MapStation } from '../types/map'

/** Escape text values per RFC 5545: \, ;, , and newline. */
function escapeText(s: string): string {
  return s.replace(/\\/g, '\\\\').replace(/;/g, '\\;').replace(/,/g, '\\,').replace(/\n/g, '\\n')
}

/** Fold lines longer than 75 octets (RFC 5545 §3.1). */
function fold(line: string): string {
  if (line.length <= 75) return line
  const chunks: string[] = []
  chunks.push(line.slice(0, 75))
  let i = 75
  while (i < line.length) {
    chunks.push(' ' + line.slice(i, i + 74))
    i += 74
  }
  return chunks.join('\r\n')
}

/** Convert 'YYYY-MM-DD' to 'YYYYMMDD'. */
function toIcsDate(iso: string): string {
  return iso.replace(/-/g, '')
}

/** Add one calendar day to a 'YYYY-MM-DD' date string. */
function nextDay(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number)
  const date = new Date(y, m - 1, d + 1)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

/**
 * Build an .ics string for the given stations and start date.
 * `stamp` is a UTC timestamp like `20261202T090000Z`; pass it in so tests are deterministic.
 */
export function buildIcs(stations: MapStation[], startISO: string, stamp: string): string {
  const sorted = [...stations].sort((a, b) => a.day - b.day)

  const lines: string[] = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//Onboarding Metro//EN',
    'CALSCALE:GREGORIAN',
    'X-WR-CALNAME:Onboarding route',
  ]

  for (const station of sorted) {
    const dateISO = addBusinessDays(startISO, station.day - 1)
    const dtstart = toIcsDate(dateISO)
    const dtend = toIcsDate(nextDay(dateISO))

    const descriptionParts: string[] = [
      ...station.tasks.map((t) => `- ${t}`),
      '',
      ...station.sources.map((s) => `Source: ${s.doc}, page ${s.page}`),
    ]
    const description = escapeText(descriptionParts.join('\n'))

    lines.push('BEGIN:VEVENT')
    lines.push(fold(`UID:${station.id}@onboarding-metro`))
    lines.push(fold(`DTSTAMP:${stamp}`))
    lines.push(fold(`DTSTART;VALUE=DATE:${dtstart}`))
    lines.push(fold(`DTEND;VALUE=DATE:${dtend}`))
    lines.push(fold(`SUMMARY:Day ${station.day} \u00b7 ${escapeText(station.name)}`))
    lines.push(fold(`DESCRIPTION:${description}`))
    lines.push('END:VEVENT')
  }

  lines.push('END:VCALENDAR')

  return lines.join('\r\n') + '\r\n'
}

/** Current UTC timestamp formatted as `YYYYMMDDTHHmmssZ`. */
export function utcStamp(now: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return (
    `${now.getUTCFullYear()}${pad(now.getUTCMonth() + 1)}${pad(now.getUTCDate())}` +
    `T${pad(now.getUTCHours())}${pad(now.getUTCMinutes())}${pad(now.getUTCSeconds())}Z`
  )
}

/** Trigger a browser download of the given .ics content. */
export function downloadIcs(ics: string, filename = 'onboarding-route.ics'): void {
  const blob = new Blob([ics], { type: 'text/calendar;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  // Revoke after the click has been handled; some browsers cancel the download otherwise.
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

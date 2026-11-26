/**
 * Onboarding calendar: which onboarding day it is, which day's stops are open, and what is late.
 *
 * A station's `day` is the onboarding day it is due by (1 = the first day), counted in business
 * days (Mon–Fri). Dates are local 'YYYY-MM-DD' strings; nothing here reads the clock.
 */

type Dated = { id: string; day: number }

const pad = (n: number) => String(n).padStart(2, '0')

function parse(iso: string): Date {
  const [y, m, d] = iso.split('-').map(Number)
  const date = new Date(y, m - 1, d)
  date.setFullYear(y) // years 0-99 must not turn into 19xx
  return date
}

/** A complete 'YYYY-MM-DD' date with a plausible year (1970-2100). */
export function isValidISO(iso: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(iso)) return false
  const [y, m, d] = iso.split('-').map(Number)
  if (y < 1970 || y > 2100) return false
  const date = parse(iso)
  return date.getMonth() === m - 1 && date.getDate() === d
}

function format(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

const isWeekend = (d: Date) => d.getDay() === 0 || d.getDay() === 6

/** Today's local date as 'YYYY-MM-DD'. */
export function todayISO(now: Date = new Date()): string {
  return format(now)
}

/** The date n business days after start (a weekend start first moves to Monday when n > 0). */
export function addBusinessDays(startISO: string, n: number): string {
  const d = parse(startISO)
  if (n <= 0) return format(d)
  while (isWeekend(d)) d.setDate(d.getDate() + 1)
  let left = n
  while (left > 0) {
    d.setDate(d.getDate() + 1)
    if (!isWeekend(d)) left--
  }
  return format(d)
}

/** Onboarding day for today: 1 + business days after the start date up to today (min 1). */
export function calendarDay(startISO: string, todayIso: string): number {
  const start = parse(startISO)
  while (isWeekend(start)) start.setDate(start.getDate() + 1) // a weekend start begins Monday
  const today = parse(todayIso)
  if (today <= start) return 1
  // Whole weeks hold 5 business days; walk only the remaining few days.
  const span = Math.round((today.getTime() - start.getTime()) / 86_400_000)
  let days = Math.floor(span / 7) * 5
  const d = new Date(start)
  d.setDate(d.getDate() + Math.floor(span / 7) * 7)
  while (d < today) {
    d.setDate(d.getDate() + 1)
    if (!isWeekend(d)) days++
  }
  return 1 + days
}

/**
 * The last day whose stops can be worked on: the later of the earliest unfinished day and
 * today's onboarding day. Late work never blocks today's stops.
 */
export function openDay(route: Dated[], done: ReadonlySet<string>, calDay: number): number {
  let earliest = Infinity
  for (const s of route) if (!done.has(s.id) && s.day < earliest) earliest = s.day
  return earliest === Infinity ? calDay : Math.max(earliest, calDay)
}

/** Not done and its day has passed. */
export function isLate(station: Dated, done: ReadonlySet<string>, calDay: number): boolean {
  return !done.has(station.id) && station.day < calDay
}

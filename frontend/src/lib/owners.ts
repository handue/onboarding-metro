import type { MapStation, Owner } from '../types/map'

/** All valid owner values in display order. */
export const OWNERS: Owner[] = ['HR', 'Manager', 'Buddy', 'IT']

/** Human-readable label for each owner. */
export const OWNER_LABEL: Record<Owner, string> = {
  HR: 'HR',
  Manager: 'Hiring manager',
  Buddy: 'Onboarding buddy',
  IT: 'IT',
}

/** Line-based fallback owners when a station has no explicit owner. */
const LINE_DEFAULT: Record<string, Owner> = {
  tools: 'IT',
  people: 'Manager',
  policies: 'HR',
}

/**
 * Returns the effective owner of a station.
 * Uses `station.owner` when set, otherwise falls back to the station's primary line.
 */
export function ownerOf(s: MapStation): Owner {
  if (s.owner) return s.owner
  return LINE_DEFAULT[s.line] ?? 'HR'
}

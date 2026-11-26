/**
 * MapKey — legend under the metro diagram. Lines always; station states once stations exist.
 */

import type { CSSProperties } from 'react'
import LateFlag from './LateFlag'

const LINES = [
  { id: 'tools', name: 'Tools' },
  { id: 'people', name: 'People' },
  { id: 'policies', name: 'Policies' },
] as const

export default function MapKey({ linesOnly = false }: { linesOnly?: boolean }) {
  return (
    <ul className={`key${linesOnly ? ' is-lines-only' : ''}`} aria-label="Map key">
      {LINES.map((l) => (
        <li key={l.id}>
          <span className="key-line" style={{ '--c': `var(--${l.id})` } as CSSProperties} />
          {l.name}
        </li>
      ))}
      {!linesOnly && (
        <>
          <li>
            <span className="key-dot k-xfer" />
            Interchange
          </li>
          <li>
            <span className="key-dot" />
            To do
          </li>
          <li>
            <span className="key-dot k-current" />
            Next stop
          </li>
          <li>
            <span className="key-dot k-done" />
            Done
          </li>
          <li>
            <LateFlag className="key-flag" />
            Late
          </li>
        </>
      )}
    </ul>
  )
}

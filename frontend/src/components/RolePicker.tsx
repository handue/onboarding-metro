/**
 * RolePicker — segmented control for new-hire role filter.
 */

import type { Role } from '../types/map'

const ROLES: Role[] = ['All', 'Engineer', 'Sales', 'Designer']

interface Props {
  value: Role
  onChange: (role: Role) => void
}

export default function RolePicker({ value, onChange }: Props) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      <span
        style={{
          fontFamily: 'var(--font-family)',
          fontSize: 'var(--font-size-caption)',
          fontWeight: 700,
          color: 'var(--color-ink)',
        }}
      >
        Your role
      </span>
      <div
        role="group"
        aria-label="Your role"
        style={{
          display: 'flex',
          gap: 4,
          background: 'var(--color-paper-white)',
          border: '1.5px solid var(--color-rule-tan)',
          borderRadius: 'var(--rounded-pill)',
          padding: 3,
        }}
      >
        {ROLES.map((role) => {
          const isActive = role === value
          return (
            <button
              key={role}
              type="button"
              aria-pressed={isActive}
              onClick={() => onChange(role)}
              style={{
                flex: 1,
                fontFamily: 'var(--font-family)',
                fontSize: 'var(--font-size-caption)',
                fontWeight: 700,
                border: 'none',
                borderRadius: 'var(--rounded-pill)',
                padding: '5px 0',
                cursor: 'pointer',
                background: isActive ? 'var(--color-ink)' : 'transparent',
                color: isActive ? 'var(--color-paper-white)' : 'var(--color-ink)',
                transition: 'background 0.15s, color 0.15s',
              }}
            >
              {role}
            </button>
          )
        })}
      </div>
    </div>
  )
}

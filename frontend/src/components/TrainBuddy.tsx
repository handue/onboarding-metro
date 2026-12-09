import { useId } from 'react'

export default function TrainBuddy({ size = 36, busy = false }: { size?: number; busy?: boolean }) {
  const clip = useId()
  return (
    <svg
      aria-hidden="true"
      className={'tb' + (busy ? ' tb-busy' : '')}
      width={size}
      height={size * 1.02}
      viewBox="0 0 100 102"
      style={{ overflow: 'visible' }}
    >
      <ellipse
        className="tb-shadow"
        cx="50"
        cy="97"
        rx="36"
        ry="4.5"
        fill="#241c14"
        opacity="0.18"
      />
      <g className="tb-body">
        <defs>
          <clipPath id={clip}>
            <rect x="3" y="3" width="94" height="84" rx="30" />
          </clipPath>
        </defs>
        <rect x="3" y="3" width="94" height="84" rx="30" fill="#fffcf3" />
        <g clipPath={`url(#${clip})`}>
          <rect x="0" y="74" width="33.34" height="13" fill="#2457d6" />
          <rect x="33.33" y="74" width="33.34" height="13" fill="#c2480a" />
          <rect x="66.66" y="74" width="33.34" height="13" fill="#0b7d6e" />
        </g>
        <rect
          x="3"
          y="3"
          width="94"
          height="84"
          rx="30"
          fill="none"
          stroke="#241c14"
          strokeWidth="6"
        />
        <g className="tb-eyes">
          <rect x="33" y="29.5" width="10" height="17" rx="5" fill="#241c14" />
          <rect x="57" y="29.5" width="10" height="17" rx="5" fill="#241c14" />
          <circle cx="39.2" cy="34.3" r="2.2" fill="#fff" />
          <circle cx="63.2" cy="34.3" r="2.2" fill="#fff" />
        </g>
      </g>
    </svg>
  )
}

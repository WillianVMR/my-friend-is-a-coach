import type { ReactNode } from 'react'

function Icon({ children }: { children: ReactNode }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width="24"
      height="24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  )
}

export function CalendarIcon() {
  return (
    <Icon>
      <rect x="3.5" y="5" width="17" height="15" rx="2" />
      <path d="M3.5 10h17M8 3v4M16 3v4" />
    </Icon>
  )
}

export function PlanningIcon() {
  return (
    <Icon>
      <path d="M4 6h10M4 11h6M4 16h4" />
      <path d="M12.5 19.5l.8-3.6 6.2-6.2a1.5 1.5 0 0 1 2.1 2.1l-6.2 6.2z" />
    </Icon>
  )
}

export function StatisticsIcon() {
  return (
    <Icon>
      <path d="M4 20h16" />
      <path d="M5 15l4-5 4 3 6-8" />
    </Icon>
  )
}

export function SettingsIcon() {
  return (
    <Icon>
      <path d="M4 8h9M17 8h3M4 16h3M11 16h9" />
      <circle cx="15" cy="8" r="2" />
      <circle cx="9" cy="16" r="2" />
    </Icon>
  )
}

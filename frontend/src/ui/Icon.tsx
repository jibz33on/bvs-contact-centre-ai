// A handful of simple line icons, so we need no icon library or CDN.
const PATHS = {
  logo: 'M4 6h16v10H8l-4 4V6z M8 10h8 M8 13h5',
  chat: 'M4 5h16v11H9l-5 4V5z',
  phone: 'M6 3h4l2 5-3 2a11 11 0 0 0 5 5l2-3 5 2v4a2 2 0 0 1-2 2A17 17 0 0 1 4 5a2 2 0 0 1 2-2z',
  dashboard: 'M4 4h7v7H4z M13 4h7v4h-7z M13 10h7v10h-7z M4 13h7v7H4z',
  tickets: 'M4 7h16v4a2 2 0 0 0 0 4v4H4v-4a2 2 0 0 0 0-4z M14 7v12',
  documents: 'M6 3h8l4 4v14H6z M14 3v4h4 M9 12h6 M9 16h6',
  info: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z M12 11v6 M12 7.5v.5',
  status: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z M12 7v5l3 2',
  upload: 'M12 16V4 M7 9l5-5 5 5 M4 16v4h16v-4',
  calendar: 'M4 6h16v14H4z M4 10h16 M9 3v5 M15 3v5',
  question: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6V14 M12 17v.5',
  alert: 'M12 4l9 16H3z M12 10v4 M12 17v.5',
  restart: 'M4 12a8 8 0 1 0 3-6.2 M4 4v5h5',
  arrow: 'M5 12h14 M13 6l6 6-6 6',
  search: 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14z M20 20l-4-4',
  back: 'M19 12H5 M11 6l-6 6 6 6',
  passport: 'M6 3h12v18H6z M12 8a3 3 0 1 0 0 6 3 3 0 0 0 0-6z M9 17h6',
  idCard: 'M3 6h18v12H3z M8 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4z M13 10h5 M13 14h4',
  check: 'M5 12l5 5 9-10',
  cross: 'M6 6l12 12 M18 6L6 18',
} as const

export type IconName = keyof typeof PATHS

export function Icon({ name, size = 18 }: { name: IconName; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={PATHS[name]} />
    </svg>
  )
}

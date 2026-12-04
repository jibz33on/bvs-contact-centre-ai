import { Link } from 'react-router'

export interface BarItem {
  label: string
  count: number
  to?: string
}

/** A ranked list with one-hue bars: easy to scan, and each row can link to the tickets behind it. */
export function BarList({ items }: { items: BarItem[] }) {
  const max = Math.max(1, ...items.map((i) => i.count))
  return (
    <ul className="bar-list">
      {items.map((item) => {
        const body = (
          <>
            <span className="bar-label">{item.label}</span>
            <b>{item.count.toLocaleString('en-GB')}</b>
            <span className="bar-track" aria-hidden="true">
              <span style={{ width: `${(item.count / max) * 100}%` }} />
            </span>
          </>
        )
        return <li key={item.label}>{item.to ? <Link to={item.to}>{body}</Link> : <div>{body}</div>}</li>
      })}
    </ul>
  )
}

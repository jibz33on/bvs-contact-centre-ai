import { Link } from 'react-router'
import type { ActivityEvent } from '../../store/types'
import { Card } from '../../ui/Card'

const SHOWN = 8

/** What the automation did in this demo session, newest first. */
export function LiveActivity({ events }: { events: ActivityEvent[] }) {
  return (
    <Card title="Live activity">
      {events.length === 0 ? (
        <p className="muted">Nothing yet. Send a message from the customer side and watch it appear here.</p>
      ) : (
        <ul className="activity">
          {events.slice(0, SHOWN).map((e) => (
            <li key={e.id}>
              {e.link ? <Link to={e.link}>{e.text}</Link> : <span>{e.text}</span>}
              <span className="muted small">{e.at}</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

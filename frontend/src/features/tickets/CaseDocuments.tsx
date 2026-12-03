import { useMemo } from 'react'
import { Link } from 'react-router'
import { useCase } from '../../store/caseContext'
import { groupForTicket } from '../../store/documentSelectors'
import { useToday } from '../../store/useToday'
import type { Ticket } from '../../store/types'
import { Card } from '../../ui/Card'
import { Pill } from '../../ui/Pill'
import { documentState, SET_TONE } from '../documents/labels'

/** The documents on this ticket's case, so staff don't have to go looking. */
export function CaseDocuments({ ticket }: { ticket: Ticket }) {
  const { state } = useCase()
  const today = useToday()
  const group = useMemo(() => groupForTicket(state, ticket, today), [state, ticket, today])

  if (!group) {
    return (
      <Card title="Documents on this case">
        <p className="muted small">No documents received yet.</p>
      </Card>
    )
  }
  return (
    <Card title="Documents on this case" action={<Pill tone={SET_TONE[group.summary.status]}>{group.summary.label}</Pill>}>
      <ul className="case-docs">
        {group.latest.map((item) => {
          const shown = documentState(item)
          return (
            <li key={item.doc.id}>
              <Link to={`/staff/documents/${item.doc.id}`}>{item.scan.type}</Link>
              <Pill tone={shown.tone}>{shown.label}</Pill>
            </li>
          )
        })}
      </ul>
      {group.summary.status !== 'approved' && (
        <p className="small">
          <b>Next:</b> {group.summary.nextAction}
        </p>
      )}
    </Card>
  )
}

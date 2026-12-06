import { Link } from 'react-router'
import { useStaffDocuments } from '../../store/staffDocumentsContext'
import type { Ticket } from '../../store/types'
import { Card } from '../../ui/Card'
import { Pill } from '../../ui/Pill'
import { STATUS_TONE } from '../documents/labels'

/** The uploads that led to this ticket, so staff don't have to go looking. */
export function CaseDocuments({ ticket }: { ticket: Ticket }) {
  const { data } = useStaffDocuments()
  const uploads = (data ?? []).filter((d) => d.ticket === ticket.id)

  return (
    <Card title="Documents on this ticket">
      {uploads.length === 0 ? (
        <p className="muted small">No documents sent with this ticket.</p>
      ) : (
        <ul className="case-docs">
          {uploads.map((doc) => (
            <li key={doc.id}>
              <Link to={`/staff/documents/${doc.id}`}>{doc.document}</Link>
              <Pill tone={STATUS_TONE[doc.status]}>{doc.statusLabel}</Pill>
            </li>
          ))}
        </ul>
      )}
      {uploads.some((d) => d.needsPerson) && (
        <p className="small">
          <b>Suggested next step:</b> {uploads.find((d) => d.needsPerson)?.nextStep}
        </p>
      )}
    </Card>
  )
}

import { Link, useParams } from 'react-router'
import { APPLICATION_STEPS } from '../../data/applications'
import { useCase } from '../../store/caseContext'
import { findTicket } from '../../store/selectors'
import type { Message } from '../../store/types'
import { Card } from '../../ui/Card'
import { Icon } from '../../ui/Icon'
import { PageHeader } from '../../ui/PageHeader'
import { PriorityPill, StatusPill } from '../../ui/Pill'

const SPEAKER: Record<Message['from'], string> = { customer: 'Customer', ai: 'AI assistant', agent: 'Agent' }

// Step 1: read-only view. Reply drafts, reassign and resolve arrive in step 2.
export function TicketPage() {
  const { id = '' } = useParams()
  const found = findTicket(useCase().state, id)

  if (!found) {
    return (
      <>
        <PageHeader title="Ticket not found" subtitle={`There is no ticket #${id}.`} />
        <Link to="/staff/tickets">Back to tickets</Link>
      </>
    )
  }

  const { ticket, application } = found
  return (
    <>
      <Link to="/staff/tickets" className="back-link">
        <Icon name="back" size={16} /> All tickets
      </Link>
      <PageHeader
        title={`#${ticket.id} ${ticket.subject}`}
        subtitle={`${application.name} · ${ticket.ref} · ${ticket.channel}`}
        actions={
          <>
            <PriorityPill priority={ticket.priority} />
            <StatusPill status={ticket.status} />
          </>
        }
      />
      <div className="two-col">
        <div className="stack">
          <div className="ai-box">
            <b>Why the AI routed it here</b>
            <p>{ticket.reason}</p>
            <p className="small">
              Rule: {ticket.rule} · Category {ticket.category} · {Math.round(ticket.confidence * 100)}% sure
            </p>
            <p className="small">
              <b>Next action:</b> {ticket.nextAction} · <b>Team:</b> {ticket.team} · <b>Due:</b> {ticket.due}
            </p>
          </div>
          <Card title="Conversation">
            <ul className="conversation">
              {ticket.conversation.map((m, i) => (
                <li key={i} className={`bubble bubble-${m.from}`}>
                  <span className="small muted">{SPEAKER[m.from]}</span>
                  {m.text}
                </li>
              ))}
            </ul>
          </Card>
        </div>
        <div className="stack">
          <Card title="Customer">
            <dl className="fields">
              <dt>Name</dt>
              <dd>{application.name}</dd>
              <dt>Service</dt>
              <dd>{application.service}</dd>
              <dt>Stage</dt>
              <dd>{APPLICATION_STEPS[application.step]}</dd>
              <dt>Status</dt>
              <dd>{application.status}</dd>
              <dt>Email</dt>
              <dd>{application.email}</dd>
              <dt>Phone</dt>
              <dd>{application.phone}</dd>
            </dl>
          </Card>
          <Card title="Automation timeline">
            <ol className="timeline">
              {ticket.timeline.map((entry, i) => (
                <li key={i}>
                  <span>{entry.text}</span>
                  <span className="muted small">{entry.at}</span>
                </li>
              ))}
            </ol>
          </Card>
        </div>
      </div>
    </>
  )
}

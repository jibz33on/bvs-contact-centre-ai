import { Link, useParams } from 'react-router'
import { useCase } from '../../store/caseContext'
import { conversationFor, findTicket } from '../../store/selectors'
import type { Message } from '../../store/types'
import { Card } from '../../ui/Card'
import { Icon } from '../../ui/Icon'
import { PageHeader } from '../../ui/PageHeader'
import { EscalationPill, PriorityPill, StatusPill } from '../../ui/Pill'
import { RichText } from '../../ui/RichText'
import { CaseDocuments } from './CaseDocuments'
import { CustomerCard } from './CustomerCard'
import { NextAction } from './NextAction'
import { ReplyBox } from './ReplyBox'
import { TicketActions } from './TicketActions'

const SPEAKER: Record<Message['from'], string> = { customer: 'Customer', ai: 'AI assistant', agent: 'Staff' }

export function TicketPage() {
  const { id = '' } = useParams()
  const { state } = useCase()
  const found = findTicket(state, id)

  if (!found) {
    return (
      <>
        <PageHeader title="Ticket not found" subtitle={`There is no ticket #${id}.`} />
        <Link to="/staff/tickets">Back to tickets</Link>
      </>
    )
  }

  const { ticket, application } = found
  const onChat = state.chat.memory.ticketId === ticket.id
  const sure = ticket.confidence === null ? 'fallback rule' : `${Math.round(ticket.confidence * 100)}% sure`
  const isOpen = ticket.status === 'Open'
  return (
    <>
      <Link to="/staff/tickets" className="back-link">
        <Icon name="back" size={16} /> All tickets
      </Link>
      <PageHeader
        title={`#${ticket.id} ${ticket.subject}`}
        subtitle={`${ticket.customer} · ${ticket.ref ?? 'no reference'} · ${ticket.channel}${onChat ? ' · live chat' : ''}`}
        actions={
          <>
            <PriorityPill priority={ticket.priority} />
            <EscalationPill escalation={ticket.escalation} />
            <StatusPill status={ticket.status} />
          </>
        }
      />
      <NextAction ticket={ticket} />
      <div className="two-col">
        <div className="stack">
          <div className="ai-box">
            <b>Why the AI routed it here</b>
            <p>{ticket.reason}</p>
            <p className="small">
              Rule: {ticket.rule} · {ticket.category} · {sure}
            </p>
          </div>
          <Card title="Conversation">
            <ul className="conversation">
              {conversationFor(state, ticket).map((m, i) => (
                <li key={i} className={`bubble bubble-${m.from}`}>
                  <span className="small muted">{SPEAKER[m.from]}</span>
                  <span>
                    <RichText text={m.text} />
                  </span>
                </li>
              ))}
            </ul>
          </Card>
          {isOpen && <ReplyBox key={ticket.id} ticket={ticket} onChat={onChat} />}
        </div>
        <div className="stack">
          <Card title="Actions">
            <TicketActions ticket={ticket} />
          </Card>
          <CustomerCard ticket={ticket} application={application} />
          <CaseDocuments ticket={ticket} />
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

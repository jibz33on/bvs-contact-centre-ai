import type { ReactNode } from 'react'
import type { Escalation, Priority, TicketStatus } from '../store/types'

export type Tone = 'bad' | 'warn' | 'ok' | 'accent' | 'neutral'

export function Pill({ tone = 'neutral', children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`pill pill-${tone}`}>{children}</span>
}

const PRIORITY_TONE: Record<Priority, Tone> = { High: 'bad', Medium: 'warn', Low: 'neutral' }

const STATUS_TONE: Record<TicketStatus, Tone> = {
  Open: 'warn',
  'Waiting on customer': 'accent',
  'Resolved by AI': 'ok',
  Resolved: 'ok',
}

export const PriorityPill = ({ priority }: { priority: Priority }) => (
  <Pill tone={PRIORITY_TONE[priority]}>{priority}</Pill>
)

const ESCALATION_LABEL: Record<Escalation, string> = { raised: 'Escalated', supervisor: 'Escalated to supervisor' }

/** Shown only on tickets the overdue rule escalated. */
export const EscalationPill = ({ escalation }: { escalation?: Escalation }) =>
  escalation ? <Pill tone="bad">{ESCALATION_LABEL[escalation]}</Pill> : null

export const StatusPill = ({ status }: { status: TicketStatus }) => (
  <Pill tone={STATUS_TONE[status]}>{status}</Pill>
)

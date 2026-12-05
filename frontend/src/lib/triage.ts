// Decides priority, team and next action for a ticket the AI creates.
// Every decision comes with the rule that fired, so staff can see why.
import type { Application, Priority, Team, Ticket } from '../store/types'
import { clockTime } from './clock'

export type TriageReason = 'complaint' | 'urgent-travel' | 'human' | 'unsupported-language' | 'not-understood' | 'document-failed'

export interface TriageInput {
  reason: TriageReason
  text: string
  application?: Application
}

export interface TriageResult {
  category: string
  priority: Priority
  team: Team
  rule: string
  reason: string
  nextAction: string
}

const SLA_HOURS: Record<Priority, number> = { High: 2, Medium: 4, Low: 8 }
const LONG_DELAY_DAYS = 10
const PAYMENT_WORDS = /refund|payment|paid|charge|money/

const MINUTE_MS = 60_000
const HOUR_MS = 60 * MINUTE_MS
/** What an overdue ticket moves up to. High has nowhere to go, so it goes to the supervisor. */
const NEXT_PRIORITY: Record<Priority, Priority | null> = { Low: 'Medium', Medium: 'High', High: null }

/** The time (ISO) staff must act by, counted from now. */
export const deadlineFor = (priority: Priority, now: Date): string =>
  new Date(now.getTime() + SLA_HOURS[priority] * HOUR_MS).toISOString()

function hoursAndMinutes(totalMinutes: number): string {
  const h = Math.floor(totalMinutes / 60)
  const m = totalMinutes % 60
  if (!h) return `${m} m`
  return m ? `${h} h ${m} m` : `${h} h`
}

/** Whole minutes past the deadline: positive when overdue, zero or less before it. */
const minutesLate = (dueAt: string, now: Date): number => Math.floor((now.getTime() - Date.parse(dueAt)) / MINUTE_MS)

/** Plain-language deadline, e.g. "in 3 h 10 m" or "Overdue 25 m". */
export function dueLabel(ticket: Pick<Ticket, 'dueAt'>, now: Date): string {
  if (!ticket.dueAt) return '—'
  const late = (now.getTime() - Date.parse(ticket.dueAt)) / MINUTE_MS
  if (late >= 0) return `Overdue ${hoursAndMinutes(Math.floor(late))}`
  // Round down like a countdown, so a deadline set seconds ago still reads "in 2 h".
  return `in ${hoursAndMinutes(Math.max(1, Math.floor(-late)))}`
}

export interface EscalationResult {
  changes: Partial<Omit<Ticket, 'id'>>
  /** One line for the staff activity log. */
  event: string
}

/**
 * The overdue rule. An open ticket past its deadline moves up one priority and gets a
 * new deadline; a High one is sent to the supervisor, once. Anything else: null.
 */
export function escalation(ticket: Ticket, now: Date): EscalationResult | null {
  if (ticket.status !== 'Open' || !ticket.dueAt || ticket.escalation === 'supervisor') return null
  const late = minutesLate(ticket.dueAt, now)
  if (late <= 0) return null
  const overdue = `overdue by ${hoursAndMinutes(late)}`
  const at = clockTime(now)
  const next = NEXT_PRIORITY[ticket.priority]
  if (!next) {
    return {
      changes: { escalation: 'supervisor', timeline: [...ticket.timeline, { text: `Escalated to supervisor: ${overdue}`, at }] },
      event: `#${ticket.id} escalated to supervisor`,
    }
  }
  return {
    changes: {
      priority: next,
      dueAt: deadlineFor(next, now),
      escalation: 'raised',
      timeline: [...ticket.timeline, { text: `Escalated automatically: ${overdue} · ${ticket.priority} → ${next}`, at }],
    },
    event: `#${ticket.id} escalated: ${ticket.priority} → ${next}`,
  }
}

/** Visa services go to the Visa team; everything else (attestation, Emirates ID) to the Front desk. */
export function teamForService(service: string): Team {
  return /visa/i.test(service) ? 'Visa team' : 'Front desk'
}

function triageComplaint({ text, application }: TriageInput): TriageResult {
  const days = application?.daysOpen ?? 0
  const blocker = application?.blocker
  const nextAction = blocker ? `Ask for the ${blocker}, then reply` : 'Reply to the customer'

  if (PAYMENT_WORDS.test(text.toLowerCase()) || /refund/i.test(application?.status ?? '')) {
    return {
      category: 'Complaints',
      priority: 'High',
      team: 'Finance',
      rule: 'Complaint about payment → Finance, High',
      reason: 'Complaint about money owed; a person must respond.',
      nextAction: 'Confirm the refund date',
    }
  }
  const team = teamForService(application?.service ?? '')
  if (days > LONG_DELAY_DAYS) {
    return {
      category: 'Complaints',
      priority: 'High',
      team,
      rule: `Complaint + delay over ${LONG_DELAY_DAYS} days → High`,
      reason: `Customer complains about a ${days}-day delay${blocker ? ` and the application is blocked on a missing ${blocker}` : ''}.`,
      nextAction,
    }
  }
  return {
    category: 'Complaints',
    priority: 'Medium',
    team,
    rule: 'Complaint → service team, Medium',
    reason: 'Customer is unhappy with the service; a person should reply.',
    nextAction,
  }
}

export function triage(input: TriageInput): TriageResult {
  switch (input.reason) {
    case 'complaint':
      return triageComplaint(input)
    case 'urgent-travel':
      return {
        category: 'Visa status',
        priority: 'High',
        team: 'Visa team',
        rule: 'Travel within 72 h → High',
        reason: `Customer travels soon while the application is "${input.application?.status ?? 'unknown'}".`,
        nextAction: 'Call the customer with an update',
      }
    case 'human':
      return {
        category: 'General',
        priority: 'Medium',
        team: 'Front desk',
        rule: 'Customer asked for a person → Front desk, Medium',
        reason: 'Customer asked to speak to a person.',
        nextAction: 'Reply in the chat',
      }
    case 'unsupported-language':
      return {
        category: 'General',
        priority: 'Medium',
        team: 'Front desk',
        rule: 'Message in Arabic → Arabic-speaking agent',
        reason: 'The assistant does not support Arabic yet, so a person should take over.',
        nextAction: 'Reply in Arabic',
      }
    case 'not-understood':
      return {
        category: 'General',
        priority: 'Low',
        team: 'Front desk',
        rule: 'Not understood twice → Front desk, Low',
        reason: 'The assistant could not understand the request after two tries.',
        nextAction: 'Read the chat and reply',
      }
    case 'document-failed':
      return {
        category: 'Missing documents',
        priority: 'Medium',
        team: 'Front desk',
        rule: 'Document check failed → Front desk, Medium',
        reason: `A document sent in the chat did not pass the automatic checks: ${input.text}`,
        nextAction: 'Ask the customer for a valid document',
      }
  }
}

// Decides priority, team and next action for a ticket the AI creates.
// Every decision comes with the rule that fired, so staff can see why.
import type { Application, Priority, Team } from '../store/types'

export type TriageReason = 'complaint' | 'urgent-travel' | 'human' | 'unsupported-language' | 'not-understood'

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

export const dueText = (priority: Priority): string => `in ${SLA_HOURS[priority]} h`

export function teamForService(service: string): Team {
  if (/attestation/i.test(service)) return 'Documents'
  if (/emirates id/i.test(service)) return 'Front desk'
  return 'Visa team'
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
  }
}

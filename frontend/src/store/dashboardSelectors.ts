// Feeds the dashboard: everything that happened in this demo session.
import { NO_LIVE_ACTIVITY, rejectionReasonFor, type LiveActivity } from '../lib/metrics'
import { analyseDocuments } from './documentSelectors'
import type { CaseState } from './types'

const CHANNEL_KEY = { Chat: 'chat', Phone: 'phone', Email: 'email' } as const

export function liveActivity(state: CaseState, today: Date): LiveActivity {
  const live: LiveActivity = { ...NO_LIVE_ACTIVITY, categories: {}, rejections: {} }

  for (const ticket of state.tickets) {
    const channel = CHANNEL_KEY[ticket.channel as keyof typeof CHANNEL_KEY]
    if (channel) live[channel] += 1
    if (ticket.status === 'Resolved by AI') live.resolvedByAi += 1
    else live.escalated += 1
    live.categories[ticket.category] = (live.categories[ticket.category] ?? 0) + 1
  }

  // A chat the AI handled without creating a ticket still counts as a request.
  const chatHadCustomer = state.chat.messages.some((m) => m.from === 'customer')
  if (chatHadCustomer && !state.chat.memory.ticketId) {
    live.chat += 1
    live.resolvedByAi += 1
    live.categories.General = (live.categories.General ?? 0) + 1
  }

  for (const item of analyseDocuments(state, today)) {
    if (!item.outcome.kind) continue
    const reason = rejectionReasonFor(item.outcome.kind)
    live.rejections[reason] = (live.rejections[reason] ?? 0) + 1
  }
  return live
}

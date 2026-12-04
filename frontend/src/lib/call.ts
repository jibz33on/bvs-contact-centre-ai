// The sample phone call: a scripted transcript the AI "listens" to, and what
// happens when the call ends. Real voice (Amazon Nova Sonic) would replace the
// script; the end-of-call step stays the same.
import type { Application, CaseAction, Message, Priority, Ticket } from '../store/types'
import { createChatTicket } from './chatTickets'

export interface CallInsights {
  caller?: string
  ref?: string
  intent?: string
  confidence?: number
  travel?: string
  sentiment?: string
  priority?: Priority
}

export interface CallLine {
  from: 'ai' | 'customer'
  text: string
  /** Time into the call, mm:ss */
  at: string
  /** What the AI learns from this line. */
  learns?: CallInsights
}

export const CALLER_REF = 'BVS-10311'

export const CALL_SCRIPT: readonly CallLine[] = [
  { from: 'ai', at: '00:00', text: "Thank you for calling. You're speaking with the virtual assistant. How can I help?" },
  {
    from: 'customer',
    at: '00:06',
    text: 'Hi, my name is Yusuf Rahman, my reference is BVS-10311.',
    learns: { caller: 'Yusuf Rahman', ref: CALLER_REF, intent: 'Customer details', confidence: 0.93 },
  },
  { from: 'ai', at: '00:12', text: "Thanks, Yusuf. I found your visit visa application. It's waiting for the embassy decision." },
  {
    from: 'customer',
    at: '00:19',
    text: "I'm flying on Saturday and I still don't have my visa. I'm really worried.",
    learns: { intent: 'Visa status · urgent travel', confidence: 0.95, travel: 'Sat 5 Dec (in 1 day)', sentiment: 'Anxious', priority: 'High' },
  },
  {
    from: 'ai',
    at: '00:27',
    text: "I understand. Because you travel so soon, I've marked this urgent and passed it to our visa team. You'll get an SMS with your ticket number, and someone will call you back within 2 hours.",
  },
  { from: 'customer', at: '00:41', text: 'Okay, thank you.' },
]

/** Everything the AI has learned after hearing the first `step` lines. */
export function insightsAfter(step: number): CallInsights {
  return CALL_SCRIPT.slice(0, step).reduce<CallInsights>((acc, line) => ({ ...acc, ...line.learns }), {})
}

export interface FinishCallContext {
  tickets: readonly Ticket[]
  applications: Readonly<Record<string, Application>>
  now: string
  newId: () => string
}

export function finishCall(ctx: FinishCallContext): { ticketId: string; actions: CaseAction[] } {
  const insights = insightsAfter(CALL_SCRIPT.length)
  const transcript: Message[] = CALL_SCRIPT.map((l) => ({ from: l.from, text: `[${l.at}] ${l.text}` }))
  const { ticket, actions } = createChatTicket({
    reason: 'urgent-travel',
    channel: 'Phone',
    text: CALL_SCRIPT.filter((l) => l.from === 'customer').map((l) => l.text).join(' '),
    customerName: insights.caller,
    application: ctx.applications[CALLER_REF],
    confidence: insights.confidence ?? null,
    conversation: transcript,
    tickets: ctx.tickets,
    now: ctx.now,
    newId: ctx.newId,
  })
  return { ticketId: ticket.id, actions }
}

const FIRST_PAUSE_MS = 600
const MS_PER_CHARACTER = 40
const MIN_PAUSE_MS = 1600
const MAX_PAUSE_MS = 4500

/** How long to wait before line `step` appears: long enough to read the line before it. */
export function pauseBefore(step: number): number {
  if (step === 0) return FIRST_PAUSE_MS
  const previous = CALL_SCRIPT[step - 1]?.text.length ?? 0
  return Math.min(Math.max(previous * MS_PER_CHARACTER, MIN_PAUSE_MS), MAX_PAUSE_MS)
}

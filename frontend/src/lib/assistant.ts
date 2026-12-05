// The chat assistant: one customer message in, one reply and the resulting
// store actions out. Pure, so every conversation path is unit-tested.
// Reply text may use **bold**; the chat renders it safely (no HTML).
import type { Application, CaseAction, ChatMemory, Chip, Ticket } from '../store/types'
import { createChatTicket, replyWithin } from './chatTickets'
import { matchFaq } from './faq'
import { resolveIdentity, type Identity } from './identity'
import type { TriageReason } from './triage'
import { blockerUploadChip, uploadChips } from './uploads'
import { INTENT_LABELS, understand, type Intent, type Understanding } from './understand'

export interface TurnContext {
  text: string
  memory: ChatMemory
  applications: Readonly<Record<string, Application>>
  tickets: readonly Ticket[]
  now: string
  newId: () => string
}

export interface Turn {
  understood: string
  reply: string
  chips: Chip[]
  memory: ChatMemory
  actions: CaseAction[]
}

type Answer = Omit<Turn, 'understood' | 'memory'> & { memory?: ChatMemory }

export const SAMPLE_CHIPS = {
  aisha: { label: "Use Aisha's details", say: 'Aisha Khan, BVS-10234. My visa is 2 weeks late, this is unacceptable!' },
  // The backend needs a full name and reference together, so the samples send both.
  status: { label: 'Check a status', say: 'Omar Haddad, BVS-10102. What is the status of my application?' },
  reschedule: { label: 'Move an appointment', say: 'Rahul Menon, BVS-10198. Can I reschedule my appointment?' },
  fees: { label: 'Fees', say: 'How much does a visit visa cost?' },
  person: { label: 'Talk to a person', say: 'I want to talk to a person' },
} satisfies Record<string, Chip>

const FREE_SLOTS = ['Thu 10 Dec, 11:30', 'Fri 11 Dec, 09:00']
const NEEDS_APPLICATION: readonly Intent[] = ['status', 'missing-documents', 'reschedule', 'complaint', 'details']
const MENU = 'I can check an application, tell you what is missing, move an appointment or answer a question.'

const answer = (reply: string, chips: Chip[] = [], extra: Partial<Answer> = {}): Answer => ({
  reply,
  chips,
  actions: [],
  ...extra,
})
const thanks = (memory: ChatMemory) => (memory.name ? `Thanks, ${memory.name.split(' ')[0]}. ` : '')

function understoodLine(u: Understanding, id: Identity): string {
  const parts = [INTENT_LABELS[u.intent]]
  if (u.confidence !== null) parts.push(`${Math.round(u.confidence * 100)}%`)
  if (id.askedRef && id.problem === 'not-found') parts.push(`${id.askedRef} not found`)
  else if (id.askedRef && id.problem === 'name-mismatch') parts.push(`${id.askedRef} · name does not match`)
  else if (id.askedRef && id.application) parts.push(`matched ${id.askedRef} (${id.application.name})`)
  if (u.frustrated) parts.push('frustrated')
  if (u.urgent) parts.push('urgent')
  return parts.join(' · ')
}

export function respond(ctx: TurnContext): Turn {
  const slot = ctx.memory.offeredSlots?.find((s) => s.toLowerCase() === ctx.text.trim().toLowerCase())
  const slotApp = slot && ctx.memory.ref ? ctx.applications[ctx.memory.ref] : undefined
  if (slot && slotApp) {
    const booked = bookSlot(ctx, { ...ctx.memory, misunderstood: 0 }, slotApp, slot)
    return { understood: `Picked a slot · ${slot}`, ...booked, memory: booked.memory ?? ctx.memory }
  }

  const u = understand(ctx.text)
  const id = resolveIdentity(ctx.memory, u, ctx.applications)
  const misunderstood = u.intent === 'unknown' ? ctx.memory.misunderstood + 1 : 0
  const memory: ChatMemory = { ...id.memory, misunderstood }
  const result = route(ctx, u, { ...id, memory })
  return { understood: understoodLine(u, id), ...result, memory: result.memory ?? memory }
}

function route(ctx: TurnContext, u: Understanding, id: Identity): Answer {
  const { memory, application: app } = id
  if (id.problem === 'not-found') {
    return answer(
      `I couldn't find ${id.askedRef}. Please check the reference in your confirmation email, or I can connect you with a person.`,
      [SAMPLE_CHIPS.person],
    )
  }
  if (id.problem === 'name-mismatch') {
    return answer(
      `${id.askedRef} isn't under the name ${memory.name}, so I can't share its details here. If it is your application, please tell me the name on it.`,
    )
  }

  const resumed = ['details', 'greeting'].includes(u.intent) && memory.pending && app
  const intent = (resumed ? memory.pending : u.intent) as Intent | 'urgent-travel'
  const settled = { ...memory, pending: undefined }

  if (NEEDS_APPLICATION.includes(intent as Intent) && !app) {
    const pending = u.urgent && intent === 'status' ? 'urgent-travel' : intent
    const sorry = intent === 'complaint' ? "I'm sorry to hear that. " : ''
    return answer(
      `${sorry}I can look into it right away. What's your full name and application reference? It looks like BVS-12345.`,
      [SAMPLE_CHIPS.aisha],
      { memory: { ...memory, pending } },
    )
  }
  return handle(ctx, u, intent, settled, app)
}

function handle(ctx: TurnContext, u: Understanding, intent: Intent | 'urgent-travel', memory: ChatMemory, app?: Application): Answer {
  const escalateFor = (reason: TriageReason) => escalate(ctx, u, reason, memory, app)
  switch (intent) {
    case 'complaint':
      return escalateFor('complaint')
    case 'urgent-travel':
      return escalateFor('urgent-travel')
    case 'human':
      return escalateFor('human')
    case 'unsupported-language':
      return escalateFor('unsupported-language')
    case 'status':
    case 'details':
      return u.urgent ? escalateFor('urgent-travel') : statusAnswer(memory, app!)
    case 'missing-documents':
      return missingAnswer(app!)
    case 'reschedule':
      return offerSlots(memory, app!)
    case 'faq':
      return faqAnswer(ctx.text)
    case 'greeting':
      return answer(`Hello! ${MENU}`, [SAMPLE_CHIPS.aisha, SAMPLE_CHIPS.status, SAMPLE_CHIPS.reschedule, SAMPLE_CHIPS.fees])
    case 'unknown':
      return memory.misunderstood >= 2
        ? escalateFor('not-understood')
        : answer(`Sorry, I didn't quite get that. ${MENU}`, [SAMPLE_CHIPS.status, SAMPLE_CHIPS.reschedule, SAMPLE_CHIPS.person])
  }
}

function missingAnswer(app: Application): Answer {
  const uploads = uploadChips(app.ref)
  const sendHere = uploads.length ? " Send it here and I'll check it straight away:" : ' Please send it so we can continue.'
  if (app.blocker) return answer(`For **${app.ref}** we still need your **${app.blocker}**.${sendHere}`, uploads)
  const extra = uploads.length ? ' You can still send a document here:' : ''
  return answer(`Good news: nothing is missing for **${app.ref}**.${extra}`, uploads.length ? uploads : [SAMPLE_CHIPS.status])
}

function statusAnswer(memory: ChatMemory, app: Application): Answer {
  const head = `${thanks(memory)}Your ${app.service.toLowerCase()} application **${app.ref}** is **${app.status}**`
  if (app.blocker) {
    return answer(`${head}, but it is waiting for your **${app.blocker}**.`, [
      ...blockerUploadChip(app),
      { label: 'This is taking too long', say: 'This is taking too long, it has been 2 weeks!' },
    ])
  }
  const approved = app.status === 'Approved' ? ' The visa will be emailed within 24 hours.' : ''
  const appointment = app.appointment ? ` Your appointment is ${app.appointment}.` : ''
  return answer(`${head}.${approved}${appointment}`, [SAMPLE_CHIPS.reschedule, SAMPLE_CHIPS.fees])
}

function offerSlots(memory: ChatMemory, app: Application): Answer {
  const slots = FREE_SLOTS.filter((s) => s !== app.appointment)
  const current = app.appointment ? `Your current appointment is ${app.appointment}. ` : ''
  return answer(
    `${thanks(memory)}${current}These slots are free at the service centre:`,
    slots.map((s) => ({ label: s, say: s })),
    { memory: { ...memory, offeredSlots: slots } },
  )
}

function bookSlot(ctx: TurnContext, memory: ChatMemory, app: Application, slot: string): Answer {
  return answer(`Done. Your appointment for **${app.ref}** is now **${slot}**. A confirmation email is on its way.`, [SAMPLE_CHIPS.fees], {
    memory: { ...memory, offeredSlots: undefined, pending: undefined },
    actions: [
      { type: 'applicationUpdated', ref: app.ref, changes: { appointment: slot } },
      { type: 'eventLogged', event: { id: ctx.newId(), text: `AI moved ${app.ref} appointment to ${slot}`, at: ctx.now } },
    ],
  })
}

function faqAnswer(text: string): Answer {
  const match = matchFaq(text)
  if (!match) return answer(`Sorry, I don't have an answer for that yet. ${MENU}`, [SAMPLE_CHIPS.person])
  return answer(`${match.entry.answer}\n\nSource: FAQ · ${match.entry.title} (sample content)`, [SAMPLE_CHIPS.person])
}

function escalate(ctx: TurnContext, u: Understanding, reason: TriageReason, memory: ChatMemory, app?: Application): Answer {
  const existing = memory.ticketId && ctx.tickets.find((t) => t.id === memory.ticketId)
  if (existing) {
    return answer(
      `Your case is already with our ${existing.team} as ticket **#${existing.id}**. I've added your message, and a person will reply ${replyWithin(existing.priority)}.`,
      [{ label: `See ticket #${existing.id} in the staff console`, to: `/staff/tickets/${existing.id}` }],
    )
  }
  const { ticket, actions } = createChatTicket({
    reason,
    text: ctx.text,
    customerName: memory.name,
    application: app,
    confidence: u.confidence,
    tickets: ctx.tickets,
    now: ctx.now,
    newId: ctx.newId,
  })
  return answer(
    escalationReply(reason, ticket, memory, app),
    [...blockerUploadChip(app), { label: `See ticket #${ticket.id} in the staff console`, to: `/staff/tickets/${ticket.id}` }],
    { actions, memory: { ...memory, ticketId: ticket.id } },
  )
}

function escalationReply(reason: TriageReason, ticket: Ticket, memory: ChatMemory, app?: Application): string {
  const first = memory.name ? `, ${memory.name.split(' ')[0]}` : ''
  const handedTo = `our ${ticket.team} as ticket **#${ticket.id}**`
  const when = replyWithin(ticket.priority)
  switch (reason) {
    case 'complaint':
      if (app?.blocker && app.daysOpen) {
        return `I'm sorry for the delay${first}. Your ${app.service.toLowerCase()} is **${app.status}**, but it has been on hold for ${app.daysOpen} days because we're missing your **${app.blocker}**.\n\nI've passed this to ${handedTo} (${ticket.priority.toLowerCase()} priority). A person will reply ${when}, and I've emailed you a confirmation. You can send the ${app.blocker} here now.`
      }
      return `I'm sorry about this${first}. I've passed your complaint to ${handedTo}. A person will reply ${when}.`
    case 'urgent-travel':
      return `I understand this is urgent${first}. Your application **${app?.ref}** is **${app?.status}**. I've flagged it to ${handedTo} (high priority), and someone will call you ${when}.`
    case 'unsupported-language':
      return `Sorry, I can only reply in English for now. I've asked an Arabic-speaking colleague to continue this chat as ticket **#${ticket.id}**.\nعذراً، سيتابع معك أحد زملائنا باللغة العربية قريباً.`
    case 'not-understood':
      return `Sorry, I'm still not sure what you need. I've passed this chat to ${handedTo}, so a person can help. They will reply here ${when}.`
    case 'human':
      return `Of course. I've passed this chat to ${handedTo} with everything you've told me, so you won't need to repeat yourself. A person will reply here ${when}.`
    case 'document-failed':
      return `I've passed your documents to ${handedTo}. A person will reply here ${when}.`
  }
}

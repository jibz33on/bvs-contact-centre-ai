// What happens when a customer sends documents in the chat: read and check
// each one, compare them, update the application and ticket, and reply.
import { CHAT_UPLOADS, SAMPLE_DOCUMENTS } from '../data/sampleDocuments'
import type { Application, CaseAction, ChatMemory, Chip, StoredDocument, Ticket } from '../store/types'
import type { DocumentKind } from './chatApi'
import { createChatTicket } from './chatTickets'
import { checkDocument, type DocumentResult } from './documentChecks'
import { crossCheck } from './documentSets'

export interface UploadContext {
  sampleIds: string[]
  memory: ChatMemory
  applications: Readonly<Record<string, Application>>
  tickets: readonly Ticket[]
  now: string
  today: Date
  newId: () => string
}

export interface UploadResult {
  customerText: string
  reply: string
  chips: Chip[]
  actions: CaseAction[]
  /** The chat memory after the upload; holds the new ticket when a failed check opened one. */
  memory: ChatMemory
}

const PASSPORT_BLOCKER = 'passport copy'

/** The upload options for a customer, as chat chips. Empty when the demo has none for them. */
export function uploadChips(ref?: string): Chip[] {
  return (ref ? (CHAT_UPLOADS[ref] ?? []) : []).map((u) => ({ label: u.label, upload: u.ids }))
}

const SAMPLE_LABEL: Record<DocumentKind, string> = { passport: 'Passport', 'visa-copy': 'Visa copy', 'emirates-id': 'Emirates ID' }
const SPOKEN: Record<DocumentKind, string> = { passport: 'passport', 'visa-copy': 'visa copy', 'emirates-id': 'Emirates ID' }

/** The real upload button for the document the backend asked for, then a sample of it
 * as a demo backup when the demo has one for this customer. After one passport photo
 * the button asks for just the back page, with no sample. */
export function requestedUploadChip(ref: string, document: DocumentKind, page?: 'back' | null): Chip[] {
  if (page === 'back') return [{ label: 'Add back page', uploadDocument: document }]
  const real: Chip = { label: `Upload ${SPOKEN[document]}`, uploadDocument: document }
  const samples = uploadChips(ref)
    .filter((c) => c.label === SAMPLE_LABEL[document])
    .map((c) => ({ ...c, label: `Use a sample ${SPOKEN[document]}` }))
  return [real, ...samples]
}

/** One chip that sends the document the application is waiting for, when the demo has it. */
export function blockerUploadChip(app?: Application): Chip[] {
  if (!app?.blocker) return []
  return uploadChips(app.ref)
    .slice(0, 1)
    .map((c) => ({ ...c, label: `Send my ${app.blocker}` }))
}

const mark = (ok: boolean | null) => (ok ? '✓' : '✕')

function summaryLines(type: string, result: DocumentResult, detailed: boolean): string[] {
  const head = `**${type}** · ${result.outcome.label}`
  if (!detailed) return [head]
  return [head, ...result.checks.map((c) => `${mark(c.ok)} ${c.text}`)]
}

export function receiveUploads(ctx: UploadContext): UploadResult {
  const { memory, now } = ctx
  const app = memory.ref ? ctx.applications[memory.ref] : undefined
  const customer = memory.name ?? app?.name ?? 'Website visitor'
  const existing = ctx.tickets.find((t) => t.id === memory.ticketId)
  const samples = ctx.sampleIds.map((id) => SAMPLE_DOCUMENTS[id])
  const results = samples.map((s) => checkDocument(s.scan, { today: ctx.today, expectedName: app?.name, ref: app?.ref }))
  const failure = failedCheck(samples.map((s) => s.scan.type), results)
  const opened = failure && !existing ? openFailedCheckTicket(ctx, failure, customer, app) : undefined
  const ticket = existing ?? opened?.ticket

  const documents: StoredDocument[] = samples.map((s) => ({
    id: ctx.newId(),
    sampleId: s.id,
    customer,
    ref: app?.ref,
    fileName: s.fileName,
    receivedAt: now,
    source: 'Chat',
    ticketId: ticket?.id,
  }))
  const isSingle = samples.length === 1

  const lines = samples.flatMap((s, i) => summaryLines(s.scan.type, results[i], isSingle))
  if (!isSingle) lines.push('', ...crossCheck(samples).map((c) => `${mark(c.ok)} ${c.text}`))

  const passportIndex = samples.findIndex((s) => s.scan.type === 'Passport')
  const passport = passportIndex >= 0 ? results[passportIndex] : undefined
  const clearsBlocker = app?.blocker === PASSPORT_BLOCKER && passport?.outcome.status === 'passed'

  const actions: CaseAction[] = [{ type: 'documentsReceived', documents }]
  documents.forEach((d, i) => {
    const text = `${samples[i].scan.type} from ${customer} · ${results[i].outcome.label.toLowerCase()}`
    actions.push({ type: 'eventLogged', event: { id: ctx.newId(), text, at: now, link: `/staff/documents/${d.id}` } })
  })
  if (clearsBlocker && app) {
    actions.push({ type: 'applicationUpdated', ref: app.ref, changes: { blocker: null, status: 'In review · passport received' } })
    if (ticket) actions.push(passportTicketUpdate(ticket, app, now))
  }
  if (opened) actions.push(...opened.actions)
  if (failure && existing) actions.push(failedCheckUpdate(existing, failure, now))

  const ticketNote = opened ? ` I've opened ticket **#${opened.ticket.id}** for our ${opened.ticket.team}, so a person will follow up.` : ''
  const closing = closingText({ app, ticket, customer, passport, clearsBlocker, results }) + ticketNote
  const retry = passport?.outcome.status === 'rejected' ? uploadChips(app?.ref).filter((c) => c.label === 'Passport') : []

  return {
    customerText: `Sent ${samples.map((s) => s.fileName).join(', ')}`,
    reply: [...lines, '', closing].join('\n'),
    chips: retry,
    actions,
    memory: opened ? { ...memory, ticketId: opened.ticket.id } : memory,
  }
}

/** "Passport: Expired on 11 Jun 2024" for the first document that did not pass, or undefined. */
function failedCheck(types: string[], results: DocumentResult[]): string | undefined {
  const index = results.findIndex((r) => r.outcome.status !== 'passed')
  return index < 0 ? undefined : `${types[index]}: ${results[index].outcome.reason}`
}

/** A failed check with no ticket yet: a person has to follow it up, so open one for the Front desk. */
function openFailedCheckTicket(ctx: UploadContext, failure: string, customer: string, app?: Application) {
  return createChatTicket({
    reason: 'document-failed',
    text: failure,
    customerName: customer,
    application: app,
    confidence: null,
    tickets: ctx.tickets,
    now: ctx.now,
    newId: ctx.newId,
  })
}

function failedCheckUpdate(ticket: Ticket, failure: string, now: string): CaseAction {
  return {
    type: 'ticketUpdated',
    id: ticket.id,
    changes: { timeline: [...ticket.timeline, { text: `Document check failed: ${failure}`, at: now }] },
  }
}

function passportTicketUpdate(ticket: Ticket, app: Application, now: string): CaseAction {
  return {
    type: 'ticketUpdated',
    id: ticket.id,
    changes: {
      nextAction: 'Check the passport, then reply',
      replyBody: [
        'Thank you for sending your passport copy.',
        `It passed our checks and your application ${app.ref} is back in review with priority.`,
        'We will update you within 24 hours.',
      ],
      timeline: [...ticket.timeline, { text: 'Passport received in chat · checks passed', at: now }],
    },
  }
}

interface ClosingInput {
  app?: Application
  ticket?: Ticket
  customer: string
  passport?: DocumentResult
  clearsBlocker: boolean
  results: DocumentResult[]
}

function closingText({ app, ticket, customer, passport, clearsBlocker, results }: ClosingInput): string {
  const first = customer === 'Website visitor' ? '' : `, ${customer.split(' ')[0]}`
  if (passport?.outcome.status === 'rejected') {
    return `This passport **${passport.outcome.reason.toLowerCase()}**, so we can't accept it. Please send a passport that is valid for at least 6 months.`
  }
  if (results.some((r) => r.outcome.status !== 'passed')) {
    return `Thank you${first}. I've passed this to our Front desk to check by hand; they will contact you if anything else is needed.`
  }
  if (clearsBlocker) {
    const told = ticket ? ` The ${ticket.team} has been told on ticket **#${ticket.id}**.` : ''
    return `Thank you${first}. Your passport passed our checks and your application is back in review.${told}`
  }
  const stillNeeded = app?.blocker ? ` We still need your **${app.blocker}** before your application can continue.` : ''
  return `Thanks${first}, your documents passed our checks and are attached to your file.${stillNeeded}`
}

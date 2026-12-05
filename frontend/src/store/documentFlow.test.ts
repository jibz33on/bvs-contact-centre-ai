// Documents through the store: chat upload → staff view → staff decision → customer.
import { describe, expect, it } from 'vitest'
import { respond } from '../lib/assistant'
import { receiveUploads } from '../lib/uploads'
import { caseReducer, createInitialState } from './caseReducer'
import { documentGroups, groupForTicket } from './documentSelectors'
import { allApplications, findTicket } from './selectors'
import type { CaseState } from './types'

const TODAY = new Date('2026-12-03')
let ids = 0
const newId = () => `id-${++ids}`

function say(state: CaseState, text: string): CaseState {
  const turn = respond({ text, memory: state.chat.memory, applications: allApplications(state), tickets: state.tickets, now: '10:00', newId })
  const next = caseReducer(state, {
    type: 'chatTurn',
    customer: { id: newId(), from: 'customer', text, at: '10:00' },
    reply: { id: newId(), from: 'ai', text: turn.reply, at: '10:00' },
    chips: turn.chips,
    memory: turn.memory,
  })
  return turn.actions.reduce(caseReducer, next)
}

function send(state: CaseState, sampleIds: string[]): CaseState {
  const result = receiveUploads({
    sampleIds,
    memory: state.chat.memory,
    applications: allApplications(state),
    tickets: state.tickets,
    now: '10:05',
    today: TODAY,
    newId,
  })
  const next = caseReducer(state, {
    type: 'chatUpload',
    customer: { id: newId(), from: 'customer', text: result.customerText, at: '10:05' },
    reply: { id: newId(), from: 'ai', text: result.reply, at: '10:05' },
    chips: result.chips,
    memory: result.memory,
  })
  return result.actions.reduce(caseReducer, next)
}

const lastReply = (state: CaseState) => state.chat.messages.at(-1)!.text
const aishaComplains = () => say(createInitialState(), 'Aisha Khan, BVS-10234. My visa is 2 weeks late, this is unacceptable!')

describe('document loop', () => {
  it('offers to send the passport straight after the complaint', () => {
    expect(aishaComplains().chat.chips[0]).toMatchObject({ label: 'Send my passport copy', upload: ['aisha-passport'] })
  })

  it('stops asking for the passport once it has been received', () => {
    const state = say(send(aishaComplains(), ['aisha-passport']), 'What is the status of my application?')

    expect(lastReply(state)).toContain('In review · passport received')
    expect(lastReply(state)).not.toContain('waiting for your')
  })

  it("shows Aisha's passport on the staff side, on her ticket", () => {
    const state = send(aishaComplains(), ['aisha-passport'])
    const group = groupForTicket(state, findTicket(state, 'demo-1042')!.ticket, TODAY)

    expect(group?.latest.map((d) => d.scan.type)).toEqual(['Passport'])
    expect(group?.summary.status).toBe('ready')
    expect(findTicket(state, 'demo-1042')!.ticket.nextAction).toBe('Check the passport, then reply')
  })

  it('tells the customer in the chat when staff ask for a new document', () => {
    let state = send(aishaComplains(), ['aisha-old-passport'])
    const docId = state.documents[0].id
    state = caseReducer(state, {
      type: 'documentDecided',
      id: docId,
      decision: 'replacement-requested',
      at: '10:10',
      messageId: 'm1',
      chatNote: 'Our Front desk asked for a new passport.',
    })

    expect(state.chat.messages.at(-1)).toMatchObject({ from: 'system', text: 'Our Front desk asked for a new passport.' })
    expect(documentGroups(state, TODAY).find((g) => g.ref === 'BVS-10234')?.summary.label).toBe('Awaiting replacement')
  })
})

describe('seed documents', () => {
  it('links groups only to tickets that exist', () => {
    const groups = documentGroups(createInitialState(), TODAY)
    const ticketIds = new Set(createInitialState().tickets.map((t) => t.id))

    for (const g of groups) if (g.ticketId) expect(ticketIds.has(g.ticketId)).toBe(true)
    expect(groups.find((g) => g.customer === 'Noah Reyes')?.ticketId).toBeUndefined()
  })

  it('lists the sets that need a person first', () => {
    const [first] = documentGroups(createInitialState(), TODAY)

    expect(first.summary.status).toBe('needs-review')
  })
})

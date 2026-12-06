import { describe, expect, it } from 'vitest'
import { sampleState } from '../testing/sampleState'
import { caseReducer, createInitialState } from './caseReducer'
import { liveActivity } from './dashboardSelectors'
import type { CaseState, Ticket } from './types'

const TODAY = new Date('2026-12-04')

const newTicket = (overrides: Partial<Ticket>): Ticket => ({
  ...sampleState().tickets[0],
  id: '1042',
  status: 'Open',
  ...overrides,
})

describe('liveActivity', () => {
  it('is empty at the start of the demo', () => {
    const live = liveActivity(createInitialState(), TODAY)

    expect(live.chat + live.phone + live.email + live.escalated).toBe(0)
    expect(live.rejections).toEqual({})
  })

  it('counts a ticket created in this session by channel, category and escalation', () => {
    let state: CaseState = createInitialState()
    state = caseReducer(state, { type: 'ticketCreated', ticket: newTicket({ channel: 'Chat', category: 'Complaints' }) })
    state = caseReducer(state, { type: 'ticketCreated', ticket: newTicket({ id: '1043', channel: 'Phone', category: 'Visa status' }) })

    expect(liveActivity(state, TODAY)).toMatchObject({ chat: 1, phone: 1, escalated: 2, categories: { Complaints: 1, 'Visa status': 1 } })
  })

  it('counts a rejected upload from this session by reason', () => {
    const state = caseReducer(createInitialState(), {
      type: 'documentsReceived',
      documents: [
        { id: 'new-1', sampleId: 'aisha-old-passport', customer: 'Aisha Khan', ref: 'BVS-10234', fileName: 'x.jpg', receivedAt: '10:00', source: 'Chat' },
      ],
    })

    expect(liveActivity(state, TODAY).rejections).toEqual({ Expired: 1 })
  })
})

import { describe, expect, it } from 'vitest'
import { caseReducer, createInitialState } from './caseReducer'
import { filterTickets, findTicket, isOverdue, needsAction, unseenCount } from './selectors'

describe('findTicket', () => {
  it('returns the ticket together with its customer application', () => {
    const found = findTicket(createInitialState(), '1040')

    expect(found?.ticket.subject).toBe('Passport expired on upload')
    expect(found?.application?.name).toBe('Maria Santos')
  })

  it('returns undefined for an unknown id', () => {
    expect(findTicket(createInitialState(), 'nope')).toBeUndefined()
  })
})

describe('ticket rules', () => {
  const byId = (id: string) => createInitialState().tickets.find((t) => t.id === id)!

  it('treats an open ticket as needing staff action', () => {
    expect(needsAction(byId('1040'))).toBe(true)
    expect(needsAction(byId('1041'))).toBe(false)
  })

  it('recognises an overdue SLA', () => {
    const now = new Date()
    expect(isOverdue(byId('1038'), now)).toBe(true)
    expect(isOverdue(byId('1040'), now)).toBe(false)
    expect(isOverdue(byId('1041'), now)).toBe(false)
  })
})

describe('filterTickets', () => {
  const ids = (tab: Parameters<typeof filterTickets>[1], query = '') =>
    filterTickets(createInitialState(), tab, query).map((t) => t.id)

  it('shows every ticket on the All tab', () => {
    expect(ids('all')).toHaveLength(6)
  })

  it('splits tickets by tab', () => {
    expect(ids('needs-action')).toEqual(['1040', '1038', '1036'])
    expect(ids('high')).toEqual(['1038', '1036'])
    expect(ids('overdue')).toEqual(['1038', '1036'])
    expect(ids('resolved-by-ai')).toEqual(['1041', '1039', '1037'])
  })

  it('narrows to one category when asked, e.g. from a dashboard bar', () => {
    expect(filterTickets(createInitialState(), 'all', '', 'Visa status').map((t) => t.id)).toEqual(['1039', '1038'])
  })

  it('searches by customer name, reference, ticket number or subject', () => {
    expect(ids('all', 'maria')).toEqual(['1040'])
    expect(ids('all', 'BVS-10155')).toEqual(['1038'])
    expect(ids('all', '1036')).toEqual(['1036'])
    expect(ids('all', 'refund')).toEqual(['1036'])
  })
})

describe('unseenCount', () => {
  it('counts events staff have not seen yet', () => {
    const logged = caseReducer(createInitialState(), {
      type: 'eventLogged',
      event: { id: 'e1', text: 'Ticket #1042 created', at: '10:00' },
    })

    expect(unseenCount(logged)).toBe(1)
    expect(unseenCount(caseReducer(logged, { type: 'eventsSeen' }))).toBe(0)
  })
})

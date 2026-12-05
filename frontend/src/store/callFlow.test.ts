import { describe, expect, it } from 'vitest'
import { APPLICATIONS } from '../data/applications'
import { CALL_SCRIPT, finishCall } from '../lib/call'
import { caseReducer, createInitialState } from './caseReducer'
import type { CaseState } from './types'

const play = (state: CaseState, ...actions: Parameters<typeof caseReducer>[1][]) => actions.reduce(caseReducer, state)

function endCall(state: CaseState): CaseState {
  let n = 0
  const { ticketId, actions } = finishCall({ tickets: state.tickets, applications: APPLICATIONS, now: '11:00', newId: () => `e${++n}` })
  return play(state, ...actions, { type: 'callFinished', ticketId })
}

describe('the sample call', () => {
  it('starts with nothing heard and no ticket', () => {
    expect(createInitialState().call).toEqual({ step: 0 })
  })

  it('remembers how far the call got, so closing and reopening resumes it', () => {
    const state = play(createInitialState(), { type: 'callAdvanced', step: 3 })

    expect(state.call.step).toBe(3)
  })

  it('never moves past the end of the script', () => {
    const state = play(createInitialState(), { type: 'callAdvanced', step: 99 })

    expect(state.call.step).toBe(CALL_SCRIPT.length)
  })

  it('creates one phone ticket when the call ends and remembers it', () => {
    const state = endCall(play(createInitialState(), { type: 'callAdvanced', step: CALL_SCRIPT.length }))

    expect(state.call.ticketId).toBe('demo-1042')
    expect(state.tickets[0]).toMatchObject({ id: 'demo-1042', channel: 'Phone' })
    expect(state.events).toHaveLength(5)
  })

  it('keeps the ticket when the call is replayed', () => {
    const replayed = play(endCall(createInitialState()), { type: 'callRestarted' })

    expect(replayed.call).toEqual({ step: 0, ticketId: 'demo-1042' })
    expect(replayed.tickets.filter((t) => t.channel === 'Phone' && t.id === 'demo-1042')).toHaveLength(1)
  })

  it('ignores a second finish for the same call', () => {
    const once = endCall(createInitialState())

    expect(play(once, { type: 'callFinished', ticketId: '1099' }).call.ticketId).toBe('demo-1042')
  })
})

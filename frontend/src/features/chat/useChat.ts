import { useCallback } from 'react'
import { respond } from '../../lib/assistant'
import { receiveUploads } from '../../lib/uploads'
import { clockTime, newId } from '../../lib/clock'
import { useCase } from '../../store/caseContext'
import { allApplications } from '../../store/selectors'

/** The customer chat: read its state and send messages through the assistant. */
export function useChat() {
  const { state, dispatch } = useCase()

  const send = useCallback(
    (text: string) => {
      const message = text.trim()
      if (!message) return
      const now = clockTime()
      const turn = respond({
        text: message,
        memory: state.chat.memory,
        applications: allApplications(state),
        tickets: state.tickets,
        now,
        newId,
      })
      dispatch({
        type: 'chatTurn',
        customer: { id: newId(), from: 'customer', text: message, at: now, understood: turn.understood },
        reply: { id: newId(), from: 'ai', text: turn.reply, at: now },
        chips: turn.chips,
        memory: turn.memory,
      })
      turn.actions.forEach(dispatch)
    },
    [state, dispatch],
  )

  const upload = useCallback(
    (sampleIds: string[]) => {
      const now = clockTime()
      const result = receiveUploads({
        sampleIds,
        memory: state.chat.memory,
        applications: allApplications(state),
        tickets: state.tickets,
        now,
        today: new Date(),
        newId,
      })
      dispatch({
        type: 'chatUpload',
        customer: { id: newId(), from: 'customer', text: result.customerText, at: now },
        reply: { id: newId(), from: 'ai', text: result.reply, at: now },
        chips: result.chips,
      })
      result.actions.forEach(dispatch)
    },
    [state, dispatch],
  )

  const markRead = useCallback(() => dispatch({ type: 'chatOpened' }), [dispatch])

  const ticket = state.tickets.find((t) => t.id === state.chat.memory.ticketId)
  return { chat: state.chat, ticket, send, upload, markRead }
}

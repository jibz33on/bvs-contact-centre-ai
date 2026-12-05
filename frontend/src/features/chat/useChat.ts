import { useCallback, useEffect, useRef, useState } from 'react'
import { backendTurn, offlineTurn } from '../../lib/backendTurn'
import { ChatApiError, sendChatMessageWithRetry } from '../../lib/chatApi'
import { clockTime, newId } from '../../lib/clock'
import { receiveUploads } from '../../lib/uploads'
import { useCase } from '../../store/caseContext'
import { allApplications } from '../../store/selectors'

const browserFetch = (url: string, init: RequestInit) => fetch(url, init)

/** The customer chat: read its state and send messages to the backend assistant. */
export function useChat() {
  const { state, dispatch } = useCase()
  // The reply arrives after an await; read the latest state then, not the state at send time.
  const latest = useRef(state)
  useEffect(() => {
    latest.current = state
  }, [state])
  const [sendingText, setSendingText] = useState<string | null>(null)

  const send = useCallback(
    async (text: string) => {
      const message = text.trim()
      if (!message || sendingText !== null) return
      setSendingText(message)
      const turn = await replyTo(message, latest.current.chat.memory.sessionId)
      setSendingText(null)

      const current = latest.current
      const now = clockTime()
      const result =
        turn instanceof ChatApiError
          ? offlineTurn(turn.kind, current.chat.memory)
          : backendTurn({
              response: turn,
              text: message,
              memory: current.chat.memory,
              applications: allApplications(current),
              tickets: current.tickets,
              now,
              newId,
            })
      dispatch({
        type: 'chatTurn',
        customer: { id: newId(), from: 'customer', text: message, at: now, understood: result.understood || undefined },
        reply: { id: newId(), from: 'ai', text: result.reply, at: now },
        chips: result.chips,
        memory: result.memory,
      })
      result.actions.forEach(dispatch)
    },
    [sendingText, dispatch],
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
        memory: result.memory,
      })
      result.actions.forEach(dispatch)
    },
    [state, dispatch],
  )

  const markRead = useCallback(() => dispatch({ type: 'chatOpened' }), [dispatch])

  const ticket = state.tickets.find((t) => t.id === state.chat.memory.ticketId)
  return { chat: state.chat, ticket, send, upload, markRead, sendingText }
}

async function replyTo(message: string, sessionId: string | undefined) {
  try {
    return await sendChatMessageWithRetry(browserFetch, { sessionId, message, clientMessageId: newId() })
  } catch (error) {
    if (error instanceof ChatApiError) return error
    return new ChatApiError('unavailable', String(error))
  }
}

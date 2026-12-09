import { useCallback, useEffect, useRef, useState } from 'react'
import { backendTurn, offlineTurn } from '../../lib/backendTurn'
import { ChatApiError, sendChatMessageWithRetry, type ChatReply } from '../../lib/chatApi'
import { DocumentUploadError, sendDocuments, UPLOAD_FAILURE_TEXT } from '../../lib/documentApi'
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
  const [isChecking, setIsChecking] = useState(false)
  /** The last upload this chat saved, for the 'View in staff console' button. */
  const [uploadedId, setUploadedId] = useState<string | undefined>()

  /** Show the customer's line and the assistant's answer, then apply what was decided. */
  const record = useCallback(
    (text: string, turn: ChatReply | ChatApiError | DocumentUploadError) => {
      const current = latest.current
      const now = clockTime()
      const result =
        turn instanceof ChatApiError
          ? offlineTurn(turn.kind, current.chat.memory)
          : turn instanceof DocumentUploadError
            ? // Nothing reached the assistant: say why and keep the same buttons.
              { understood: '', reply: UPLOAD_FAILURE_TEXT[turn.kind], chips: current.chat.chips, memory: current.chat.memory, actions: [] }
            : backendTurn({
                response: turn,
                text,
                memory: current.chat.memory,
                applications: allApplications(current),
                tickets: current.tickets,
                now,
                newId,
              })
      dispatch({
        type: 'chatTurn',
        customer: { id: newId(), from: 'customer', text, at: now, understood: result.understood || undefined },
        reply: { id: newId(), from: 'ai', text: result.reply, at: now },
        chips: result.chips,
        memory: result.memory,
      })
      result.actions.forEach(dispatch)
    },
    [dispatch],
  )

  const send = useCallback(
    async (text: string) => {
      const message = text.trim()
      if (!message || sendingText !== null) return
      setSendingText(message)
      const turn = await replyTo(message, latest.current.chat.memory.sessionId)
      setSendingText(null)
      record(message, turn)
    },
    [sendingText, record],
  )

  /** Real files from the upload button, sent to the backend with this chat's session. */
  const uploadFiles = useCallback(
    async (files: File[]) => {
      const sessionId = latest.current.chat.memory.sessionId
      if (!files.length || !sessionId || sendingText !== null) return
      const text = `Sent ${files.map((file) => file.name).join(', ')}`
      setSendingText(text)
      setIsChecking(true)
      const turn = await documentsFor(sessionId, files)
      setIsChecking(false)
      setSendingText(null)
      record(text, turn)
      if (!(turn instanceof DocumentUploadError) && turn.documentId) {
        setUploadedId(turn.documentId)
        dispatch({ type: 'documentUploaded', id: turn.documentId })
      }
    },
    [sendingText, record, dispatch],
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
  return { chat: state.chat, ticket, send, upload, uploadFiles, markRead, sendingText, isChecking, uploadedId }
}

async function replyTo(message: string, sessionId: string | undefined) {
  try {
    return await sendChatMessageWithRetry(browserFetch, { sessionId, message, clientMessageId: newId() })
  } catch (error) {
    if (error instanceof ChatApiError) return error
    return new ChatApiError('unavailable', String(error))
  }
}

async function documentsFor(sessionId: string, files: File[]) {
  try {
    return await sendDocuments(browserFetch, sessionId, files)
  } catch (error) {
    if (error instanceof DocumentUploadError) return error
    return new DocumentUploadError('unavailable', String(error))
  }
}

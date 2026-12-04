import { useCallback, useEffect, useRef } from 'react'
import { CALL_SCRIPT, finishCall, pauseBefore, type CallLine } from '../../lib/call'
import { clockTime, newId } from '../../lib/clock'
import { useCase } from '../../store/caseContext'
import { allApplications } from '../../store/selectors'

const PAUSE_AFTER_SPEECH_MS = 400

/** Reads a line aloud. Calls done when it finishes, or right away if the browser has no voice. */
function speak(line: CallLine, done: () => void): void {
  if (!('speechSynthesis' in window)) {
    done()
    return
  }
  const utterance = new SpeechSynthesisUtterance(line.text)
  utterance.lang = 'en-GB'
  utterance.pitch = line.from === 'ai' ? 1.1 : 0.8
  utterance.onend = done
  utterance.onerror = done
  window.speechSynthesis.speak(utterance)
}

/** Plays the sample call one line at a time. When the last line is heard, the AI files the ticket. */
export function useCall(isSoundOn: boolean) {
  const { state, dispatch } = useCase()
  const { step, ticketId } = state.call
  const isOver = step >= CALL_SCRIPT.length

  const advance = useCallback(() => {
    const next = step + 1
    dispatch({ type: 'callAdvanced', step: next })
    if (next < CALL_SCRIPT.length || ticketId) return
    const result = finishCall({ tickets: state.tickets, applications: allApplications(state), now: clockTime(), newId })
    result.actions.forEach(dispatch)
    dispatch({ type: 'callFinished', ticketId: result.ticketId })
  }, [step, ticketId, state, dispatch])

  // The timer always calls the latest advance, so it never files the ticket from stale state.
  const latestAdvance = useRef(advance)
  useEffect(() => {
    latestAdvance.current = advance
  }, [advance])

  useEffect(() => {
    let timer: number | undefined
    const scheduleNext = (ms: number) => {
      if (!isOver) timer = window.setTimeout(() => latestAdvance.current(), ms)
    }
    if (isSoundOn && step > 0) speak(CALL_SCRIPT[step - 1], () => scheduleNext(PAUSE_AFTER_SPEECH_MS))
    else scheduleNext(pauseBefore(step))
    return () => {
      window.clearTimeout(timer)
      if ('speechSynthesis' in window) window.speechSynthesis.cancel()
    }
  }, [step, isOver, isSoundOn])

  const restart = useCallback(() => dispatch({ type: 'callRestarted' }), [dispatch])
  const ticket = state.tickets.find((t) => t.id === ticketId)
  return { step, isOver, ticket, restart }
}

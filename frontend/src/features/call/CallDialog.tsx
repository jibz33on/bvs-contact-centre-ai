import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { CALL_SCRIPT, insightsAfter } from '../../lib/call'
import { Icon } from '../../ui/Icon'
import { CallInsightsPanel } from './CallInsightsPanel'
import { CallOutcome } from './CallOutcome'
import { useCall } from './useCall'

const SPEAKER = { ai: 'Virtual assistant', customer: 'Caller' } as const

/** The sample phone call: a live transcript, what the AI is picking up, and what it did when the call ended. */
export function CallDialog({ onClose }: { onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [isSoundOn, setSoundOn] = useState(false)
  const { step, isOver, ticket, restart } = useCall(isSoundOn)
  const heard = CALL_SCRIPT.slice(0, step)

  // No close() on cleanup: it fires the close event, which would shut the dialog on React's dev double-mount.
  useEffect(() => {
    if (dialog.current && !dialog.current.open) dialog.current.showModal()
  }, [])

  return (
    <dialog ref={dialog} className="call" aria-labelledby="call-title" onClose={onClose}>
      <header className="call-head">
        <span className="call-avatar">
          <Icon name="phone" />
        </span>
        <div>
          <b id="call-title">Sample phone call</b>
          <div className="small">{isOver ? 'Call ended · 00:44' : 'In progress · the AI answers and listens'}</div>
        </div>
        <label className="call-sound">
          <input type="checkbox" checked={isSoundOn} onChange={(e) => setSoundOn(e.target.checked)} /> Read aloud
        </label>
        <button type="button" className="chat-close" onClick={onClose} aria-label="Close call">
          ×
        </button>
      </header>

      <div className="call-body">
        <section className="call-transcript" aria-label="Transcript">
          <ol aria-live="polite">
            {heard.map((line) => (
              <li key={line.at} className={`call-line call-line-${line.from}`}>
                <span className="small muted">
                  {SPEAKER[line.from]} · {line.at}
                </span>
                <p>{line.text}</p>
              </li>
            ))}
          </ol>
          {!isOver && <p className="call-listening small muted">Listening…</p>}
        </section>
        <CallInsightsPanel insights={insightsAfter(step)} />
      </div>

      {isOver && ticket && <CallOutcome ticket={ticket} />}

      <footer className="call-foot">
        <span className="small muted">
          Scripted call for the demo. In production, Amazon Connect answers and the same steps run on the live audio.
        </span>
        {isOver && (
          <button type="button" className="btn" onClick={restart}>
            <Icon name="restart" /> Replay
          </button>
        )}
        {ticket && isOver && (
          <Link className="btn btn-primary" to={`/staff/tickets/${ticket.id}`}>
            Open ticket #{ticket.id} <Icon name="arrow" />
          </Link>
        )}
      </footer>
    </dialog>
  )
}

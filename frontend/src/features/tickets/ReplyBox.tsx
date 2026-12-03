import { useState } from 'react'
import { clockTime, newId } from '../../lib/clock'
import { draftReply, TONES, type Tone } from '../../lib/drafts'
import { useCase } from '../../store/caseContext'
import type { Ticket } from '../../store/types'
import { Card } from '../../ui/Card'

/** AI-drafted reply in three tones. Staff can edit before sending. */
export function ReplyBox({ ticket, onChat }: { ticket: Ticket; onChat: boolean }) {
  const { dispatch } = useCase()
  const draftFor = (t: Tone) =>
    ticket.replyBody ? draftReply({ customerName: ticket.customer, team: ticket.team, body: ticket.replyBody }, t) : ''
  const [tone, setTone] = useState<Tone>('standard')
  const [text, setText] = useState(() => draftFor('standard'))

  function pickTone(next: Tone) {
    setTone(next)
    setText(draftFor(next))
  }

  function send() {
    const at = clockTime()
    dispatch({ type: 'replySent', id: ticket.id, text: text.trim(), at, messageId: newId() })
    dispatch({
      type: 'eventLogged',
      event: { id: newId(), text: `${ticket.team} replied on #${ticket.id}`, at, link: `/staff/tickets/${ticket.id}` },
    })
  }

  return (
    <Card
      title="Reply to the customer"
      action={
        ticket.replyBody && (
          <div className="segmented" role="group" aria-label="Tone">
            {TONES.map((t) => (
              <button key={t.id} type="button" aria-pressed={t.id === tone} onClick={() => pickTone(t.id)}>
                {t.label}
              </button>
            ))}
          </div>
        )
      }
    >
      {ticket.replyBody && <p className="small muted reply-note">Drafted by AI from the case. Check it before sending.</p>}
      <label className="sr-only" htmlFor="reply">
        Reply text
      </label>
      <textarea id="reply" value={text} onChange={(e) => setText(e.target.value)} rows={7} />
      <div className="reply-foot">
        <span className="small muted">{onChat ? 'Appears in the customer’s chat' : 'Sent by email (simulated)'}</span>
        <button type="button" className="btn btn-primary" disabled={!text.trim()} onClick={send}>
          Send reply
        </button>
      </div>
    </Card>
  )
}

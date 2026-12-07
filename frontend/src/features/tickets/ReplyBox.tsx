import { useState } from 'react'
import { saveTicketAction } from '../../lib/ticketApi'
import { clockTime, newId } from '../../lib/clock'
import { draftReply, replyNote, TONES, type Tone } from '../../lib/drafts'
import { useCase } from '../../store/caseContext'
import type { Ticket } from '../../store/types'
import { Card } from '../../ui/Card'

/** AI-drafted reply in three tones. Staff can edit before sending. */
export function ReplyBox({ ticket, onChat }: { ticket: Ticket; onChat: boolean }) {
  const { dispatch } = useCase()
  const draftFor = (t: Tone) =>
    ticket.replyBody ? draftReply({ customerName: ticket.customer, team: ticket.team, body: ticket.replyBody }, t) : ''
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [tone, setTone] = useState<Tone>('standard')
  const [text, setText] = useState(() => draftFor('standard'))

  function pickTone(next: Tone) {
    setTone(next)
    setText(draftFor(next))
  }

  async function send() {
    setBusy(true)
    setError(null)
    try {
      const saved = ticket.persistent ? await saveTicketAction(ticket.id, { reply: text.trim() }) : null
      const at = clockTime()
      if (!saved) dispatch({ type: 'replySent', id: ticket.id, text: text.trim(), at, messageId: newId() })
      dispatch({
        type: 'eventLogged',
        event: { id: newId(), text: `${ticket.team} replied on #${ticket.id}`, at, link: `/staff/tickets/${ticket.id}` },
      })
      if (saved) dispatch({ type: 'sharedTicketsLoaded', tickets: [saved] })
    } catch {
      setError('The reply could not be saved. Please try again.')
    } finally {
      setBusy(false)
    }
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
      {error && <p role="alert">{error}</p>}
      <div className="reply-foot">
        <span className="small muted">{replyNote({ onChat, persistent: Boolean(ticket.persistent) })}</span>
        <button type="button" className="btn btn-primary" disabled={!text.trim() || busy} onClick={() => void send()}>
          Send reply
        </button>
      </div>
    </Card>
  )
}

import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { SAMPLE_CHIPS } from '../../lib/assistant'
import type { Chip } from '../../store/types'
import { Icon } from '../../ui/Icon'
import { CaseStrip } from './CaseStrip'
import { MessageList } from './MessageList'
import { useChat } from './useChat'

const STARTER_CHIPS: Chip[] = [SAMPLE_CHIPS.aisha, SAMPLE_CHIPS.status, SAMPLE_CHIPS.reschedule, SAMPLE_CHIPS.fees]

export function ChatWidget({ onClose }: { onClose: () => void }) {
  const { chat, ticket, send, upload, markRead } = useChat()
  const [draft, setDraft] = useState('')
  const input = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()
  const chips = chat.messages.length === 0 ? STARTER_CHIPS : chat.chips

  useEffect(() => {
    input.current?.focus()
  }, [])

  useEffect(() => {
    markRead()
  }, [chat.unreadReplies, markRead])

  function submit(event: FormEvent) {
    event.preventDefault()
    send(draft)
    setDraft('')
    input.current?.focus()
  }

  function pickChip(chip: Chip) {
    if (chip.to) navigate(chip.to)
    else if (chip.upload) upload(chip.upload)
    else if (chip.say) send(chip.say)
  }

  return (
    <div
      className="chat"
      role="dialog"
      aria-label="Chat with the virtual assistant"
      onKeyDown={(e) => e.key === 'Escape' && onClose()}
    >
      <header className="chat-head">
        <span className="chat-avatar">
          <Icon name="chat" />
        </span>
        <div>
          <b>Virtual assistant</b>
          <div className="small">Replies instantly · hands over to a person</div>
        </div>
        <button type="button" className="chat-close" onClick={onClose} aria-label="Close chat">
          ×
        </button>
      </header>
      <CaseStrip memory={chat.memory} ticket={ticket} />
      <MessageList messages={chat.messages} />
      {chips.length > 0 && (
        <div className="chips">
          {chips.map((chip) => (
            <button key={chip.label} type="button" onClick={() => pickChip(chip)}>
              {chip.label}
              {chip.upload && <Icon name="upload" size={14} />}
              {chip.to && <Icon name="arrow" size={14} />}
            </button>
          ))}
        </div>
      )}
      <form className="chat-form" onSubmit={submit}>
        <label className="sr-only" htmlFor="chat-input">
          Your message
        </label>
        <input
          id="chat-input"
          ref={input}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Type your message"
          autoComplete="off"
          maxLength={500}
        />
        <button type="submit" className="btn btn-primary" disabled={!draft.trim()}>
          Send
        </button>
      </form>
    </div>
  )
}

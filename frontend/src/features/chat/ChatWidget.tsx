import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { SAMPLE_CHIPS } from '../../lib/assistant'
import type { Chip } from '../../store/types'
import { Icon } from '../../ui/Icon'
import { CaseStrip } from './CaseStrip'
import { MessageList } from './MessageList'
import { UploadInput } from './UploadInput'
import { withStaffLink } from './staffLink'
import { useChat } from './useChat'

/** Matches the breakpoint in chat.css where the chat fills the screen. */
const FULL_SCREEN = '(max-width: 720px)'

const STARTER_CHIPS: Chip[] = [SAMPLE_CHIPS.aisha, SAMPLE_CHIPS.status, SAMPLE_CHIPS.reschedule, SAMPLE_CHIPS.fees]

export function ChatWidget({ onClose }: { onClose: () => void }) {
  const { chat, ticket, send, upload, uploadFiles, markRead, sendingText, isChecking, uploadedId } = useChat()
  const isSending = sendingText !== null
  const [draft, setDraft] = useState('')
  const input = useRef<HTMLInputElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const filePicker = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()
  const chips = chat.messages.length === 0 ? STARTER_CHIPS : withStaffLink(chat.chips, uploadedId)

  // On a phone the chat covers the page, so it is modal: Tab stays inside it.
  // On a wide screen it sits beside the page, which stays usable.
  useEffect(() => {
    const element = dialog.current
    if (element && !element.open) {
      if (window.matchMedia(FULL_SCREEN).matches) element.showModal()
      else element.show()
    }
    input.current?.focus()
  }, [])

  useEffect(() => {
    markRead()
  }, [chat.unreadReplies, markRead])

  function submit(event: FormEvent) {
    event.preventDefault()
    if (isSending) return
    void send(draft)
    setDraft('')
    input.current?.focus()
  }

  function pickChip(chip: Chip) {
    if (chip.to) navigate(chip.to)
    else if (chip.uploadDocument) filePicker.current?.click()
    else if (chip.upload) upload(chip.upload)
    else if (chip.say) void send(chip.say)
  }

  return (
    <dialog
      ref={dialog}
      className="chat"
      aria-label="Chat with the virtual assistant"
      onCancel={(e) => {
        e.preventDefault()
        onClose()
      }}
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
      <p className="small muted">This is a demo. Please don't enter real personal information.</p>
      <CaseStrip memory={chat.memory} ticket={ticket} />
      <MessageList messages={chat.messages} sendingText={sendingText} isChecking={isChecking} />
      {chips.length > 0 && (
        <div className="chips">
          {chips.map((chip) => (
            <button key={chip.label} type="button" onClick={() => pickChip(chip)} disabled={isSending && !chip.to}>
              {chip.label}
              {(chip.upload || chip.uploadDocument) && <Icon name="upload" size={14} />}
              {chip.to && <Icon name="arrow" size={14} />}
            </button>
          ))}
        </div>
      )}
      <UploadInput ref={filePicker} onFiles={(files) => void uploadFiles(files)} />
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
        <button type="submit" className="btn btn-primary" disabled={!draft.trim() || isSending}>
          Send
        </button>
      </form>
    </dialog>
  )
}

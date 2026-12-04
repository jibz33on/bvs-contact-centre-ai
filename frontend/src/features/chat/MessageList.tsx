import { useEffect, useRef } from 'react'
import type { ChatMessage } from '../../store/types'
import { RichText } from '../../ui/RichText'

const WELCOME =
  "Hi! I'm the virtual assistant. I can check your application, tell you what's missing, move an appointment or answer a question. If I can't help, I'll pass you to a person with everything you've told me."

export function MessageList({ messages, sendingText }: { messages: ChatMessage[]; sendingText?: string | null }) {
  const end = useRef<HTMLDivElement>(null)

  useEffect(() => {
    end.current?.scrollIntoView({ block: 'end' })
  }, [messages.length, sendingText])

  return (
    <div className="chat-messages" aria-live="polite">
      <p className="msg msg-ai">{WELCOME}</p>
      {messages.map((m) => (
        <div key={m.id} className="msg-row">
          {m.from === 'agent' && <span className="msg-author">{m.author} · a person</span>}
          <p className={`msg msg-${m.from}`} dir="auto">
            <RichText text={m.text} />
          </p>
          {m.understood && (
            <span className="msg-understood" title="What the AI understood from this message">
              Understood: {m.understood}
            </span>
          )}
        </div>
      ))}
      {sendingText && (
        <div className="msg-row">
          <p className="msg msg-customer" dir="auto">
            {sendingText}
          </p>
          <p className="msg msg-ai msg-typing">
            <span className="sr-only">The assistant is typing</span>
            <span aria-hidden="true">typing…</span>
          </p>
        </div>
      )}
      <div ref={end} />
    </div>
  )
}

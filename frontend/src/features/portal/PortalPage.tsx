import { useRef, useState } from 'react'
import { SAMPLE_CHIPS } from '../../lib/assistant'
import { Icon, type IconName } from '../../ui/Icon'
import { usePageTitle } from '../../ui/usePageTitle'
import { CallDialog } from '../call/CallDialog'
import { ChatWidget } from '../chat/ChatWidget'
import { useChat } from '../chat/useChat'

// Neutral openers: the assistant asks the follow-up. Questions just opens the chat.
const TOPICS: ReadonlyArray<{ icon: IconName; title: string; text: string; ask?: string }> = [
  { icon: 'status', title: 'Application status', text: 'Where is my visa or attestation?', ask: 'Where is my application?' },
  { icon: 'upload', title: 'Documents', text: 'Send a passport, visa copy or Emirates ID', ask: 'I need to send a document' },
  { icon: 'calendar', title: 'Appointments', text: 'Check or move your appointment', ask: 'I want to move my appointment' },
  { icon: 'question', title: 'Questions', text: 'Fees, steps and opening hours' },
  { icon: 'alert', title: 'Complaints', text: 'Something went wrong? Tell us', ask: 'I have a complaint' },
  { icon: 'chat', title: 'Talk to a person', text: "We'll pass you to the right team", ask: 'I want to speak to a person' },
]

export function PortalPage() {
  usePageTitle('Help centre')
  const { chat, send } = useChat()
  const [isChatOpen, setChatOpen] = useState(false)
  const [isCallOpen, setCallOpen] = useState(false)
  const opener = useRef<HTMLElement | null>(null)

  function openChat(question?: string) {
    opener.current = document.activeElement as HTMLElement | null
    setChatOpen(true)
    if (question) send(question)
  }

  function closeChat() {
    setChatOpen(false)
    opener.current?.focus()
  }

  return (
    <main id="main" tabIndex={-1} className="portal">
      <section className="hero">
        <span className="eyebrow">Customer help centre</span>
        <h1>How can we help today?</h1>
        <p>
          Ask about your application, send documents or book an appointment. Our assistant answers right away and
          passes anything it cannot solve to a person, with your case already written up.
        </p>
        <div className="hero-actions">
          <button type="button" className="btn btn-primary btn-lg" onClick={() => openChat()}>
            <Icon name="chat" /> {chat.messages.length ? 'Continue the chat' : 'Start a chat'}
            {chat.unreadReplies > 0 && <span className="badge">{chat.unreadReplies} new</span>}
          </button>
        </div>
        <p className="hero-tip">
          Have your application reference ready (it starts with BVS). Never share card numbers in the chat.
        </p>
      </section>

      <section className="topics" aria-label="Common topics">
        {TOPICS.map((topic) => (
          <button key={topic.title} type="button" className="topic" onClick={() => openChat(topic.ask)}>
            <Icon name={topic.icon} size={22} />
            <b>{topic.title}</b>
            <span>{topic.text}</span>
          </button>
        ))}
      </section>

      <section className="scenario" aria-label="Demo guide">
        <div>
          <b>Demo: try a real case (Aisha Khan, BVS-10234)</b>
          <p className="muted">
            Her residence visa is 14 days late. Send her complaint, then open the staff console to see the ticket the
            AI created.
          </p>
        </div>
        <div className="hero-actions">
          <button type="button" className="btn btn-primary" onClick={() => openChat(SAMPLE_CHIPS.aisha.say)}>
            Play Aisha&apos;s case
          </button>
          <button type="button" className="btn" onClick={() => setCallOpen(true)}>
            <Icon name="phone" /> Hear a sample call
          </button>
        </div>
      </section>

      {isChatOpen && <ChatWidget onClose={closeChat} />}
      {isCallOpen && <CallDialog onClose={() => setCallOpen(false)} />}
    </main>
  )
}
